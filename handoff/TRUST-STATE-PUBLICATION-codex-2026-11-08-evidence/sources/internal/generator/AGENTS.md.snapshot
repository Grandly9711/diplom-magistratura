# Generator Context

The generator converts `domain.ProjectInfo` plus `domain.Config` into a Jenkins CI/CD file and writes it to disk.

## Supported Platform

- `jenkins` writes `Jenkinsfile`.

## Key Behavior

- Build/test commands come from explicit automation targets first, then language defaults.
- Deployment strategy is selected from explicit config first, then detected project deployment hints.
- Kubernetes-like deployments bootstrap minikube from Jenkins before applying manifests or running deployment tools.
- Docker-only deployments build the image inside minikube and create/update a Kubernetes Deployment with `kubectl`.
- Kubernetes-like deployments may include kube-hunter commands when security is enabled.
- Python gets a proactive test stage when testing is enabled, even if tests were not detected.

## Change Guidance

- Keep generated output deterministic; tests often assert string fragments.
- Escape shell commands before embedding them in Jenkins Groovy strings.
- When adding a deployment strategy, update naming, command generation, and security-scan behavior deliberately.
