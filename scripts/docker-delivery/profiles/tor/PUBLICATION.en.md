# General directory publisher and Tor feed

<details>
<summary>In other languages</summary>

[Русский](PUBLICATION.md) · **English** · [简体中文](PUBLICATION.zh-CN.md)

</details>

<a id="общий-каталог-publisher-и-tor-feed"></a>

Place the publisher and feed on the HTTPS-controlled Tor-test environment node. Publisher uses a separate mTLS LOGIN to the same OperationStore from which relay reads confirmed publications. Select a private route to the DB before launch. Feed serves one public HTTPS origin specified in `Fetch.Feed.Tor.Endpoint` from `run-next`.

[Compose](publication-compose.yaml) · [Env](publication.env.example) · [Publisher](publish-until.json.example) · [Feed](feed.json.example) · [Delivery from Tor Lab](follow.json.example)

| Role | Mounting | Access. |
| --- | --- | --- |
| Publisher | `/state` | General public catalogue, RW |
| Feed | `/state` | Same catalogue, RO |
| Publisher | `/publisher` | Configuration, root, baseline, delegation and mTLS to database, RO |
| Feed | `/feed` | Configuration, mTLS server and CA reader, RO |

Both processes are operated by the unprivileged UID/GID directory owner. The file adapter requires `0700` to the directory and `0600` to `lock` and `head.json`. In env, specify three separate absolute directories with no nesting and no shared links. In `/state`, place only the public bundle and lock. Feed has one RO bind for the entire catalog. It opens `head.json` for every read and sees a new inode after installing the publisher.

<a id="подготовка-каталога"></a>

## Catalogue preparation

For the new thread, take precise bytes of the original recorded head `outcome_attestation` containing `State`, `Anchor` and Base64 `Envelope`. Check the signed baseline, SnapshotID, scope, root and source floor/checkpoint. An example of the structure of the initial bundle is found in [fixture publication](../../../../conformance/podtruststate/check.py). When transferring an existing flow, use the saved head and [reinstatement](../../../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.en.md).

Run from the owner’s UID for a new directory. `PUBLICATION_DIR` and `ENROLLED_HEAD` are absolute paths. The parent catalogue already exists. With an existing directory, `mkdir` will complete the preparation with an error.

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

In the completed `publication.env`, specify the `APRIME_TOR_PUBLICATION` equal to this directory. From JSON templates, prepare `publish-until.json` and `feed.json`. Replace synthetic registrations and pins with real ones. `StreamID`, publisher anchor, relay, and consumer use one SnapshotID. Feed listens to `127.0.0.1:8444` on the target host. `AuthorityPort=443` and `ServerName` define the public HTTPS authority. Secure the SPKI separate reader leaf in `TLS.ClientSPKIDigest` and fill out [pins Tor feed](../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.en.md#доставка-снимка-доверия-v2-через-tor) in `follow.json`.

<a id="tcp-проброс-и-сверка-пинов"></a>

## TCP - Pins rolling and matching

[Socket](aprime-tor-feed.socket) receives TCP on dedicated IPv4 and port 443. [Service](aprime-tor-feed.service) transmits bytes to `127.0.0.1:8444`. TLS 1.3 and customer certificate verification take place in feed. The proxy receives a socket and loopback address, works with dynamic UID and does not receive TLS keys. Feed sees a loopback proxy address. The Tor exit address is fixed at the 443 border.

Use a separate DNS feed name and dedicated IPv4 listener on 443. Leave only this input to feed available. If the external IPv4 is behind NAT, link the socket to the corresponding address of the target host. Substitute the actual address in a copy of the socket instead of `192.0.2.44`. Check no conflict with Kubernetes origin, valid IPv6 publications for feed and external access to 8444.

Check public TLS files prior to launch. `FEED_PUBLIC_TLS` contains the reader's server certificate and CA. `READER_PUBLIC_TLS` contains reader certificate and CA servers. File names are taken from the corresponding JSON. `WORKLOAD_ORIGIN` is defined by the independently retained Kubernetes qualification. Verification opens only public files and uses feed/run-next. standard downloaders.

~~~sh
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go run -mod=readonly -buildvcs=false ./conformance/toracceptance \
  --feed "$FEED_CONFIG" --follow "$FOLLOW_CONFIG" \
  --workload-origin "$WORKLOAD_ORIGIN" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS"
~~~

Verification checks individual name, port 443, loopback backend and SnapshotID. It checks the chain with explicit CA, timing, EKU, exact DNS SAN, two SPKI-pin, digest DER reader, bytes CA and RouteDigest. Key pairs are checked by bootloaders at launch. Actual DNS and external availability are checked on the new test environment.

<a id="запуск-после-переустановки"></a>

## Launch after reinstallation

Gather local `publisher` and `feed` images from the same revision in advance. `IMAGE_TAG` is the same as `APRIME_TOR_PUBLICATION_TAG`. `PUBLICATION_ENV` indicates a filled env. Raise only the feed to the revocation test and check the exact published head through the planned mTLS route.

~~~sh
scripts/docker-delivery/build-images.sh "$CACHED_GO_IMAGE" "$GO_MODULE_CACHE" "$IMAGE_TAG" publication
profile=scripts/docker-delivery/profiles/tor/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" config
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" up -d --no-build --pull never feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" logs --no-color feed
~~~

On the target Debian, after checking the address, prepare both unit files in `UNIT_DIR` with the original names. Check and connect the socket after feed is ready. Stopping is done through `systemctl disable --now aprime-tor-feed.socket` and `systemctl stop aprime-tor-feed.service`.

~~~sh
systemd-analyze --recursive-errors=no verify \
  "$UNIT_DIR/aprime-tor-feed.socket" "$UNIT_DIR/aprime-tor-feed.service"
sudo install -m 0644 -- "$UNIT_DIR/aprime-tor-feed.socket" "$UNIT_DIR/aprime-tor-feed.service" /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now aprime-tor-feed.socket
~~~

After the revocation test, use the original `Event.Revision` as `EVENT_REVISION`. The launch of the publisher on this revision must have time to the original window. Detailed order is in [scenarios Tor](../../../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.en.md#4-отзыв-подтверждённая-публикация-и-доставка).

~~~sh
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

Publisher writes a temporary file in the same directory, synchronizes it, renames it, and syncs the directory. The descriptor already open retains an entire old head. The new discovery sees a whole new one. The window is tied to the `IssuedAt` of the original event, and `NotAfter = IssuedAt + 30s` is excluded. The exact repeat at the file level saves bytes, inode and original times. Relay transfers pin of a confirmed report. Feed can give historical bytes after the window expires. `run-next` and adoption verify the original pin, including the time before writing floor/checkpoint.

<a id="офлайн-проверка"></a>

## Offline checkup

Run from the root with installed Go, Python, Compose and systemd on Debian and with a ready cache of modules. Compose checks mounting without Engine socket. The test transmits a temporary loopback socket to an existing `systemd-socket-proxyd` through the socket activation mechanism.

~~~sh
python3 -I -B conformance/deliveryschedule/check-config.py &&
systemd-analyze --recursive-errors=no verify \
  scripts/docker-delivery/profiles/tor/aprime-tor-feed.socket \
  scripts/docker-delivery/profiles/tor/aprime-tor-feed.service &&
APRIME_TOR_TEST_SOCKET_PROXY=/usr/lib/systemd/systemd-socket-proxyd \
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go test -mod=readonly -buildvcs=false -race -count=1 \
  -run '^(TestTorFeedPublicPins|TestTorPublicationProfile|TestPodPublicationSharedHeadAndWindow|TestTorOutcomePublicationRelayAndRunNext)$' \
  ./internal/aprime/bootstrap/deliverydispatch ./conformance/truststatepublish \
  ./conformance/toracceptance ./conformance/podobservation
~~~

Checks use regular Go downloaders, a real signature and a file adapter. The reading test keeps the descriptor open through the rename, checks for exact repetition and failure at the deadline boundary. The Tor test publishes the model clock in 29 second, reads through local SOCKS/mTLS and brings the time to `NotAfter` before adoption. The correct mTLS pair and failures with other SPKI servers and readers are checked. Expected delivery failure, one completed GET and the unchanged floor/checkpoint. Public listener 443, launch Docker and live Tor have `NOT RUN` status.
