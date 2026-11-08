package generator

import (
	"encoding/json"
	"fmt"
	"strings"

	"pipeline-tool/internal/domain"
)

// This reports process evidence only. Scanner coverage and policy evaluation
// require versioned adapters; exit zero alone must not make a security gate pass.
func scannerSteps(name, command string) []string {
	return []string{
		"        catchError(buildResult: 'FAILURE', stageResult: 'FAILURE', catchInterruptions: false) {",
		"        script {",
		fmt.Sprintf("          def exitCode = sh(script: '%s', returnStatus: true)", escapeGroovySingleQuoted(command)),
		"          def details = [:]",
		fmt.Sprintf("          if (fileExists('%s-process.status')) {", name),
		fmt.Sprintf("            readFile('%s-process.status').readLines().each { line ->", name),
		"              def pair = line.split('=', 2)",
		"              if (pair.length == 2) { details[pair[0]] = pair[1] }",
		"            }",
		"          }",
		"          def policyOutcome = details['status'] == 'failed_checks' ? 'failed_checks' : 'not_evaluated'",
		fmt.Sprintf("          def report = [scanner: '%s', command_exit_code: exitCode, process: details, coverage: 'unknown', policy: policyOutcome]", name),
		fmt.Sprintf("          writeFile file: '%s-result.json', text: groovy.json.JsonOutput.toJson(report) + '\\n'", name),
		fmt.Sprintf("          if (policyOutcome == 'failed_checks') { error(\"%s reported failed checks (exit ${exitCode}); see %s-result.json\") }", name, name),
		fmt.Sprintf("          if (exitCode != 0) { error(\"%s process failed or incomplete (exit ${exitCode}); see %s-result.json\") }", name, name),
		fmt.Sprintf("          unstable('%s process completed; security coverage and policy are not verified')", name),
		"        }",
		"        }",
	}
}

func scannerPodManifest(name, image string, args []string) string {
	manifest := map[string]interface{}{
		"apiVersion": "v1", "kind": "Pod",
		"metadata": map[string]interface{}{"generateName": "pipeline-" + name + "-"},
		"spec": map[string]interface{}{
			"restartPolicy": "Never", "activeDeadlineSeconds": 300,
			"containers": []interface{}{map[string]interface{}{"name": "scanner", "image": image, "args": args}},
		},
	}
	data, _ := json.Marshal(manifest) // All fields above have JSON-supported types.
	return string(data)
}

func podScannerCommand(name, image string, args []string, failedChecksExit string) string {
	return podScannerCommandWithContext(name, image, args, failedChecksExit,
		`scan_context=$(kubectl config current-context 2>> `+name+`-diagnostics.txt)`)
}

// podScannerCommandForTarget is used when generating Jenkins scanner stages.
// It binds every scanner Pod operation to the configured context, or to the
// selected minikube profile. A missing or mismatched context stops the scanner
// before Pod creation; a runtime without an explicit context remains a legacy
// demo and captures the agent's current context once. This does not authorize
// the scanner namespace or the application's exact workload.
func podScannerCommandForTarget(config domain.Config, name, image string, args []string, failedChecksExit string) string {
	contextName := strings.TrimSpace(config.Deployment.KubernetesContext)
	var selectContext string
	switch {
	case contextName != "" && kubernetesRuntime(config) == domain.KubernetesRuntimeMinikube:
		selectContext = `scan_context=` + shellArg(contextName) + `
[ "$scan_context" = "${MINIKUBE_PROFILE:-minikube}" ] || { echo "Scanner context differs from minikube profile" >> ` + name + `-diagnostics.txt; exit 70; }`
	case contextName != "":
		selectContext = `scan_context=` + shellArg(contextName)
	case kubernetesRuntime(config) == domain.KubernetesRuntimeMinikube:
		selectContext = `scan_context="${MINIKUBE_PROFILE:-minikube}"`
	default:
		selectContext = `scan_context=$(kubectl config current-context 2>> ` + name + `-diagnostics.txt)`
	}
	if clusterName := strings.TrimSpace(config.Deployment.KubernetesCluster); clusterName != "" {
		selectContext += `
scan_cluster=$(kube config view --minify -o 'jsonpath={.contexts[0].context.cluster}' 2>> ` + name + `-diagnostics.txt) || exit 70
[ "$scan_cluster" = ` + shellArg(clusterName) + ` ] || { echo "Scanner context is bound to another cluster" >> ` + name + `-diagnostics.txt; exit 70; }`
	}
	selectContext += `
kube cluster-info >/dev/null 2>> ` + name + `-diagnostics.txt || exit 70`
	return podScannerCommandWithContext(name, image, args, failedChecksExit, selectContext)
}

func podScannerCommandWithContext(name, image string, args []string, failedChecksExit, selectContext string) string {
	// name is a generator-owned scanner identifier, never a user-supplied path.
	return `set -eu
scan_status=not_started
scanner_exit=unknown
failed_checks_exit=` + shellArg(failedChecksExit) + `
cleanup_status=not_created
logs_status=not_collected
pod_name=
pod_namespace=
pod_uid=
: > ` + name + `-process.status
: > ` + name + `-report.json
: > ` + name + `-diagnostics.txt
kube() { kubectl --context="$scan_context" --request-timeout=10s "$@"; }
collect_logs() {
  logs_status=unverified
  current_uid=$(kube get "pod/$pod_name" --namespace "$pod_namespace" -o 'jsonpath={.metadata.uid}' 2>> ` + name + `-diagnostics.txt) || return 1
  [ "$current_uid" = "$pod_uid" ] || return 1
  logs_status=error
  kube logs "pod/$pod_name" --namespace "$pod_namespace" -c scanner > ` + name + `-report.json 2>> ` + name + `-diagnostics.txt || return 1
  logs_status=unverified
  current_uid=$(kube get "pod/$pod_name" --namespace "$pod_namespace" -o 'jsonpath={.metadata.uid}' 2>> ` + name + `-diagnostics.txt) || return 1
  [ "$current_uid" = "$pod_uid" ] || return 1
  logs_status=collected
}
finish_scan() {
  final_status=$?
  trap - 0 HUP INT TERM
  if [ -n "$pod_uid" ]; then
    if [ "$logs_status" = not_collected ] && [ "$scan_status" != target_changed ]; then
      if collect_logs; then logs_status=partial; fi
    fi
    cleanup_status=failed
    if printf '{"apiVersion":"v1","kind":"DeleteOptions","preconditions":{"uid":"%s"}}' "$pod_uid" |
      kube delete --raw "/api/v1/namespaces/$pod_namespace/pods/$pod_name" -f - >> ` + name + `-diagnostics.txt 2>&1; then
      cleanup_status=delete_requested
      if kube wait --for=delete "pod/$pod_name" --namespace "$pod_namespace" --timeout=30s >> ` + name + `-diagnostics.txt 2>&1; then
        cleanup_status=deleted
      fi
    fi
    if [ "$cleanup_status" != deleted ] && [ "$final_status" -eq 0 ]; then final_status=75; fi
  fi
  printf 'status=%s\nscanner_exit_code=%s\nlogs=%s\ncleanup=%s\npod=%s\nnamespace=%s\nuid=%s\n' \
    "$scan_status" "$scanner_exit" "$logs_status" "$cleanup_status" "$pod_name" "$pod_namespace" "$pod_uid" > ` + name + `-process.status || { if [ "$final_status" -eq 0 ]; then final_status=74; fi; }
  exit "$final_status"
}
trap finish_scan 0
trap 'scan_status=interrupted; exit 130' INT
trap 'scan_status=interrupted; exit 129' HUP
trap 'scan_status=interrupted; exit 143' TERM
scan_status=context_error
` + selectContext + `
if [ -z "$scan_context" ]; then exit 70; fi
scan_status=create_unknown
cleanup_status=unknown
identity=$(` + commandWords("printf", "%s", scannerPodManifest(name, image, args)) + ` | kube create -f - -o 'jsonpath={.metadata.name}|{.metadata.namespace}|{.metadata.uid}' 2>> ` + name + `-diagnostics.txt)
case "$identity" in *'|'*'|'*) ;; *) exit 70;; esac
pod_name=${identity%%|*}
identity=${identity#*|}
pod_namespace=${identity%%|*}
candidate_uid=${identity#*|}
case "$pod_name" in ''|*[!a-z0-9-]*) exit 70;; esac
case "$pod_namespace" in ''|*[!a-z0-9-]*) exit 70;; esac
case "$candidate_uid" in ''|*[!a-z0-9-]*) exit 70;; esac
pod_uid=$candidate_uid
cleanup_status=pending
scan_status=running
attempt=0
while [ "$attempt" -lt 30 ]; do
  scan_status=observation_error
  observed=$(kube get "pod/$pod_name" --namespace "$pod_namespace" -o 'jsonpath={.metadata.uid}|{.status.containerStatuses[?(@.name=="scanner")].state.terminated.exitCode}' 2>> ` + name + `-diagnostics.txt)
  if [ "${observed%%|*}" != "$pod_uid" ]; then scan_status=target_changed; exit 70; fi
  scanner_exit=${observed#*|}
  if [ -n "$scanner_exit" ]; then
    case "$scanner_exit" in *[!0-9]* ) scan_status=invalid_exit; exit 70;; esac
    if [ "${#scanner_exit}" -gt 3 ] || [ "$scanner_exit" -gt 255 ]; then scan_status=invalid_exit; exit 70; fi
    scan_status=completed
	if [ -n "$failed_checks_exit" ] && [ "$scanner_exit" = "$failed_checks_exit" ]; then
	  scan_status=failed_checks
	elif [ "$scanner_exit" -ne 0 ]; then
	  scan_status=failed
	fi
    if collect_logs; then :; fi
    if [ "$scanner_exit" -ne 0 ]; then exit "$scanner_exit"; fi
    if [ "$logs_status" != collected ]; then scan_status=logs_error; exit 74; fi
    if [ ! -s ` + name + `-report.json ]; then scan_status=report_missing; exit 65; fi
    exit 0
  fi
  scanner_exit=unknown
  scan_status=running
  attempt=$((attempt + 1))
  if [ "$attempt" -lt 30 ]; then sleep 2; fi
done
scan_status=timeout
if collect_logs; then logs_status=partial; fi
exit 124`
}

func localScannerCommand(name, command string) string {
	return `set -eu
: > ` + name + `-process.status
: > ` + name + `-report.json
: > ` + name + `-diagnostics.txt
scanner_exit=unknown
scan_status=interrupted
finish_scan() {
  final_status=$?
  trap - 0 HUP INT TERM
  printf 'status=%s\nscanner_exit_code=%s\ncleanup=not_applicable\n' "$scan_status" "$scanner_exit" > ` + name + `-process.status || { if [ "$final_status" -eq 0 ]; then final_status=74; fi; }
  exit "$final_status"
}
trap finish_scan 0
trap 'exit 130' INT
trap 'exit 129' HUP
trap 'exit 143' TERM
set +e
timeout --signal=TERM --kill-after=10s 300s ` + command + ` > ` + name + `-diagnostics.txt 2>&1
scanner_exit=$?
set -e
scan_status=completed
case "$scanner_exit" in
  124) scan_status=timeout_or_exit_124; exit "$scanner_exit";;
  137) scan_status=killed_or_exit_137; exit "$scanner_exit";;
  125|126|127) scan_status=launcher_or_scanner_exit; exit "$scanner_exit";;
esac
if [ "$scanner_exit" -ne 0 ]; then scan_status=failed_or_denied; exit "$scanner_exit"; fi
if [ ! -s ` + name + `-report.json ]; then scan_status=report_missing; exit 65; fi`
}
