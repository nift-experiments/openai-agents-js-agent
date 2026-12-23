from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream"
DOCS_ROOT = UPSTREAM / "docs" / "src" / "content" / "docs"
GENERATED = ROOT / "generated"
CONTENT = ROOT / "content"
PUBLIC = ROOT / "public"

PROJECT = "openai-agents-js"
SITE_TITLE = "OpenAI Agents SDK"
SITE_SUBTITLE = "TypeScript"
BASE = "/openai-agents-js"
SITE_ORIGIN = "https://nift-experiments.github.io"
UPSTREAM_COMMIT = "61d98448a633532b1f3b70665a189895bec49e0c"

LOCALES = ["en", "ja", "ko", "zh"]
LOCALE_LABELS = {"en": "English", "ja": "日本語", "ko": "한국어", "zh": "中文"}
LANG_CODES = {"en": "en", "ja": "ja", "ko": "ko", "zh": "zh"}
DEFAULT_LOCALE = "en"
VARIANT = "agent"  # or "agent"
SHARED_API_BODIES = False
COMPACT_SEARCH = True
MODE = "js"

API_GROUPS = {
    "core": {
        "packages": ["agents-core"],
        "outputs": ["openai/agents-core"],
        "configs": [
            {"out": "openai/agents-core", "pkg": "agents-core", "entry": "packages/agents-core/src/index.ts"},
        ],
    },
    "openai": {
        "packages": ["agents-core", "agents-openai"],
        "outputs": ["openai/agents-openai"],
        "configs": [
            {"out": "openai/agents-openai", "pkg": "agents-openai", "entry": "packages/agents-openai/src/index.ts"},
        ],
    },
    "realtime": {
        "packages": ["agents-core", "agents-realtime"],
        "outputs": ["openai/agents-realtime"],
        "configs": [
            {"out": "openai/agents-realtime", "pkg": "agents-realtime", "entry": "packages/agents-realtime/src/index.ts"},
        ],
    },
    "agents": {
        "packages": ["agents-core", "agents-openai", "agents-realtime", "agents"],
        "outputs": ["openai/agents", "openai/agents/realtime"],
        "configs": [
            {"out": "openai/agents", "pkg": "agents", "entry": "packages/agents/src/index.ts"},
            {"out": "openai/agents/realtime", "pkg": "agents", "entry": "packages/agents/src/realtime/index.ts"},
        ],
    },
    "extensions": {
        "packages": ["agents-core", "agents", "agents-extensions"],
        "outputs": ["openai/agents-extensions", "openai/agents-extensions/a2a"],
        "configs": [
            {"out": "openai/agents-extensions", "pkg": "agents-extensions", "entry": "packages/agents-extensions/src/index.ts"},
            {"out": "openai/agents-extensions/a2a", "pkg": "agents-extensions", "entry": "packages/agents-extensions/src/a2a/index.ts"},
        ],
    },
}

UI = {
    "en": {
        "search": "Search", "search_placeholder": "Search documentation…", "search_empty": "No matching pages.",
        "theme": "Theme", "menu": "Menu", "on_this_page": "On this page", "previous": "Previous", "next": "Next",
        "copy": "Copy", "copied": "Copied", "skip": "Skip to content", "edit": "Source",
        "disclaimer": "Unofficial Nift migration experiment. Not affiliated with or endorsed by OpenAI.",
        "api": "API reference", "docs": "Documentation", "language": "Language",
    },
    "ja": {
        "search": "検索", "search_placeholder": "ドキュメントを検索…", "search_empty": "該当するページはありません。",
        "theme": "テーマ", "menu": "メニュー", "on_this_page": "このページの内容", "previous": "前へ", "next": "次へ",
        "copy": "コピー", "copied": "コピーしました", "skip": "本文へスキップ", "edit": "ソース",
        "disclaimer": "本サイトは Nift 移行の非公式な実験です。OpenAI とは提携しておらず、承認も受けていません。",
        "api": "API リファレンス", "docs": "ドキュメント", "language": "言語",
    },
    "ko": {
        "search": "검색", "search_placeholder": "문서 검색…", "search_empty": "일치하는 페이지가 없습니다.",
        "theme": "테마", "menu": "메뉴", "on_this_page": "이 페이지의 내용", "previous": "이전", "next": "다음",
        "copy": "복사", "copied": "복사됨", "skip": "본문으로 건너뛰기", "edit": "소스",
        "disclaimer": "이 사이트는 비공식 Nift 마이그레이션 실험입니다. OpenAI와 제휴하거나 OpenAI의 승인을 받지 않았습니다.",
        "api": "API 레퍼런스", "docs": "문서", "language": "언어",
    },
    "zh": {
        "search": "搜索", "search_placeholder": "搜索文档…", "search_empty": "没有匹配的页面。",
        "theme": "主题", "menu": "菜单", "on_this_page": "本页内容", "previous": "上一页", "next": "下一页",
        "copy": "复制", "copied": "已复制", "skip": "跳到正文", "edit": "源代码",
        "disclaimer": "本项目是独立的 Nift 迁移实验，与 OpenAI 无关，也不受 OpenAI 认可或背书。",
        "api": "API 参考", "docs": "文档", "language": "语言",
    },
}
