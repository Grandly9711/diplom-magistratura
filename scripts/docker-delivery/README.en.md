# Local scheduler and reader containers

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

Scheduler and worker receive separate profiles and explicit endpoints. One schedules delivery and the other processes the enrolled stream and recipient.

Provision the source and recipient checkpoint independently. The scheduler reads a specific publication stream and the worker uses recipient purpose and credentials. During recovery inspect the incarnation, source revision and committed receipt. A built image or Docker network alone cannot establish receipt of a revocation.

**How to interpret the result**

This Linux Compose profile uses host networking. Check endpoints, separate roles and certificate scopes before starting it.

**Objects and fields**

| Element | How to read it |
|---|---|
| Stream and recipient | Purpose and stream ID identify the expected publication. The reader profile determines its permitted route and credentials independently. |
| Observation point | A connection is observed by the client or proxy, an HTTP request by the server handler, and adoption by the consumer. Record observer and time for each measurement. |

Implementation · [compose.yaml](compose.yaml)

Check or fixture · [build-images.sh](build-images.sh)

[Definitions](../../docs/wiki/entities.en.md#feed) · [Algorithm](../../docs/wiki/workflows.en.md#delivery) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

The tests load the shipped Tor and I2P configurations through the scheduler code. They verify route configuration. Delivery over a live network requires separate observations.

```sh
go test -count=1 -v -run '^Test(I2P|Tor)ScheduleProfile$' ./internal/aprime/bootstrap/deliverydispatch
```

<a id="record"></a>

<a id="расписание-доставки-v2-в-docker-compose"></a>

## Delivery schedule v2 to Docker Compose

Apply migrations and register one stream and receiver via [delivery instructions v2](../../handoff/APRIME-V2-DELIVERY-DISPATCH.en.md). The profile is designed for Linux Docker with Compose. Both containers use host networking to connect to explicitly specified addresses. Connections to OperationStore, floor and feed use existing mTLS settings.

[Local working circuit](WORK-LOCAL.en.md) contains a ready-made order of registration, launch and verification.

<a id="сборка"></a>

### Assembly

Transmit the local Go-image, prepared cache catalog of Go-modules and tag. Assembling commands goes to Docker with the network disabled. The final images contain a scheduler and one corresponding worker.

~~~sh
scripts/docker-delivery/build-images.sh \
  sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c \
  "$PWD/tmp/security-tools/modcache" local
~~~

If necessary, set `APRIME_GO_CACHE` with a path to the existing build cache. The script creates `aprime-v2-delivery-relay:<tag>` and `aprime-v2-delivery-consumer:<tag>`.

<a id="конфигурация-пары"></a>

### Couple configuration

Create a separate env file for each destination and recipient. Below are fields and an example of absolute paths on the Docker host.

~~~dotenv
APRIME_DELIVERY_TAG=local
APRIME_DELIVERY_PURPOSE=outcome_attestation
APRIME_DELIVERY_UID=1000
APRIME_DELIVERY_GID=1000
APRIME_RELAY_INTERVAL=2s
APRIME_RUN_NEXT_INTERVAL=2s
APRIME_RELAY_CONFIG=/srv/aprime/outcome/relay.json
APRIME_RELAY_SOURCE_TLS=/srv/aprime/outcome/relay-source-tls
APRIME_RELAY_FLOOR_TLS=/srv/aprime/outcome/relay-queue-tls
APRIME_CONSUMER_CONFIG=/srv/aprime/outcome/follow.json
APRIME_CONSUMER_FLOOR_TLS=/srv/aprime/outcome/consumer-floor-tls
APRIME_CONSUMER_FEED_TLS=/srv/aprime/outcome/consumer-feed-tls
APRIME_CONSUMER_PUBLIC=/srv/aprime/outcome/public
APRIME_CONSUMER_CHECKPOINT=/srv/aprime/outcome/checkpoint
~~~

Specify UID/GID to the unprivileged user who has access to its configurations and keys. Consumers must own their checkpoint directory and have the right to write to it. The TLS directories contain the certificate, the client key and the CA of the corresponding connection. In JSON configurations, use paths inside containers.

| container | Ways. |
|---|---|
| Relay | `/config.json`, `/source` for OperationStore reader, `/queue` for floor enqueuer |
| Consumer | `/config.json`, `/floor-client` for floor worker, `/feed` for mTLS feed, `/public` for public roots and trusted inputs, `/checkpoint` for local checkpoint |

Compose requires existing files and directories. Of all the installations, only the consumer has the right to record on `/checkpoint`. For Witness, use `APRIME_DELIVERY_PURPOSE=observation_witness` and its own configurations.

<a id="пара-для-i2p-lab"></a>

### Couple for I2P Lab

Prepare [General publication catalogue and read-only feed](profiles/i2p/PUBLICATION.en.md) on the target host.

The templates for `outcome_attestation` flow lie in [profiles/i2p](profiles/i2p). They contain synthetic registrations and pins. For a future run on the Docker host inside the I2P Lab, copy `delivery.env.example`, `relay.json.example` and `follow.json.example` to your own directory, such as `/srv/aprime/i2p-outcome`, removing the `.example` suffix.

1. In `relay.json`, set the real `Scope`, `Source` and `Floor` for the recorded stream. In `follow.json`, replace the entire `Fetch.Consumer` with a complete independent `aprime-pod-outcome-current/v2` configuration of this registration. Compare `ServiceID`, `IncarnationID`, `CheckpointID`, `EnrollmentID` and `SnapshotID` with relay. Use the operating floor and checkpoint. For PostgreSQL, specify the addresses available from the Docker host Lab. Relay reads OperationStore and puts the task on the floor as separate LOGIN. Consumers use their LOGIN on the floor.
2. Bring the paths in JSON to the mounting points above. In `Fetch.Feed.I2P`, specify SAM and the reader's paths mTLS. `Fetch.Feed.Profile` remains `i2p_destination_tls`. From the `follow.json` prepared, public Destination and TLS certificates [Create a pair of feed and run-next configurations](profiles/i2p/PUBLICATION.en.md#заполнение-feedjson-и-followjson). For DB and SAM, use I2P Lab network isolation.
3. In env, specify real paths, UID/GID and tag local images collected from the revision with I2P feed. The project name is `aprime-i2p-outcome-delivery`. Both services run immediately and then through `2s` after each command is released. The reading budget of `8s` in the example is limited to the original 30-second publication window.

Offline verification of examples from the root of the project is performed by installed Python, Go and Compose. Compose only builds a configuration model with the missing Docker Engine socket.

~~~sh
python3 -I -B conformance/deliveryschedule/check-config.py
go test -mod=readonly -buildvcs=false -run '^TestI2PScheduleProfile$' \
  ./internal/aprime/bootstrap/deliverydispatch
~~~

To check on cached modules, use `GOPROXY=off`, `GOSUMDB=off`, `GOTOOLCHAIN=local` and prepared `GOMODCACHE`. The live run of the schedule with I2P remains `NOT RUN`.

<a id="пара-для-tor-lab"></a>

### Couple for Tor Lab

At the target HTTPS node, prepare [General directory publisher and Tor feed](profiles/tor/PUBLICATION.en.md).

For `outcome_attestation` stream, use [Tor pattern](profiles/tor) with total `compose.yaml`. Copy `delivery.env.example`, `relay.json.example` and `follow.json.example` to the Docker host inside the Tor Lab, for example in `/srv/aprime/tor-outcome`, removing the `.example` suffix. The example uses synthetic pins and registrations, the project name `aprime-tor-outcome-delivery`, and the image tag `tor-lab`.

1. Fill in `relay.json` for the registered stream. In `follow.json`, replace all `Fetch.Consumer` with an independent consumer configuration. Compare `ServiceID`, `IncarnationID`, `CheckpointID`, `EnrollmentID` and `SnapshotID` with relay. Use the current floor and the corresponding checkpoint file. Specify three separate PostgreSQL LOGIN s to read a confirmed publication, set a task, and complete a task. Connections to the database go to explicitly specified addresses mTLS in a private Lab loop.
2. Leave `Fetch.Feed.Profile=tor_exit_tls` and fill out [pins Tor feed](../../handoff/APRIME-V2-DELIVERY-DISPATCH.en.md#доставка-снимка-доверия-v2-через-tor). In the template, `Tor.SOCKSAddress` indicates a dedicated Whonix-Gateway `10.152.152.10:9153` listener. For this adapter, the listener must accept SOCKS5 `NO AUTHENTICATION REQUIRED` and be available only from the Tor Lab. When you change your origin or SOCKS address, count `RouteDigest`. Place a separate reader ID in the catalog mounted in `/feed`. Relay does not receive this directory. Host networking uses the Tor Lab network isolation described in [test environment](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.en.md).
3. Set real paths, UID/GID and local image tags. Both services start immediately and launch the next call via `2s` after the previous one is released. The `8s` waiting budget in the example is limited to the 30 signed event window. For startup, log viewing and stop commands, use this env file and the project name from it.

Offline from the project root perform static rendering and JSON compatibility check with relay and `run-next` bootloaders.

~~~sh
python3 -I -B conformance/deliveryschedule/check-config.py
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go test -mod=readonly -buildvcs=false -run '^TestTorScheduleProfile$' \
  ./internal/aprime/bootstrap/deliverydispatch
~~~

Go requires a prepared `GOMODCACHE`. Live schedule running through Tor has the status of `NOT RUN`.

<a id="запуск-и-остановка"></a>

### Start and stop

From the root of the project, run both services with the unique Compose project name for this pair. Use the same env file to view logs and stop.

~~~sh
docker compose --env-file /srv/aprime/outcome/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-outcome-delivery \
  up -d --no-build --pull never
docker compose --env-file /srv/aprime/outcome/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-outcome-delivery logs --tail 100
docker compose --env-file /srv/aprime/outcome/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-outcome-delivery down
~~~

Each service starts immediately and counts its interval after worker is released. The intervals are given by durations from `1s`, by default `2s`. The launches within the same service are successive. The `Policy` field in the worker configuration still limits the wait, and the signed event window remains 30 seconds. When choosing the interval and budget, consider the time of this window.

In the journal `schedule-started` notes the launch, `schedule-exited` contains the output code worker. Empty queue, refusal or loss of response can give a non-zero code. The next call starts a new reading with existing claim and repeat rules. When Docker stops, the scheduler transmits TERM to the active worker and waits for it to come out. Docker applies `restart: unless-stopped` to the planner.
