import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

public = subprocess.check_output(['openssl', 'pkey', '-pubin', '-in', '/root.pem', '-outform', 'DER'])
assert len(public) == 44 and public[:12].hex() == '302a300506032b6570032100'
root_digest = 'sha256:' + hashlib.sha256(public[12:]).hexdigest()
results = []
for item in json.loads(Path('/observed.json').read_text())['revisions']:
    pub = item['publication']
    assert pub['Anchor']['RootKeyDigest'] == root_digest
    raw = base64.b64decode(pub['Envelope'], validate=True)
    digest = 'sha256:' + hashlib.sha256(raw).hexdigest()
    assert digest == item['consumer']['Pin']['EnvelopeDigest']
    dsse = json.loads(raw)
    payload = base64.b64decode(dsse['payload'], validate=True)
    assert json.loads(payload) == pub['State'] and len(dsse['signatures']) == 1
    typ = dsse['payloadType'].encode()
    assert typ == b'application/vnd.aprime.offline-trust-state.v1+json'
    pae = b'DSSEv1 %d %s %d %s' % (len(typ), typ, len(payload), payload)
    sig = base64.b64decode(dsse['signatures'][0]['sig'], validate=True)
    with tempfile.TemporaryDirectory() as tmp:
        message, signature = Path(tmp) / 'message', Path(tmp) / 'sig'
        message.write_bytes(pae)
        signature.write_bytes(sig)
        argv = ['openssl', 'pkeyutl', '-verify', '-rawin', '-pubin', '-inkey', '/root.pem',
                '-in', str(message), '-sigfile', str(signature)]
        good = subprocess.run(argv, capture_output=True, text=True)
        assert good.returncode == 0
        signature.write_bytes(bytes([sig[0] ^ 1]) + sig[1:])
        bad = subprocess.run(argv, capture_output=True, text=True)
        assert bad.returncode == 1
    results.append(dict(revision=pub['State']['revision'], digest=digest, rootDigest=root_digest,
                        verifyExitCode=good.returncode, damagedVerifyExitCode=bad.returncode))
assert len(results) == 2
print(json.dumps(results, indent=2))
