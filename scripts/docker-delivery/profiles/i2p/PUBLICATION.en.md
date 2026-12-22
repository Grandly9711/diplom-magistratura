# General directory publisher and I2P feed

<details>
<summary>In other languages</summary>

[Русский](PUBLICATION.md) · **English** · [简体中文](PUBLICATION.zh-CN.md)

</details>

<a id="общий-каталог-publisher-и-i2p-feed"></a>

On the controlled host of the target I2P router, place a one-time publisher and HTTPS-feed. Publisher uses scoped mTLS to access the same OperationStore from which relay reads completed jobs. The profile is designed for an existing private route to this database. Fill in the numerical endpoints available to each process and verify the identity of OperationStore and SnapshotID. Feed listening to `127.0.0.1:8444`. [The i2pd server tunnel](../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-feed-tunnel.conf) on the same host leads to feed. Kubernetes API maintains its tunnel on `127.0.0.1:8443`.

[Compose profile](publication-compose.yaml) · [Env template](publication.env.example) · [Publisher](publish-until.json.example) · [Feed](feed.json.example)

| Role | Mounting point | Access. |
| --- | --- | --- |
| Publisher | `/state` | General publication catalogue, RW |
| Feed | `/state` | Same publication catalogue, RO |
| Publisher | `/publisher` | Own configuration, root, baseline/delegation, mTLS to database, RO |
| Feed | `/feed` | Own configuration and TLS server, RO |

Both processes work with one unprivileged UID/GID directory owner. The file adapter verifies the owner and rights of `0700` to the directory and `0600` to `lock` and `head.json`. Compose mounts the entire catalog. Associating a single `head.json` file would keep the old inode after being replaced. Feed rights are limited to read-only bind. Private catalogs are mounted only to the relevant process.

<a id="подготовка-каталога"></a>

## Catalogue preparation

For the new stream, use the exact bytes of public `head.json` prepared by the operator from the verified original `outcome_attestation` registration. It is a full public bundle containing `State`, `Anchor` and Base64 `Envelope` with the original signed state. An example of an initial bundle assembly is found in [fixture publication](../../../../conformance/podtruststate/check.py). SnapshotID is checked against both configurations and the original floor. When restoring, check the already saved head and initial registration before opening delivery.

Complete the absolute paths `PUBLICATION_DIR` and `ENROLLED_HEAD`. The next block is executed from the owner's UID to the **new** directory before the processes start. The parent catalogue should already exist. If the directory is already prepared, check and save its contents.

~~~sh
(
  set -eu
  umask 077
  test -s "$ENROLLED_HEAD"
  mkdir -m 0700 -- "$PUBLICATION_DIR"
  install -m 0600 -- /dev/null "$PUBLICATION_DIR/lock"
  install -m 0600 -- "$ENROLLED_HEAD" "$PUBLICATION_DIR/.head-seed"
  mv -T -- "$PUBLICATION_DIR/.head-seed" "$PUBLICATION_DIR/head.json"
  cmp -- "$ENROLLED_HEAD" "$PUBLICATION_DIR/head.json"
  sync -f "$PUBLICATION_DIR"
)
~~~

In `publication.env`, specify `APRIME_I2P_PUBLICATION` equal to this directory and set real private paths, UID/GID and image tag. Prepare `publish-until.json` in the publisher directory with OperationStore registration and access certificates. For `feed.json` and `follow.json`, use the fill-in below. For a working run, publisher, feed, relay and run-next use one real SnapshotID.

<a id="сверка-туннеля-и-tls-пинов"></a>

## Tunnel and TLS-pin reconciliation

On the target router, connect the `aprime-i2p-outcome-feed` section as a separate server tunnel. Make sure you have your own `aprime-i2p-feed-destination.dat`. Kubernetes API uses `aprime-lab-destination.dat`. i2pd transmits the TCP stream to `127.0.0.1:8444`, and mTLS ends in `aprime-trust-state-serve`. Logical port HTTPS - authority in the feed configuration - `443`.

From each actual i2pd identity, export the public Destination to a single line file with the complete canonical I2P Base64. Check the connection of exports with the keys of tunnel sections at the router operator. The `.dat` and TLS private key files are stored separately from these export and verification materials. From Destination feed comes its name `.b32.i2p`, which must be the exact DNS SAN server certificate, `ServerName` in `feed.json` and `Fetch.Feed.I2P.TLS.ServerName` in `follow.json`.

The installed Python and OpenSSL 3 are used for generation and reconciliation. `FEED_DESTINATION` and `WORKLOAD_DESTINATION` point to public exports of feed and Kubernetes. In `FEED_PUBLIC_TLS` and `READER_PUBLIC_TLS`, place the public certificates and CA under the names of the relevant files from `/feed`. By default, this is `server.pem` with a CA reader on the feed side and `reader.pem` with a CA server on the run-next side. Pass the actual i2pd configurations through `--tunnel` and `--workload-tunnel` if they differ from the templates.

<a id="заполнение-feedjson-и-followjson"></a>

### Filling in feed.json and follow.json

`FEED_BASE` indicates a `feed.json.example` or prepared feed pattern. In `FOLLOW_BASE`, pre-set the independent configuration of `Fetch.Consumer` from `outcome_attestation` registration, numerical `Fetch.Feed.I2P.SAMAddress`, and TLS path. `OUTPUT_DIR` is a new subdirectory of the existing training catalogue.

~~~sh
python3 -I -B conformance/i2pacceptance/check-feed-tunnel.py \
  --feed "$FEED_BASE" --follow "$FOLLOW_BASE" \
  --feed-destination "$FEED_DESTINATION" --workload-destination "$WORKLOAD_DESTINATION" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS" \
  --output-dir "$OUTPUT_DIR"
~~~

The team writes to the new catalogue `feed.json` and `follow.json`. It fills Destination, TLS-name, both SPKI-pin, DER-reader's digest, digest file CA and digest route SAM. `StreamID` in feed is taken from `Fetch.Consumer.Verification.Trust.Outcome.State.SnapshotID` to `FOLLOW_BASE`. Floor, checkpoint and Trust Root settings are saved from the same registration. Both mTLS chains and the exact SAN server are checked. The team reads public files and saves the paths to private keys set in the templates.

Use files from the Preparation Directory after the 0 Return Code. The command protects the source files and the existing directory from overwriting. To prepare a new pair, specify the new `OUTPUT_DIR`.

<a id="проверка-перед-запуском"></a>

### Pre-launch checks

`FEED_CONFIG` and `FOLLOW_CONFIG` indicate a generated pair or manually prepared configuration. Offline reconciliation can be performed again before transferring to the target router and to the Lab. On the target host, place `feed.json` in the `APRIME_I2P_FEED` directory next to the server TLS files. In the Lab, point the way to `follow.json` в `APRIME_CONSUMER_CONFIG` and check the reading rights for UID every role.

~~~sh
python3 -I -B conformance/i2pacceptance/check-feed-tunnel.py \
  --feed "$FEED_CONFIG" --follow "$FOLLOW_CONFIG" \
  --feed-destination "$FEED_DESTINATION" --workload-destination "$WORKLOAD_DESTINATION" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS"
~~~

Verification checks different Destination, both TLS chains, pin server SPKI in `run-next` and pin reader SPKI in feed. It also compares DER to digest reader certificate, digest bytes of CA to `run-next`, digest of the SAM route and SnapshotID. If there is no match, the return code is non-zero. The connection of exports to the private `.dat` is confirmed by the operator. Downloading a tunnel to i2pd and requesting through a live network have the status of `NOT RUN`.

<a id="будущий-запуск"></a>

## Future launch

Use two local images from the same revision. The optional `publication` group in the existing build selects only these images.

~~~sh
scripts/docker-delivery/build-images.sh "$CACHED_GO_IMAGE" "$GO_MODULE_CACHE" "$IMAGE_TAG" publication
~~~

On the target host, `PUBLICATION_ENV` indicates a filled env. The usual `up` only raises feed. Publisher is included in the `publish` profile and is called explicitly for a confirmed outbox revision. Check your readiness feed before revocation releases.

~~~sh
profile=scripts/docker-delivery/profiles/i2p/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" up -d --no-build --pull never feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" logs --no-color feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

Publisher installs `head.json` via a temporary file on the same file system, fsync, rename and fsync directory. Already open reading receives the old whole bytes, a new discovery gets a whole new version. When the same event is repeated, the exact bytes are compared and the original times are saved. Relay only allows the completed report of the publisher. The window is counted from `IssuedAt` of the original event to an exceptional `NotAfter = IssuedAt + 30s`. Feed can read the historical file after the deadline. `run-next` and adoption reject expired pin before writing floor/checkpoint.

Offline tested model Compose without Engine, replacement under open reader, signing at the end of the window, exact repetition and failure at the expiration boundary. The generated pair is verified by the standard Go code through local SAM and mTLS prior to confirmed delivery of `run-next` to [offline](../../../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.en.md#офлайн-проверка-перед-запуском). The Docker image assembly and the live I2P run have the status of `NOT RUN`.
