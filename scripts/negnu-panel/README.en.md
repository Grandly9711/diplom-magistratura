# NeGNU SHUE dashboard for the Argo CD lab

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

This directory contains dashboard sources only. Stop the dashboard before copying the files into a separate, provisioned lab directory. The lab needs local Git, K3s, Argo CD, images A and B, release configuration, Syft, a kubectl wrapper and [PostgreSQL with migrations 001 and 002](../../sql/argoverify-audit/README.en.md). Prepare a restricted private directory with id, observer and database profiles, plus config, images, public, workdir, tools and REVISION. Keep credentials, keys, binaries, logs and K3s data outside the repository.

Set STAND to the absolute lab path and build the Linux binaries from the repository root.

```bash
go -C cmd/negnu build -mod=readonly -buildvcs=false -o "$STAND/tools/negnu" .
CGO_ENABLED=0 go -C cmd/negnu build -mod=readonly -buildvcs=false -o "$STAND/tools/vault" ./vault
```

<a id="record"></a>

## Initial enrollment

Only run these steps for a new instance with an existing nonempty log and a verified private/audit-checkpoint.json. If you suspect tampering, recover the original store and pinned key from a trusted backup. Never enroll from a suspect database.

```bash
cd "$STAND"
umask 077
./anchor.py init
./operators.py init firstadmin
openssl req -x509 -newkey rsa:3072 -nodes -keyout private/panel.key -out private/panel.crt -days 365 -subj /CN=localhost -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1'
./access-setup.sh
./operators.py passwd firstadmin
python3 -I -B -u lab/server.py
```

On subsequent starts use the lab start.sh, which runs access-setup.sh after PostgreSQL. The registry, pinned public key and receipt volume persist. To shut down manually, stop the dashboard, the shue-live-anchor user service and then run ./anchor.py stop. Verify the local certificate fingerprint against the browser. Keep the ports local. The dashboard uses https://localhost:18768/ and the sample /health and /service use 127.0.0.1:18767.

## Permissions

| Dashboard role | Allowed operations |
| --- | --- |
| operator | Read state and recent summaries, deploy A or B, restore A, test readiness, scan and check reports |
| auditor | Read and investigate incidents, download JSONL, SBOM and signed checkpoints |
| admin | Both sets of permissions, change rollback policy and pause sampling |
| probe | Service token for limited /state and POST /run/sample |

Permissions apply to the dashboard. Configure Argo CD, Kubernetes, OS and PostgreSQL access separately. The lab owner manages accounts locally. Keep the owner shell, Docker and private files out of operator accounts.

```bash
./operators.py add ivan operator
./operators.py add olga auditor
./operators.py list
./operators.py role ivan auditor
./operators.py disable ivan
./operators.py enable ivan
./operators.py passwd ivan
```

Enter 15–128 characters interactively. The dashboard stores a salted scrypt result in private/operators.sqlite3. Five failures trigger a minute of throttling. Password or role changes and deactivation revoke sessions on the next request. Sessions live in memory for up to eight hours with a 30-minute idle timeout. Polling and audit searches do not renew it. The server checks Origin, the session and a separate request token. Search for a username or login_session in the audit log. A failed login only records a claimed_name. Local account changes carry the OS user ID.

## Verification and tests

```bash
./anchor.py check
python3 -I -B test_checkpoint.py
python3 -I -B test_access.py
```

The first test uses a disposable database from a pinned local PostgreSQL 18 image and a temporary key. It checks edited rows, a recomputed chain and truncation. The access test needs a running release A. It creates test- accounts, requests a sample and disables the accounts afterwards. Audit events persist. Check for enabled test accounts if interrupted.

See the [external verification protocol and limits](../../sql/argoverify-audit/README.en.md#external-verification). Failed verification blocks dashboard commands and automatic rollback. Argo CD sync, observation and diagnostics continue independently.
