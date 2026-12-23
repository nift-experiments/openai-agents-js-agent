if(getenv("NIFT_SKIP_PREPARE") == "1") {
  print("Documentation preparation already completed.")
} else {
  print("Preparing documentation pages before Nift rendering...")
  result := run("bash", "scripts/run_prepare.sh")
  if(result.stdout != "") { print(result.stdout) }
  if(result.exit_code != 0) { throw error("Documentation preparation failed. " + result.stderr, "user.prepare") }
  print("Preparation complete; starting Nift page rendering.")
}
