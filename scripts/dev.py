#!/usr/bin/env python3
"""Local Nift development server: incremental rebuild watch + automatic full-page reload.

This is deliberately a full-page live reload workflow, not HMR: source changes run
the normal production-equivalent incremental build and connected browsers reload
the updated page. HTML responses receive a tiny SSE client script at serve time;
published files are untouched.
"""
from __future__ import annotations
import argparse, http.server, json, mimetypes, os, queue, shutil, socketserver, subprocess, sys, threading, time, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import siteconfig as cfg


def build_snapshot():
    roots = []
    if cfg.MODE == "js":
        roots = [
            cfg.UPSTREAM / "docs" / "src" / "content" / "docs",
            cfg.UPSTREAM / "docs" / "astro.config.mjs",
            cfg.UPSTREAM / "examples" / "docs",
            cfg.UPSTREAM / "packages",
        ]
    else:
        roots = [
            cfg.UPSTREAM / "docs",
            cfg.UPSTREAM / "src" / "agents",
            cfg.UPSTREAM / "mkdocs.yml",
        ]
    roots += [ROOT / "templates", ROOT / "public" / "assets", ROOT / ".nift" / "config.json", ROOT / "scripts" / "siteconfig.py"]
    snap = {}
    for r in roots:
        if r.is_file():
            try:
                st = r.stat(); snap[str(r)] = (st.st_mtime_ns, st.st_size)
            except OSError:
                pass
        elif r.is_dir():
            for dirpath, dirnames, filenames in os.walk(r):
                dirnames[:] = [d for d in dirnames if d not in ("node_modules", ".git", "__pycache__", "dist", ".venv")]
                for fn in filenames:
                    p = Path(dirpath) / fn
                    if p.suffix in (".pyc",):
                        continue
                    try:
                        st = p.stat(); snap[str(p)] = (st.st_mtime_ns, st.st_size)
                    except OSError:
                        pass
    return snap


class State:
    def __init__(self):
        self.clients = set()
        self.lock = threading.Lock()
        self.status = {"building": False, "last_ok": True, "builds": 0, "last_seconds": 0.0, "last_error": ""}


def broadcast(state: State, event: str, data: str):
    msg = f"event: {event}\ndata: {data}\n\n".encode("utf-8")
    with state.lock:
        dead = []
        for q in state.clients:
            try:
                q.put_nowait(msg)
            except Exception:
                dead.append(q)
        for q in dead:
            state.clients.discard(q)


def run_build(state: State, args: list[str]):
    state.status["building"] = True
    t0 = time.perf_counter()
    proc = subprocess.run([sys.executable, "scripts/build.py", *args], cwd=ROOT, capture_output=True, text=True)
    state.status["last_seconds"] = round(time.perf_counter() - t0, 3)
    state.status["builds"] += 1
    state.status["building"] = False
    if proc.returncode != 0:
        state.status["last_ok"] = False
        state.status["last_error"] = (proc.stderr or proc.stdout)[-2000:]
        print(proc.stderr[-2000:], file=sys.stderr, flush=True)
        broadcast(state, "error", json.dumps({"seconds": state.status["last_seconds"]}))
        return False
    state.status["last_ok"] = True
    state.status["last_error"] = ""
    broadcast(state, "reload", json.dumps({"seconds": state.status["last_seconds"], "builds": state.status["builds"]}))
    return True


def watch_loop(state: State, stop: threading.Event, poll: float):
    snap = build_snapshot()
    while not stop.is_set():
        time.sleep(poll)
        while state.status["building"] and not stop.is_set():
            time.sleep(0.03)
        new = build_snapshot()
        if new != snap:
            # debounce editor save bursts
            time.sleep(0.04)
            new = build_snapshot()
            if new == snap:
                continue
            snap = new
            run_build(state, [])


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "NiftDev/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        base = cfg.BASE.rstrip("/")
        if path == base + "/__dev/events":
            return self.sse()
        if path == base + "/__dev/status":
            payload = json.dumps(self.server.state.status).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload))); self.send_header("Cache-Control", "no-store"); self.end_headers()
            self.wfile.write(payload); return
        if not path.startswith(base + "/") and path != base and path != base + "/":
            self.send_error(404); return
        rel = path[len(base):] if path.startswith(base) else "/"
        if rel in ("", "/"):
            rel = "/index.html"
        if rel.endswith("/"):
            rel += "index.html"
        target = (cfg.PUBLIC / rel.lstrip("/")).resolve()
        try:
            target.relative_to(cfg.PUBLIC.resolve())
        except Exception:
            self.send_error(403); return
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            self.send_error(404); return
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        data = target.read_bytes()
        if target.suffix == ".html" and ctype.startswith("text/html"):
            inject = f'<script>(function(){{try{{var es=new EventSource("{base}/__dev/events");es.addEventListener("reload",function(){{location.reload();}});}}catch(e){{}}}})();</script>'.encode()
            idx = data.rfind(b"</body>")
            if idx >= 0:
                data = data[:idx] + inject + data[idx:]
            else:
                data += inject
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except BrokenPipeError:
            pass

    def sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q: queue.Queue = queue.Queue()
        with self.server.state.lock:
            self.server.state.clients.add(q)
        try:
            self.wfile.write(b": connected\n\n"); self.wfile.flush()
            while not self.server.stop_event.is_set():
                try:
                    msg = q.get(timeout=1.0)
                    self.wfile.write(msg); self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": ping\n\n"); self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            with self.server.state.lock:
                self.server.state.clients.discard(q)
            try:
                self.close_connection = True
            except Exception:
                pass


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--poll", type=float, default=0.12)
    ap.add_argument("--cold", action="store_true")
    ap.add_argument("--no-watch", action="store_true")
    args = ap.parse_args()
    t0 = time.perf_counter()
    state = State()
    initial = ["--cold"] if args.cold else []
    ok = run_build(state, initial)
    srv = Server((args.host, args.port), Handler)
    srv.state = state
    stop = threading.Event()
    srv.stop_event = stop
    if not args.no_watch:
        threading.Thread(target=watch_loop, args=(state, stop, args.poll), daemon=True).start()
    print(f"DEV_READY base={cfg.BASE} host={args.host} port={args.port} initial_ok={ok} startup_seconds={round(time.perf_counter()-t0,3)}", flush=True)
    try:
        srv.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set(); srv.shutdown(); srv.server_close()


if __name__ == "__main__":
    main()
