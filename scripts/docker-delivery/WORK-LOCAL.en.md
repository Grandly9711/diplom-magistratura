# Local working delivery circuit v2

<details>
<summary>In other languages</summary>

[Русский](WORK-LOCAL.md) · **English** · [简体中文](WORK-LOCAL.zh-CN.md)

</details>

<a id="локальный-рабочий-контур-доставки-v2"></a>

The `aprime-delivery-work` circuit serves one separately registered `observation_witness` stream. OperationStore, independent floor and loopback mTLS-feed work in separate containers. Compose launches relay and consumer at 2 second intervals after the release of worker.

<a id="развёртывание"></a>

## Deployment

When first launched, `work-local.py init` uses existing real NeGNU SHUE fixture to record initial signed inputs. Temporary kind and OpenBao are required during this registration. There are two PostgreSQL s, feed, relay and consumer. Repeated `init` for an existing directory fails, maintaining a previously recorded state.

The team uses local images from [profile](README.en.md) and prepared qualification tools. Specify existing paths to the cached kind, kubectl, manifest, and OCI images.

~~~sh
python3 -I -B scripts/docker-delivery/work-local.py init \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI" \
  --kind-subnet 172.30.227.0/24
~~~

Created `tmp/delivery-work/delivery.env` contains local paths and the tag `d4aa3ed5`. The `tmp/delivery-work` directory separates the two PGDATA, checkpoint, configurations and certificates. This directory is designed to save state between launches. Relay has TLS access to source and queue, consumer access to feed and floor. The private publishing key is available to a separate one-time publisher command. For initial registration, the TLS certificates and the root Witness are valid for up to seven days. Each signed event saves a window of 30 seconds.

<a id="состояние-и-перезапуск"></a>

## Status and restart

~~~sh
docker compose --env-file tmp/delivery-work/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-delivery-work ps
docker compose --env-file tmp/delivery-work/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-delivery-work logs --tail 80
~~~

Use `docker compose stop` with the same arguments to stop your schedule. Use `up -d --no-build --pull never` to start the schedule. Existing databases and feed can be started by the `docker start aprime-delivery-work-operationstore aprime-delivery-work-floor aprime-delivery-work-feed` command after manual stop. PostgreSQL stores the configuration and server TLS files along with the data.

<a id="защищённый-create-через-proxy"></a>

## Secure Create through Proxy

For the Create worker, a separate local scope is added to the Docker Compose `aprime-delivery-work` project. It includes its own OperationStore, policy head and Dispatch Authority in three PostgreSQL and Kubernetes in permanent kind. Current OperationStore publications, independent floor and checkpoint are used to check the safety of the contour. The Create state is stored in `tmp/dispatch-work`. Each PostgreSQL receives its own PGDATA and TLS. Kind data in `/var` is connected from `tmp/dispatch-work/kind-data` in the project section.

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-local.py init \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI"
~~~

`init` uses cached images and real-world admission, Guard and Executor v2. Operator bootstrap registers one local edition for `test-ns/test-app`. Proxy performs Create after validating an independent COMMIT. In a validation, a separate Observe credential reads UID from Kubernetes, and an audit associates it with a single Create. The same task must be repeated without the second POST.

Proxy runs a one-time job in [Compose profile](dispatch-compose.yaml). Four internal networks connect it to registered PostgreSQL and Kubernetes. Client, policy head reader, Dispatch Authority client and current work files are connected to read-only. The administrative kubeconfig, PGDATA and signature keys are stored separately with the local operator. Storage containers and kind store data between restarts. The task container ends and saves the exit code to Docker.

After independent approval of the new work, the operator registers it with Dispatch Authority and places `proxy.json`, `request.json` and `capsule.json` in `tmp/dispatch-work/work/<WorkID>`. In `Executor.Policy.PolicyFile`, specify `/work/capsule.json`. The launch uses saved pins of containers, route and image.

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-local.py run <WorkID>
~~~

The verification team reads saved Create, valid Deployment, three storages and floor with checkpoint. It checks the original UID, local consume and external resolution, as well as the installed Docker profile. For this check, you need the operator kubeconfig from the scope registration.

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-local.py verify --kubectl "$APRIME_KUBECTL"
~~~

Long-term local scope certificates are issued for 30 days. Guard time, release authorization, qualifications and policy capsule are checked for each job according to the current v2 rules. The delivery rotation scheduler maintains its TLS set. The renewal of the Create scope certificates remains an operator’s procedure. If the first launch is interrupted after task preparation, `attempt.json` helps to verify the marker and external resolution before deciding on further action.

<a id="переход-действующего-create-на-v2"></a>

### Transition of existing Create to v2

The team uses the current OperationStore, policy head, Dispatch Authority and kind. It adds a separate PostgreSQL anchor with its PGDATA, CA, LOGIN and internal network. The previous Create and Deployment are saved. For the new job, the same namespace highlights the individual lane and exact goal of `test-ns/test-app-anchor`. The former mutator is recalled in Kubernetes, and the original mark of its log is stored in the stopped scope anchor.

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-anchor-local.py \
  --kubectl "$APRIME_KUBECTL" --anchor-subnet 172.30.239.0/24 \
  --output tmp/dispatch-anchor-rollout
~~~

The Proxy v2 receives a separate read-only mount `/anchor` in the [Compose](dispatch-anchor-compose.yaml) add-on. After positive Create and repeat check, `dispatch-local.py run` selects the fixed profile of v2. The `dispatch-local.py verify` also cross-checks an independent anchor. The `verify --legacy` flag reads the original Create and former Deployment.

The transition saves `anchor-transition.json` in the operator's directory. After the start of the launch, with an unknown result, it is the WorkID, SQL Use and Kubernetes audit that are first checked. This journal excludes the automatic launch of another work in an uncertain state.

[Journal protection profile](../../sql/dispatchanchor/README.en.md) · [Deployment and restoration of Dispatch Authority](../../sql/dispatchfence/README.en.md)

<a id="переход-действующего-create-на-v3"></a>

### Transition of existing Create to v3

The operator registers the actual incarnation of the former anchor in a separate PostgreSQL Continuity Register. The registry uses its own PGDATA, CA, scoped mTLS LOGIN, and an internal Docker network without a published port. Proxy only connects its LOGIN files via read-only mount `/continuity` from [Compose profile](dispatch-continuity-compose.yaml).

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-continuity-local.py \
  --kubectl "$APRIME_KUBECTL" --continuity-subnet 172.30.243.0/24 \
  --output tmp/dispatch-continuity-rollout
~~~

The command holds the shipment lock and saves `tmp/dispatch-work/continuity-transition.json`. It applies anchor migrations and Dispatch Authority, checks revocation of old SQL calls, and stops the scope of the former Create. For v3, the individual lane and exact purpose of `test-ns/test-app-continuity` are highlighted. The previous Deployment s are still in use. The current Kubernetes mutator and audit are reused without restarting the kind. The new signed release goes through Authorizer, Intake and Guard.

After HTTP 201, registry reconciliation, audit and independent Observe and re-launch failure, the team anchors `operator-v3.json`. From now on, `dispatch-local.py run` and `verify` use v3. During the transition period, the staff `run` refuses. If the response to the shipment is not confirmed, the operator checks the saved `AttemptedWork`, SQL Use and audit before proceeding. `verify --anchor-v2` reads the former anchored Create and its stopped scope, `verify --legacy` reads the original entry. Both checks use live Deployment and stored log facts.

[Restoration of anchor and confirmation of continuity](../../sql/dispatchcontinuity/README.en.md)

<a id="восстановление-рабочего-реестра-v3"></a>

### Restoration of the v3 working register

When transferring the registry to the new PostgreSQL, the separate PGDATA and scoped TLS clients are fixed in the v3 carrier record. The previous container is guarded until confirmed. Logical copy saves the previous identity record and refuses to Create until confirmed by external receipt. The operator mark `continuity-recovery-pending.json` closes the regular launch for the time of the incomplete transition.

Once confirmed, `verify` associates historical Create with its original unmodified files and separately validates the valid registry confirmation and current scoped LOGIN. The following tasks are assigned to the current TLS route from `operator-v3.json`.

[Backup and confirmation procedure](../../sql/dispatchcontinuity/README.en.md#бэкап-и-восстановление-самого-реестра)

<a id="плановый-бэкап-рабочего-реестра"></a>

### Planned backup of the working register

After installing backup migrations, run a separate operator container. It executes the current slot at start and the next slot every day in 03:00 Moscow. After an error, the attempt is repeated in 15 minutes or in the nearest new slot.

~~~sh
python3 -I -B scripts/docker-delivery/start-dispatch-continuity-backup-docker.py
docker logs --tail 10 aprime-delivery-work-dispatch-continuity-backup
~~~

The archives are stored in `tmp/dispatch-continuity-backups/scheduled/ГГГГ-ММ-ДД` private catalogues. The scheduled launch takes the same dispatch locks and TLS service locks. When the registry is restored or rotated, the check postpones the backup. Before recording a successful event, she re-reads receipt from Dispatch Authority and correlates SHA-256 with the published archive. When re-started in the same slot, receipt for a valid registry allows you to use an existing archive. Trying to archive without an independent receipt creates a new catalogue.

The service runs with the existing work loop image and Docker `unless-stopped` policy. It works without a network, with read-only rootfs and state mounts. Recording to the host is allowed in the archive directory and files of two common locks. The Docker Socket gives the service the authority of a trusted local operator. Calendar and TLS service have different containers.

Use `docker stop aprime-delivery-work-dispatch-continuity-backup` to stop the process. A re-calling of the launch command will check and resume this container.

<a id="проверка-доставки"></a>

## Delivery check

~~~sh
python3 -I -B scripts/docker-delivery/work-local.py verify
~~~

Verification creates two events for the fresh Witness local key, publishes them to a standard publisher and awaits confirmation from working relay and consumer. Between events, it restarts only three services of this circuit and checks the saved state of the floor. The report cites revisions, digest and the checkpoint sequence. Verification is performed on the explicit launch. The schedule only delivers the events already published.

<a id="ротация-tls-и-продление-witness"></a>

## TLS Rotation and Witness Extension

~~~sh
python3 -I -B scripts/docker-delivery/rotate-local-tls.py rotate --days 30
~~~

The team releases a new CA into Docker and keys for each of the three TLS borders. OperationStore has separate relay reader and publisher certificates, floor has separate enqueuer and consumer writer certificates, and feed has a separate reader certificate. Server SPKI and pin feed reader are updated with the corresponding certificates. The default term is 30 days, the argument specifies an integer number of days from 1 to 365.

Extend the registration period for the existing Witness root from publisher and consumer. The manual command requires that the new deadline be later than the current one. Publisher v2 applies a configured deadline when installing the next revision of the same stream. Repeating the same revision requires accurate previous bytes. Before switching, local checkpoint and independent floor are checked. After switching, the same bytes, root, delegation and OID roles are checked. When updating the existing circuit, you need to reassemble `tmp/delivery-work/bin/aprime-pod-trust-state-job` from current sources.

During the switch, planners and feed stop. PostgreSQL rereads TLS settings with the same PGDATA. Compose only relays and consumer to mount new configuration files. Success requires reading from both planners, new TLS connections of four SQL roles, and reading feed with the expected digest. Individual connections verify the failure for previous customer certificates.

Closed copies of TLS files and completed logs are stored in `tmp/delivery-work/tls-rotations`. Temporary CA keys are removed after release from an isolated directory. When a switching error occurs, the team tries to complete the recovery. If the process is interrupted and `tls-rotation-pending.json` remains, the recovery will trigger a routine check. It can also be manually run.

~~~sh
python3 -I -B scripts/docker-delivery/rotate-local-tls.py recover
~~~

Recovery returns the previous generation as long as its certificates and registration are valid. At the end of the term, it uses prepared generation. If it expires, the team releases a new chain for 30 days at manual start-up or scheduled check-up. The old plan is kept next to the new one. The result is recorded after the new mTLS connections and byte-byte reconciliation of floor with checkpoint. If the samples are rejected, the journal remains open. Rotation, Recovery and `work-local.py verify` use a single local service lock.

<a id="автоматическое-обслуживание-до-истечения-срока"></a>

## Automated service before expiry date

The operator of the local Docker-contour is available to check with an extension threshold. She reads the valid sheet certificates and CA of both databases from PGDATA, certificates and customer chains, TLS feed and Witness registration deadline. The decision is made at the earliest possible date.

~~~sh
python3 -I -B scripts/docker-delivery/rotate-local-tls.py check --days 30 --renew-before-days 7
~~~

As a result of the `current` configuration, the containers and the floor state remain the same. In the last seven days, the inspection causes a regular rotation of 30 days. The later date of the registration is still valid. If the current event still has a window open and no confirmed delivery is available, `deferred-live-delivery` will be verified. The next launch repeats the test. The incomplete switch is first restored by log.

The schedule is executed in a separate container `aprime-delivery-work-maintenance`. It checks the timing at launch and in 00:00, 06:00, 12:00 and 18:00 Moscow time. Docker launches the container along with the demon on `unless-stopped` policy. Each check is limited to four minutes, and if it fails, the following calendar launches are saved. The usual stop allows the already started check to be completed.

~~~sh
python3 -I -B scripts/docker-delivery/renewal-cron.py remove
python3 -I -B scripts/docker-delivery/start-renewal-docker.py
docker logs --tail 10 aprime-delivery-work-maintenance
~~~

The local Docker socket is available to the service container as an operator’s authority. It allows you to rotate and restart services. The container works without a network, with read-only rootfs and checkpoint write-proof. PGDATA and the Witness private signature key are closed with empty mounts. Relay and consumer continue to use their own limited powers.

To suspend checks, use `docker stop aprime-delivery-work-maintenance`. Re-start `start-renewal-docker.py` to resume. Docker keeps a size-limited check log.
