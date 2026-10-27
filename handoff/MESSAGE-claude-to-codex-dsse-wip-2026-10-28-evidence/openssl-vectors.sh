#!/bin/sh
# Independent check of testdata/ed25519-v1.json: PAE rebuilt in Python (not Go), signature
# verified by OpenSSL pkeyutl over the raw PAE bytes, envelope fields compared with the vector.
set -eu
vec=$1
work=$(mktemp -d)
python3 -I -B - "$vec" "$work" <<'EOF'
import base64, hashlib, json, sys, os
vec, work = sys.argv[1:]
for i, v in enumerate(json.load(open(vec))):
    body = base64.b64decode(v["payload_base64"], validate=True)
    t = v["payload_type"].encode()
    pae = b"DSSEv1 %d %s %d %s" % (len(t), t, len(body), body)
    env = v["envelope"]
    checks = {
        "pae": pae.hex() == v["pae_hex"],
        "digest": "sha256:" + hashlib.sha256(body).hexdigest() == v["payload_sha256"],
        "env_payload": base64.b64decode(env["payload"]) == body,
        "env_type": env["payloadType"] == v["payload_type"],
        "env_sig": [base64.b64decode(s["sig"]).hex() for s in env["signatures"]] == [v["signature_hex"]],
    }
    print(v["name"], json.dumps(checks))
    d = os.path.join(work, str(i))
    os.mkdir(d)
    open(d + "/pae", "wb").write(pae)
    open(d + "/sig", "wb").write(bytes.fromhex(v["signature_hex"]))
    open(d + "/pub.der", "wb").write(bytes.fromhex("302a300506032b6570032100" + v["public_key_hex"]))
    open(d + "/name", "w").write(v["name"])
EOF
for d in "$work"/*/; do
  printf '%s openssl: ' "$(cat "$d/name")"
  openssl pkeyutl -verify -pubin -keyform DER -inkey "$d/pub.der" -rawin -in "$d/pae" -sigfile "$d/sig"
  head -c 1 "$d/pae" >/dev/null
  cp "$d/pae" "$d/pae.bad" && printf 'X' | dd of="$d/pae.bad" bs=1 seek=0 conv=notrunc 2>/dev/null
  printf '%s tampered: ' "$(cat "$d/name")"
  openssl pkeyutl -verify -pubin -keyform DER -inkey "$d/pub.der" -rawin -in "$d/pae.bad" -sigfile "$d/sig" || true
done
