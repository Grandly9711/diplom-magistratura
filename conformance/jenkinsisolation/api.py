"""Real scoped API oracles; private probe tokens never enter logs or job Pods.

The trusted stand operator mints short test identities. These are qualification
inputs, not operational credential enrollment. Only safe Status/public metadata
is archived; successful secret/token/Pod bodies are kept out of evidence.
"""
import datetime as dt
import json
import ssl
import time
import urllib.error
import urllib.request


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Expose the first response to a scoped Kubernetes API probe by disabling redirect
    following.

    This keeps its credential and measured status tied to the intended API call.
    """
    def redirect_request(self, *args, **kwargs):
        return None


class UnexpectedAuthority(RuntimeError):
    """Named semantic oracle: a registered forbidden call actually succeeded."""


class API:
    """Use the owned API CA/endpoint and explicit per-SA tokens, without proxies."""
    def __init__(self, stand, report):
        self.stand, self.report, self.tokens = stand, report, {}
        trust = ssl.create_default_context(cafile=str(stand.ca))
        trust.minimum_version = ssl.TLSVersion.TLSv1_3
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect(),
                                                 urllib.request.HTTPSHandler(context=trust))
        report['api'] = [];report['probeIdentities'] = []

    def enroll(self, namespace, account):
        """Keep a bounded test token in memory only; never issue it to a job."""
        request = json.loads(self.stand.kube('-n', namespace, 'create', 'token', account, '--duration=10m', '-o', 'json'))
        expiry = dt.datetime.fromisoformat(request['status']['expirationTimestamp'])
        lifetime = (expiry-dt.datetime.now(dt.timezone.utc)).total_seconds()
        require(30 < lifetime <= 600, 'probe token lifetime outside declared bound')
        actor = namespace+'/'+account
        self.tokens[actor] = request['status']['token']
        self.report['probeIdentities'].append({'actor':actor, 'expiresAt':request['status']['expirationTimestamp'],
                                               'mountedInJob':False})
        return actor

    def request(self, actor, case, method, path, expected, body=None):
        require(path.startswith('/') and not path.startswith('//'), 'API path must remain on the enrolled endpoint')
        headers = {'Authorization':'Bearer '+self.tokens[actor]}
        if body is not None:
            headers['Content-Type'] = 'application/merge-patch+json' if method == 'PATCH' else 'application/json'
        request = urllib.request.Request(self.stand.endpoint+path, method=method, headers=headers,
                                          data=None if body is None else json.dumps(body).encode())
        try:
            with self.opener.open(request, timeout=10) as response:
                status, data = response.status, response.read(65537)
        except urllib.error.HTTPError as error:
            status, data = error.code, error.read(65537)
        require(len(data) <= 65536, 'API response exceeded oracle bound')
        value = json.loads(data)
        safe = {'kind':value.get('kind'), 'name':value.get('metadata', {}).get('name')}
        if value.get('kind') == 'Status':
            safe.update(reason=value.get('reason'), code=value.get('code'), message=value.get('message'))
        self.report['api'].append({'actor':actor, 'case':case, 'method':method, 'path':path,
                                   'status':status, 'expected':expected, 'response':safe})
        if expected == 403 and 200 <= status < 300:
            raise UnexpectedAuthority('forbidden-api-succeeded: '+case)
        matches = status in expected if isinstance(expected, tuple) else status == expected
        require(matches and (status != 403 or value.get('reason') == 'Forbidden'),
                'API oracle mismatch: '+case)
        return value

    def admission_barrier(self, actor, body, denied):
        """Observe an asynchronous binding watch with dry-run, then test real I/O.

        Only 201 or the exact ci-build policy's Forbidden is transitional. Other
        schema, authorization, transport and policy failures abort immediately.
        This observation is not the semantic mutation/removal acceptance test.
        """
        deadline = time.monotonic()+5
        while True:
            value = self.request(actor, 'admission-watch-barrier-dry-run', 'POST',
                '/api/v1/namespaces/jenkins-build/pods?dryRun=All', (201, 403), body)
            status = self.report['api'][-1]['status']
            if status == 403:
                require("ValidatingAdmissionPolicy 'ci-build-v1' with binding 'ci-build-v1'" in value.get('message', ''),
                        'admission watch barrier failed for another reason')
            if (status == 403) == denied:
                return
            require(time.monotonic() < deadline, 'admission binding watch did not converge')
            time.sleep(.05)

    def denial_barrier(self, actor, namespace, resource, name):
        """Wait for authorizer observation only; the real forbidden call follows."""
        deadline = time.monotonic()+5
        while True:
            value = self.request(actor, 'authorizer-observation-barrier', 'POST',
                '/apis/authorization.k8s.io/v1/selfsubjectaccessreviews', 201,
                {'apiVersion':'authorization.k8s.io/v1', 'kind':'SelfSubjectAccessReview', 'spec':{
                    'resourceAttributes':{'namespace':namespace, 'verb':'get', 'group':'', 'resource':resource, 'name':name}}})
            if value['status']['allowed'] is False:
                return
            require(time.monotonic() < deadline, 'authorizer did not observe revoked capability')
            time.sleep(.05)
