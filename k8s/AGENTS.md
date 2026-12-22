# Kubernetes в NeGNU SHUE

Если в корне есть локальный `AGENTS.md`, применяй его правила. Сначала определи профиль. В основном режиме [argocd/negnu](argocd/negnu) Argo CD применяет Deployment и DeploymentVerification. Каталог application предназначен для приложения. Каталог platform с CRD и RBAC, а также компонент настроек Argo CD обслуживает администратор. Не расширяй права наблюдателя до изменения нагрузки. Проверяй манифесты и здоровье по [инструкции](../cmd/negnu/OPERATIONS.md).

Каталоги intake, retain-pair, lifecycle-finalizer и status-rehearsal относятся к самостоятельному режиму SecureWorkload. Не смешивай их регистрацию, финализаторы и права с основным режимом.

`jenkins/` defines the isolated build controller, disposable build roles and
admission policy. `ci/observer.yaml` grants the separate trusted observer
read-only access within its enrolled namespace.

Follow the role and image enrollment documented in `jenkins/AGENTS.md`.
Keep source and runtime credentials distinct. Exercise scope changes in the
owned `conformance/jenkinsisolation` or `conformance/ciscope` stand.
