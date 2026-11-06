# Read-only review of Claude's k3s example update (29.09.2026)

Reviewed `M0.2-k3s-example-target-2026-09-29.patch` and the current `Jenkinsfile.k3s.example` / `K3S_IOT_SETUP.md`. I did not edit either reviewed file. Groovy and Jenkins are unavailable here; the shell behavior below was reproduced with fake commands and the local CLI.

## K1 — Jenkinsfile silently supplies a namespace for live checks

- **File:** `Jenkinsfile.k3s.example:12,73,97`.
- **Scenario:** leave `K8S_NAMESPACE` untouched (or blank) when running a job with `RUN_K3S_CHECKS=true`, while setting context, workload and container. The pipeline's `defaultValue: 'default'` and `?: 'default'` add `--namespace default` to `test-pipeline` without an explicit namespace choice. I reproduced the CLI side with `go run -buildvcs=false . test-pipeline . --deploy --kubernetes-runtime k3s --image registry.local/demo/app --run-kubernetes-checks --kube-context demo --namespace default --workload api --container application --output /tmp/diplom-review-k3s-output --output-report /tmp/diplom-review-k3s-report.json`: it passed the exact-target gate and reached the tool check (then failed because kubectl is absent).
- **Expected:** the wrapper preserves the CLI's requirement for an explicitly supplied namespace before live checks.
- **Actual:** a defaulted value becomes indistinguishable from an explicit choice; the job can check `default` without the operator naming it. This is the same bypass pattern previously fixed in `check-pipeline-on-project.sh`.
- **Suggested fix:** make the parameter default empty, reject an empty/whitespace namespace when live checks are enabled, and pass only the checked value. If the intent is to preauthorize namespace `default` in the job definition, state that policy explicitly instead of calling it an operator choice.

## K2 — k3s generation examples still select the shared current context

- **File:** `K3S_IOT_SETUP.md:55–62,75–88,206–213` (compare the new guidance at lines 6–10).
- **Scenario:** run any of those `go run . generate ... --deploy --kubernetes-runtime k3s` examples without `--kube-context`. I reproduced it with the same flags against this repository and `--output /tmp/diplom-review-k3s-generate`; the generated Jenkinsfile contains `target_context=$(kubectl config current-context)` and `Legacy demo deploy`.
- **Expected:** examples following the guide's explicit-context instruction generate a pipeline for the named k3s context.
- **Actual:** these examples generate the legacy current-context path. The corrected `test-pipeline` examples do name `k3s-edge`, but they do not correct an independently generated Jenkinsfile.
- **Suggested fix:** add `--kube-context k3s-edge` to every k3s `generate --deploy` example, including the kube-bench example, and explain that the name is illustrative.

## K3 — realtime snapshot can observe another cluster after context rebinding

- **File:** `Jenkinsfile.k3s.example:138–145`.
- **Scenario:** `K8S_CONTEXT=edge`, `K8S_CLUSTER=lab`; the integration stage verifies `edge -> lab`, then another process rebinds the shared `edge` context to `prod` before the Realtime Snapshot stage. That stage takes a fresh private snapshot and checks only that its current-context name is `edge`. I ran the exact shell selection/check sequence with fake kubectl returning `current-context: edge, cluster: prod`: it exited 0 and reported `expected-cluster=lab actual-cluster=prod`.
- **Expected:** a configured `K8S_CLUSTER` is checked before the watch script reads Kubernetes state, so its result belongs to the same target as the integration report.
- **Actual:** the watch script can read `prod` while the earlier integration report refers to `lab`. This path is read-only; no cluster mutation was demonstrated.
- **Suggested fix:** after creating the watch snapshot, compare its selected cluster name with `K8S_CLUSTER` when supplied and refuse a mismatch before running the watch script. A shared snapshot for the whole job would also prevent name rebinding between stages.

## Re-review of K1–K3 fixes (29.09.2026)

Reviewed `M0.2-k3s-example-target-fix-2026-09-29.patch` against the current two files. No changes were made to the reviewed slice.

- **K1 closed.** `K8S_NAMESPACE` now defaults to empty; neither stage substitutes `default`. Integration Test rejects an empty namespace when `RUN_K3S_CHECKS` is true, and Realtime Snapshot rejects it independently. The local CLI reproduction without `--namespace` returned `Error: live Kubernetes checks require an exact target: --namespace` (exit 1).
- **K2 closed.** All three `generate --deploy --kubernetes-runtime k3s` examples and the shell helper example include `--kube-context k3s-edge`. Running `go run -buildvcs=false . generate . --deploy --kubernetes-runtime k3s --kube-context k3s-edge --image registry.local/demo/app --output /tmp/diplom-review-k3s-generate-fixed` returned exit 0; the generated Deploy script contains `target_context=k3s-edge` and does not contain the no-context legacy branch.
- **K3 closed for a configured `K8S_CLUSTER`.** The Realtime Snapshot block checks the selected cluster inside its private kubeconfig before the watch command. Repeating the prior fake-kubectl scenario (`edge -> prod`, `K8S_CLUSTER=lab`) with the new block returned exit 1 and `watch context edge is not bound to cluster lab`; the watch marker was not reached, and the temporary kubeconfig was removed. The initial Check K3s Context stage also checks the configured cluster.

The cluster name remains optional. With `K8S_CLUSTER` empty, the example still cannot detect a context name rebound to another cluster between stages; this is an acknowledged limit of the example. Groovy/Jenkins and a live Kubernetes cluster were not available for this review. K1–K3 require no further changes for this review scope.
