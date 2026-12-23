#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
./anchor.py start >/dev/null
test -s private/operators.sqlite3 && test -s private/probe.token || {
  echo 'Отсутствует реестр доступа или ключ службы. Проверьте резервную копию.' >&2
  exit 1
}
openssl x509 -in private/panel.crt -checkend 0 -noout >/dev/null
test -s private/panel.key
if ! systemctl --user is-active --quiet shue-live-anchor.service; then
  systemd-run --user --quiet --collect --unit=shue-live-anchor --working-directory="$PWD" \
    --property=UMask=0077 --property=Restart=on-failure /usr/bin/python3 -I -B -u "$PWD/anchor.py" watch
fi
