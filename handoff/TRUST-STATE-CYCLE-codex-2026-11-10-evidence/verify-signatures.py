#!/usr/bin/env python3
"""Bounded worker saved-byte PAE/OpenSSL math, separate from Go verifiers and acceptance claims.

Authenticates mathematical signatures only; no CI semantics, source event truth,
current freshness, production deployment or packet-provenance acceptance.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
HERE=Path(__file__).resolve().parent
def decoded(v):return base64.b64decode(v.replace('\n',''),validate=True)
def digest(v):return 'sha256:'+hashlib.sha256(v).hexdigest()
def pae(typ,payload):
 t=typ.encode();return b'DSSEv1 '+str(len(t)).encode()+b' '+t+b' '+str(len(payload)).encode()+b' '+payload

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();report=dict(passed=False,cleanup=False,checks=[])
 try:
  report['openssl']=subprocess.check_output(['openssl','version'],text=True).strip();public=HERE/'live-05/consumer'
  with tempfile.TemporaryDirectory(prefix='pod-state-public-signatures-')as tmp:
   folder=Path(tmp)
   def verify(label,blob,key,p256=False,valid=True):
    frame=json.loads(blob);payload=decoded(frame['payload']);assert len(frame['signatures'])==1;signature=decoded(frame['signatures'][0]['sig']);(folder/'pae').write_bytes(pae(frame['payloadType'],payload));(folder/'sig').write_bytes(signature)
    cmd=['openssl','dgst','-sha256','-verify',str(key),'-signature',str(folder/'sig'),str(folder/'pae')]if p256 else['openssl','pkeyutl','-verify','-rawin','-pubin','-inkey',str(key),'-in',str(folder/'pae'),'-sigfile',str(folder/'sig')]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=10);assert(p.returncode==0)is valid,(label,p.returncode,p.stdout,p.stderr);report['checks'].append(dict(label=label,envelopeDigest=digest(blob),payloadDigest=digest(payload),PAEDigest=digest(pae(frame['payloadType'],payload)),algorithm='P256'if p256 else'Ed25519',expectedValid=valid,exit=p.returncode));return json.loads(payload)
   outcome=public/'outcome-root.pem';witness=public/'witness-root.pem';platform=public/'platform-root.pem'
   verify('v2-original-authority',(public/'authority.json').read_bytes(),outcome)
   trust=verify('Witness-original-trust',(public/'witness-trust.json').read_bytes(),witness)
   (folder/'Witness.der').write_bytes(bytes.fromhex('302a300506032b6570032100')+decoded(trust['publicKey']));subprocess.run(['openssl','pkey','-pubin','-inform','DER','-in',str(folder/'Witness.der'),'-out',str(folder/'Witness.pem')],capture_output=True,check=True,timeout=10)
   doc=verify('actual-v2-KMS-outcome',(public/'valid-envelope.json').read_bytes(),HERE/'live-05/public/kms-outcome.pem',True)
   verify('actual-nested-Witness',decoded(doc['predicate']['witness']['envelope']),folder/'Witness.pem')
   verify('actual-platform-qualification',decoded(doc['predicate']['qualificationEnvelope']),platform)
   for group,key in [('outcome',outcome),('witness',witness)]:
    verify(group+'-initial-state',(public/(group+'-state.json')).read_bytes(),key)
    files=sorted((HERE/'live-05/snapshots').glob(group+'-*.json'));assert files
    for path in files:verify('published-'+path.name,decoded(json.loads(path.read_text())['Envelope']),key)
    original=json.loads(decoded(json.loads(files[0].read_text())['Envelope']));signature=bytearray(decoded(original['signatures'][0]['sig']));signature[0]^=1;original['signatures'][0]['sig']=base64.b64encode(signature).decode();verify('bad-signature-control-'+group,json.dumps(original).encode(),key,valid=False)
  report.update(passed=True,cleanup=True)
 except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
 args.output.write_text(json.dumps(report,indent=2)+'\n');print('PASS: saved v2 authority/outcome/Witness/qualification/state math'if report['passed']else'FAIL: saved-byte signature math');return 0 if report['passed']else 1
if __name__=='__main__':raise SystemExit(main())
