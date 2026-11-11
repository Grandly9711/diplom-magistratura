# Kubernetes Context

`jenkins/` defines the isolated build controller, disposable build roles and
admission policy. `ci/observer.yaml` grants the separate trusted observer
read-only access within its enrolled namespace.

Follow the role and image enrollment documented in `jenkins/AGENTS.md`.
Keep source and runtime credentials distinct. Exercise scope changes in the
owned `conformance/jenkinsisolation` or `conformance/ciscope` stand.
