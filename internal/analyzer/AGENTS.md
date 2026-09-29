# Analyzer Context

The analyzer inspects a target project directory and returns `domain.ProjectInfo`.

## What It Detects

- Language/framework/type from files such as `package.json`, `requirements.txt`, `pom.xml`, `go.mod`, `composer.json`, and `*.csproj`.
- Dependencies from common manifest files.
- Structure flags such as monorepo, microservices, and dockerized.
- Testing presence from automation targets or conventional test file names.
- Build and deployment hints such as Docker, docker-compose, Kubernetes, Helm, Kustomize, and Skaffold.

## Change Guidance

- Treat missing or malformed files as "not detected"; analyzer should not fail hard for ordinary project variation.
- Keep detection conservative. Prefer false negatives over confident but noisy guesses.
- If a new detection result affects generation, update `internal/generator` tests as well.
- Add focused fixture-style tests in `analyzer_test.go` using temporary directories.
