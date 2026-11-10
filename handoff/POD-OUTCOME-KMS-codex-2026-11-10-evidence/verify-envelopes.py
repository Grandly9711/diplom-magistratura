#!/usr/bin/env python3
"""Independently rebuild saved v2 outcome PAE and verify actual KMS signatures.

Saved lab bytes/public keys only; this checks mathematical signatures and exact
frozen byte pairs, not current policy, full offline v2 acceptance or provenance.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
HERE=Path(__file__).resolve().parent

def dec(value):return base64.b64decode(value.replace('\n',''),validate=True)
def digest(value):return 'sha256:'+hashlib.sha256(value).hexdigest()
def pae(typ,payload):
 typ=typ.encode();return b'DSSEv1 '+str(len(typ)).encode()+b' '+typ+b' '+str(len(payload)).encode()+b' '+payload

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();report=dict(passed=False,cleanup=False,envelopes=[],negativeEnvelopes=[])
 try:
  report['openssl']=subprocess.check_output(['openssl','version'],text=True).strip()
  with tempfile.TemporaryDirectory(prefix='pod-kms-public-crypto-') as tmp:
   folder=Path(tmp)
   for directory in ('live-03','live-04','live-06','live-07'):
    run=json.loads((HERE/directory/'report.json').read_text());public=HERE/directory/'public'
    for path in sorted(public.glob('envelope-*.json')):
     raw=path.read_bytes();frame=json.loads(raw);payload=dec(frame['payload']);assert frame['payloadType']=='application/vnd.in-toto+json' and len(frame['signatures'])==1
     statement=json.loads(payload);p=statement['predicate'];assert statement['predicateType']=='https://example.invalid/aprime/verified-outcome/present-pod/v2' and p['verdict']=='succeeded' and p['effectHistory']=='unknown' and p['ownership']=='unbound'
     spki=dec(''.join(line for line in (public/'kms-outcome.pem').read_text().splitlines() if not line.startswith('-----')))
     policy=p['outcomeAuthority']['Policy'];assert dec(policy['publicKeySPKI'])==spki and policy['publicKeyDigest']==digest(spki)
     matches=[r['stored'] for r in run['frozen'] if r['stored']['AttemptID']==p['identity']['attemptID']];assert matches and all(dec(r['Payload'])==payload and r['PayloadDigest']==digest(payload) for r in matches)
     signing=pae(frame['payloadType'],payload);assert all(r['SigningInputDigest']==digest(signing) for r in matches)
     (folder/'pae').write_bytes(signing);(folder/'signature').write_bytes(dec(frame['signatures'][0]['sig']));command=['openssl','dgst','-sha256','-verify',str(public/'kms-outcome.pem'),'-signature',str(folder/'signature'),str(folder/'pae')]
     result=subprocess.run(command,capture_output=True,text=True,timeout=10);assert result.returncode==0,(result.stdout,result.stderr)
     report['envelopes'].append(dict(path=str(path.relative_to(HERE)),exit=0,envelopeDigest=digest(raw),payloadDigest=digest(payload),signingInputDigest=digest(signing)))
    path=public/'negative-DB-envelope.json'
    if path.exists():
     frame=json.loads(path.read_text());payload=dec(frame['payload']);(folder/'pae').write_bytes(pae(frame['payloadType'],payload));(folder/'signature').write_bytes(dec(frame['signatures'][0]['sig']))
     command=['openssl','dgst','-sha256','-verify',str(public/'kms-outcome.pem'),'-signature',str(folder/'signature'),str(folder/'pae')];result=subprocess.run(command,capture_output=True,text=True,timeout=10);assert result.returncode!=0
     report['negativeEnvelopes'].append(dict(path=str(path.relative_to(HERE)),exit=result.returncode,envelopeDigest=digest(path.read_bytes())))
  assert report['envelopes'] and len({r['path'].split('/')[0] for r in report['envelopes']})==4
  report.update(passed=True,cleanup=True)
 except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
 args.output.write_text(json.dumps(report,indent=2)+'\n');print('PASS: exact saved KMS v2 PAE/envelopes verified by OpenSSL' if report['passed'] else 'FAIL: recorded KMS envelope crypto');return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
