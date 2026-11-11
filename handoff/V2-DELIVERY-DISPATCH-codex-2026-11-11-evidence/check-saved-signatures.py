import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

live = Path('/live')
results = []
for path in sorted((live / 'snapshots').glob('*.json')):
    group = path.stem.split('-')[0]
    assert group in ('outcome', 'witness')
    public = live / 'consumer' / (group + '-root.pem')
    record = json.loads(path.read_text())
    envelope = base64.b64decode(record['Envelope'], validate=True)
    digest = 'sha256:' + hashlib.sha256(envelope).hexdigest()
    assert digest == record['Anchor']['EnvelopeDigest']
    frame = json.loads(envelope)
    payload = base64.b64decode(frame['payload'], validate=True)
    assert json.loads(payload) == record['State'] and len(frame['signatures']) == 1
    assert frame['payloadType'] == 'application/vnd.aprime.offline-trust-state.v1+json'
    typ = frame['payloadType'].encode('ascii')
    pae = b'DSSEv1 %d %s %d %s' % (len(typ), typ, len(payload), payload)
    signature = base64.b64decode(frame['signatures'][0]['sig'], validate=True)
    with tempfile.TemporaryDirectory() as tmp:
        message, sigfile = Path(tmp) / 'payload.pae', Path(tmp) / 'signature'
        message.write_bytes(pae)
        sigfile.write_bytes(signature)
        argv = ['openssl', 'pkeyutl', '-verify', '-rawin', '-pubin', '-inkey', str(public),
                '-in', str(message), '-sigfile', str(sigfile)]
        good = subprocess.run(argv, text=True, capture_output=True, timeout=10)
        assert good.returncode == 0, good
        sigfile.write_bytes(bytes([signature[0] ^ 1]) + signature[1:])
        bad = subprocess.run(argv, text=True, capture_output=True, timeout=10)
        assert bad.returncode == 1, bad
        results.append(dict(snapshot=path.name, envelopeDigest=digest, verifyExitCode=good.returncode,
                            damagedVerifyExitCode=bad.returncode))
assert len(results) == 3, results
print(json.dumps(results, indent=2))
