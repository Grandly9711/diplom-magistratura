#!/usr/bin/env python3
"""Check saved public DSSE bytes through manual PAE/OpenSSL, never outcome trust.

No project Go code is used. Mathematical signatures and exact saved PAE hashes
are checked; no current authority/live replay, KMS or signed v2 outcome is claimed.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
POD='application/vnd.aprime.pod-observation.v1+json'
AUTH='application/vnd.aprime.outcome-authority.v2+json'
PREDICATE='https://example.invalid/aprime/verified-outcome/present-pod/v2'

def decoded(value):return base64.b64decode(value.replace('\n',''),validate=True)
def digest(value):return 'sha256:'+hashlib.sha256(value).hexdigest()
def pae(typ,payload):
    typ=typ.encode();return b'DSSEv1 '+str(len(typ)).encode()+b' '+typ+b' '+str(len(payload)).encode()+b' '+payload

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    report=dict(passed=False,cleanup=False,envelopes=[],trustBundles=[],negativeEnvelopes=[],policies=[],unsignedPayloads=[])
    try:
        report['openssl']=subprocess.check_output(['openssl','version'],text=True).strip()
        with tempfile.TemporaryDirectory(prefix='pod-outcome-public-crypto-') as temp:
            folder=Path(temp)
            def verify(frame,key,der=False,expected=0):
                payload=decoded(frame['payload']);assert len(frame['signatures'])==1
                (folder/'pae').write_bytes(pae(frame['payloadType'],payload));(folder/'public').write_bytes(key);(folder/'signature').write_bytes(decoded(frame['signatures'][0]['sig']))
                command=['openssl','pkeyutl','-verify','-rawin','-pubin','-inkey',str(folder/'public'),'-in',str(folder/'pae'),'-sigfile',str(folder/'signature')]
                if der:command+=['-keyform','DER']
                result=subprocess.run(command,capture_output=True,text=True,timeout=10);assert result.returncode==expected,(result.stdout,result.stderr)
                return payload,result
            for directory in ('live-01','live-02','live-03','live-04','terminal-regression-live-01'):
                public=HERE/directory/'public';run=json.loads((HERE/directory/'report.json').read_text());frame=json.loads((public/'witness-trust.json').read_text())
                assert frame['payloadType']=='application/vnd.aprime.witness-trust.v1+json'
                raw,_=verify(frame,(public/'witness-root.pem').read_bytes());trust=json.loads(raw);key=decoded(trust['publicKey']);assert len(key)==32
                spki=bytes.fromhex('302a300506032b6570032100')+key;report['trustBundles'].append(dict(path=directory+'/public/witness-trust.json',exit=0))
                for path in sorted(public.glob('pod-proof-*.json')):
                    signed=json.loads(path.read_text())['Signed'];frame=json.loads(decoded(signed['Envelope']));assert frame['payloadType']==POD
                    payload,_=verify(frame,spki,True);assert payload==decoded(signed['Payload']) and digest(payload)==signed['PayloadDigest']
                    report['envelopes'].append(dict(path=str(path.relative_to(HERE)),exit=0,payloadDigest=digest(payload)))
                path=public/'negative-wrong-key-frame.json'
                if path.exists():
                    signed=json.loads(path.read_text());assert decoded(signed['WitnessPublicKey'])==key;frame=json.loads(decoded(signed['Envelope']));assert frame['payloadType']==POD
                    payload,result=verify(frame,spki,True,1);assert payload==decoded(signed['Payload'])
                    report['negativeEnvelopes'].append(dict(path=str(path.relative_to(HERE)),exit=1,payloadDigest=digest(payload),stdout=result.stdout,keySource='verified Witness trust bundle'))
                for row in run.get('policies',[]):
                    frame=json.loads(decoded(row['envelope']));assert frame['payloadType']==AUTH
                    bad=row['policy']['revision']==2 and row['policy']['status']=='active'
                    payload,result=verify(frame,(public/'outcome-root.pem').read_bytes(),expected=1 if bad else 0);assert json.loads(payload)==row['policy']
                    report['policies'].append(dict(directory=directory,database=row['database'],revision=row['policy']['revision'],status=row['policy']['status'],expectedWrongRoot=bad,exit=result.returncode))
                for path in sorted(public.glob('frozen-*.json')):
                    saved=json.loads(path.read_text());payload=decoded(saved['Payload']);assert digest(payload)==saved['PayloadDigest'] and digest(pae(saved['PayloadType'],payload))==saved['SigningInputDigest']
                    statement=json.loads(payload);p=statement['predicate'];assert statement['predicateType']==PREDICATE and p['verdict']=='succeeded' and p['effectHistory']=='unknown' and p['ownership']=='unbound'
                    witness=p['witness'];frame=json.loads(decoded(witness['envelope']));assert frame['payloadType']==POD
                    raw,_=verify(frame,spki,True);assert raw==decoded(witness['payload'])
                    cfg=json.loads((public/('outcome-'+saved['AttemptID']+'-bootstrap.json')).read_text())['Config'];root=decoded(cfg['Qualification']['PublicKey']);assert len(root)==32 and digest(root)==cfg['Qualification']['Anchor']['PublicKeyDigest']
                    frame=json.loads(decoded(p['qualificationEnvelope']));assert frame['payloadType']=='application/vnd.aprime.platform-qualification.v1+json'
                    raw,_=verify(frame,bytes.fromhex('302a300506032b6570032100')+root,True);assert digest(raw)==p['terminal']['Binding']['Qualification']['payloadDigest']
                    frame=json.loads(decoded(p['authorityEnvelope']));assert frame['payloadType']==AUTH;raw,_=verify(frame,(public/'outcome-root.pem').read_bytes());assert json.loads(raw)==p['outcomeAuthority']['Policy']
                    report['unsignedPayloads'].append(dict(path=str(path.relative_to(HERE)),unsignedV2Payload=True,outcomeSignaturePresent=False,payloadDigest=digest(payload),signingInputDigest=saved['SigningInputDigest'],trailingWhitespace=payload!=payload.rstrip(),innerSignaturesValid=True))
        assert len(report['envelopes'])==20 and len(report['trustBundles'])==5 and len(report['negativeEnvelopes'])==3
        assert len(report['policies'])==26 and sum(p['exit']==1 for p in report['policies'])==4
        assert len(report['unsignedPayloads'])==6 and sum(p['trailingWhitespace'] for p in report['unsignedPayloads'])==2
        report.update(passed=True,cleanup=True)
    except Exception as error:report.update(errorType=type(error).__name__,diagnostic=str(error))
    args.output.write_text(json.dumps(report,indent=2)+'\n');print('PASS: saved inner signatures/PAE; all v2 payloads remain unsigned' if report['passed'] else 'FAIL: saved public crypto check');return 0 if report['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
