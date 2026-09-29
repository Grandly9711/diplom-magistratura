# Read-only review Claude slice 3: cluster binding (29.09.2026)

Reviewed `handoff/M0.2-slice3-cluster-binding-2026-09-29.patch` against the current code. I did not edit the reviewed files. The full `go test -buildvcs=false -count=1 ./...`, `go build -buildvcs=false ./...`, and `go vet -buildvcs=false ./...` pass on the current tree. The test below ran only in `/tmp/diplom-review.p2aa89/repo`, a copy of the tree.

## R1 — context can be rebound after `--kube-cluster` verification

- **File:** `internal/integration/kubernetes.go:398–410`, then `internal/integration/integration.go:260–270` and `internal/integration/kubernetes_resilience.go:180–184`.
- **Reproduction:** use context `lab-admin` with `--kube-cluster lab`. Let `verifyKubernetesClusterBinding` read `lab`, then let another process change that named context in the shared kubeconfig to `prod` before the next `kubectl --context lab-admin cluster-info` or fault. A temporary Go test in a copy of the repo modelled these two calls with a runner whose context binding changed between calls. `go test -buildvcs=false -count=1 ./internal/integration -run TestReviewClusterBindingCanChangeAfterVerification -v` passed, logging `config view ... cluster` with `lab` followed by `--context lab-admin cluster-info` resolving to `prod`.
- **Expected:** once a binding is accepted for a live operation, subsequent API calls use the same kubeconfig snapshot and refuse a changed binding before any effect.
- **Actual:** the check is a one-time read of the shared kubeconfig. Subsequent calls resolve the context name again; the selected cluster can change between calls. Resilience repeats the binding check at entry, but it does not freeze the binding for later faults.
- **Suggested fix:** take a private, restricted, minified kubeconfig snapshot for the selected context and use it for all calls in one live operation, as the generated Deploy stage does. Check its cluster name before the first API call and remove it at completion. Until then, describe `--kube-cluster` as a check of the kubeconfig at one instant, not stable cluster authorization.

The test uses a fake runner rather than a live Kubernetes cluster. This is a remaining isolation gap for trusted delivery; the current tree remains a legacy demo.

## Re-review of v2

`M0.2-slice3-cluster-binding-2026-09-29.v2.patch` closes R1 for the named-context rebinding scenario. The code takes a private 0600 kubeconfig snapshot before checking the cluster, routes the following live and resilience `kubectl` calls through that snapshot, and removes it at operation exit. I traced all Kubernetes API calls in `internal/integration` and found no bypass in the live or resilience path. Kubernetes' `config view` implementation applies `--context` to `--minify` before flattening: <https://github.com/kubernetes/kubectl/blob/master/pkg/cmd/config/view.go#L766-L800>.

I independently ran the four cluster-binding tests (exit 0), `go test -buildvcs=false -race -count=2 ./...` (exit 0), `go build -buildvcs=false ./...` (exit 0), `go vet -buildvcs=false ./...` (exit 0), `gofmt -l .` (empty), `bash -n minikube.sh scripts/*.sh` (exit 0), and the three fake-command shell tests (exit 0). The executable `kubectl` is absent in this environment, so a real kubectl or cluster path remains untested. A kubeconfig snapshot also does not prove the identity behind the server URL.
