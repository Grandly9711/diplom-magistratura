#!/usr/bin/env python3
"""Manual saved-byte PAE/OpenSSL checks, independent of Go consumer code.

Checks mathematical signatures, not CI/policy/freshness or authenticated packet
provenance. Semantically malicious but truly signed fixtures must verify here.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
HERE=Path(__file__).resolve().parent

def dec(v):return base64.b64decode(v.replace('\n',''),validate=True)
def digest(v):return 'sha256:'+hashlib.sha256(v).hexdigest()
def pae(typ,payload):
 t=typ.encode();return b'DSSEv1 '+str(len(t)).encode()+b' '+t+b' '+str(len(payload)).encode()+b' '+payload

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();report=dict(passed=False,cleanup=False,outer=[],inner=[],roots=[])
 try:
  report['openssl']=subprocess.check_output(['openssl','version'],text=True).strip();lab=json.loads((HERE/'live-01/report.json').read_text());public=HERE/'live-01/consumer'
  with tempfile.TemporaryDirectory(prefix='pod-consumer-public-crypto-')as tmp:
   folder=Path(tmp)
   def verify(blob,key,algorithm,valid,category,label):
    frame=json.loads(blob);payload=dec(frame['payload']);assert len(frame['signatures'])==1;signature=dec(frame['signatures'][0]['sig']);(folder/'pae').write_bytes(pae(frame['payloadType'],payload));(folder/'signature').write_bytes(signature)
    cmd=['openssl','dgst','-sha256','-verify',str(key),'-signature',str(folder/'signature'),str(folder/'pae')]if algorithm=='P256'else['openssl','pkeyutl','-verify','-rawin','-pubin','-inkey',str(key),'-in',str(folder/'pae'),'-sigfile',str(folder/'signature')]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=10);assert (p.returncode==0)is valid,(label,p.returncode,p.stdout,p.stderr)
    category.append(dict(label=label,algorithm=algorithm,expectedValid=valid,exit=p.returncode,envelopeDigest=digest(blob),payloadDigest=digest(payload),PAEDigest=digest(pae(frame['payloadType'],payload))));return payload
   base=json.loads((public/'valid-config.json').read_text());outcome=public/'outcome-root.pem';wroot=public/'witness-root.pem';platform=public/'platform-root.pem';kms=HERE/'live-01/public/kms-outcome.pem'
   verify((public/'authority.json').read_bytes(),outcome,'Ed25519',True,report['roots'],'outcome-authority')
   trust=json.loads(verify((public/'witness-trust.json').read_bytes(),wroot,'Ed25519',True,report['roots'],'Witness-trust'))
   der=bytes.fromhex('302a300506032b6570032100')+dec(trust['publicKey']);(folder/'Witness.der').write_bytes(der);p=subprocess.run(['openssl','pkey','-pubin','-inform','DER','-in',str(folder/'Witness.der'),'-out',str(folder/'Witness.pem')],capture_output=True,text=True,timeout=10);assert p.returncode==0
   states={};inners={}
   for case in lab['cases']:
    name=case['name'];raw=(public/(name+'-envelope.json')).read_bytes();payload=verify(raw,kms,'P256',name!='false-DB-accepted-label',report['outer'],name)
    cfg=json.loads((public/(name+'-config.json')).read_text())
    for group,key in [('Outcome',outcome),('Witness',wroot)]:
     path=public/Path(cfg['Trust'][group]['StateFile']).name;states[(str(path),str(key))]=path.read_bytes()
    try:doc=json.loads(payload)
    except (ValueError,UnicodeError):continue
    if not isinstance(doc,dict)or'predicate'not in doc:continue
    pred=doc['predicate']
    witness=dec(pred['witness']['envelope']);qualification=dec(pred['qualificationEnvelope'])
    for kind,blob,key in [('Witness',witness,folder/'Witness.pem'),('qualification',qualification,platform)]:
     identity=(kind,digest(blob));valid=not((kind=='Witness'and name=='signed-nested-signature')or(kind=='qualification'and name=='signed-qualification-signature'))
     if identity in inners:assert inners[identity][2]is valid
     inners[identity]=(blob,key,valid)
   states[(str(public/'outcome-deny-state.json'),str(outcome))]=(public/'outcome-deny-state.json').read_bytes()
   for (path,key),blob in sorted(states.items()):verify(blob,Path(key),'Ed25519',True,report['roots'],str(Path(path).relative_to(public)))
   for (kind,d), (blob,key,valid) in sorted(inners.items()):verify(blob,key,'Ed25519',valid,report['inner'],kind+':'+d)
  assert len(report['outer'])==50 and sum(v['expectedValid']for v in report['outer'])==49 and len(report['inner'])==6 and sum(not v['expectedValid']for v in report['inner'])==2
  report.update(passed=True,cleanup=True)
 except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
 args.output.write_text(json.dumps(report,indent=2)+'\n');print('PASS: saved actual outer/root/inner signatures independently verified'if report['passed']else'FAIL: saved signature math');return 0 if report['passed']else 1
if __name__=='__main__':raise SystemExit(main())
