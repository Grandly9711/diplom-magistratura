package generator

// Pytest exit 5 means no tests collected, not a passing test suite. Preserve
// every exit code and provide a distinct diagnostic for that case.
func pytestCommand(command string) string {
	return `pytest_status=0
` + command + ` || pytest_status=$?
if [ "$pytest_status" -eq 5 ]; then
  echo "Test outcome: no-tests (pytest collected no tests)" >&2
fi
exit "$pytest_status"`
}

// Capture output without a pipe that would replace the command's exit status
// with tee's. The subshell keeps command-local exit/env changes isolated. Do not
// place it inside an if/OR list: that would disable errexit inside the command.
func captureCommandOutput(command, output string) string {
	return `set +e
(
  set -e
` + command + `
) > ` + shellArg(output) + ` 2>&1
command_status=$?
set -e
output_status=0
cat ` + shellArg(output) + ` || output_status=$?
if [ "$command_status" -ne 0 ]; then exit "$command_status"; fi
exit "$output_status"`
}
