# Integration Context

This package performs program-level integration checks for generated Jenkins CI/CD pipelines.

## Responsibilities

- Analyze a target project.
- Generate a Jenkinsfile into an isolated output directory.
- Validate the generated pipeline structure and expected stages.
- Optionally check required local tools and run live Kubernetes/minikube readiness checks.

## Change Guidance

- Keep default checks safe: they should not start clusters or execute project commands unless an explicit option enables that behavior.
- Add checks as report entries instead of printing directly from the package.
- Keep CLI formatting in `internal/cli`; this package should return structured results.
