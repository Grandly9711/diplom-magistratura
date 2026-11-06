"""Run 4 of the slice 6 exploration (not acceptance evidence): does a MAP whose
JSON Patch removes metadata.resourceVersion only when present type-check, and
does the stale-RV SSA Update still write under it? Output: run4-guarded-map.txt.
Usage (repository root, stand on port 18008): python3 -I -B explore-guarded-map.py"""
import json, sys, time, urllib.request, urllib.error
E = "http://127.0.0.1:18008"; NS = "a14g-" + str(int(time.time()))
def call(m, p, b=None, ct="application/json"):
    d = None if b is None else json.dumps(b).encode()
    r = urllib.request.Request(E + p, data=d, method=m, headers={"Content-Type": ct})
    try:
        with urllib.request.urlopen(r, timeout=30) as x: return x.status, json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
def dep(n, img, rv=None, uid=None):
    m = {"name": n, "namespace": NS}
    if rv: m["resourceVersion"] = rv
    if uid: m["uid"] = uid
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": m, "spec": {"selector": {"matchLabels": {"app": n}},
            "template": {"metadata": {"labels": {"app": n}}, "spec": {"containers": [{"name": "app", "image": img}]}}}}
D = lambda n: f"/apis/apps/v1/namespaces/{NS}/deployments/{n}"
A = lambda n: D(n) + "?fieldManager=a-prime-executor&force=false"
OLD, NEW = "example.invalid/b08@sha256:" + "a"*64, "example.invalid/b08@sha256:" + "b"*64
print("ns", call("POST", "/api/v1/namespaces", {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NS}})[0])
call("PATCH", A("g"), dep("g", OLD), "application/apply-patch+yaml"); time.sleep(4)
_, cur = call("GET", D("g")); rv1, uid = cur["metadata"]["resourceVersion"], cur["metadata"]["uid"]
print("advance", call("PATCH", D("g"), [{"op": "test", "path": "/metadata/uid", "value": uid}, {"op": "add", "path": "/metadata/annotations/x~1adv", "value": "1"}], "application/json-patch+json")[0])
expr = ('(has(object.metadata.resourceVersion) ? [JSONPatch{op: "remove", path: "/metadata/resourceVersion"}] : []) + '
        '[JSONPatch{op: "replace", path: "/metadata/uid", value: oldObject.metadata.uid}] + '
        '[JSONPatch{op: "add", path: "/metadata/annotations/b08.example.test~1map", value: '
        "'b08.example.test/other' in object.metadata.annotations ? 'after' : 'before'}]")
pol = {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy", "metadata": {"name": NS},
       "spec": {"matchConstraints": {"resourceRules": [{"apiGroups": ["apps"], "apiVersions": ["v1"], "operations": ["UPDATE"], "resources": ["deployments"]}],
                                     "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": NS}}},
                "matchConditions": [{"name": "u", "expression": "!request.userInfo.username.startsWith('system:')"}],
                "failurePolicy": "Fail", "reinvocationPolicy": "IfNeeded",
                "mutations": [{"patchType": "JSONPatch", "jsonPatch": {"expression": expr}}]}}
code, obj = call("POST", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicies", pol); print("policy", code, obj.get("message"))
code, obj = call("POST", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicybindings", {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicyBinding", "metadata": {"name": NS + "-b"}, "spec": {"policyName": NS, "matchResources": {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": NS}}}}}); print("binding", code, obj.get("message"))
for i in range(60):
    _, cur = call("GET", D("g"))
    code, obj = call("PATCH", A("g") + "&dryRun=All", dep("g", NEW, cur["metadata"]["resourceVersion"], cur["metadata"]["uid"]), "application/apply-patch+yaml")
    ann = (obj.get("metadata") or {}).get("annotations") or {}
    if code == 200 and "b08.example.test/map" in ann: print("active after", i + 1, ann.get("b08.example.test/map")); break
    time.sleep(1)
else: print("NOT ACTIVE", code, obj.get("message"))
code, obj = call("PATCH", A("g"), dep("g", NEW, rv1, uid), "application/apply-patch+yaml")
print("stale rv apply", code, obj.get("reason"), (obj.get("message") or "")[:200], ((obj.get("metadata") or {}).get("annotations") or {}).get("b08.example.test/map"))
_, pc = call("GET", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicies/" + NS); print("policy status", json.dumps(pc.get("status"))[:300])
call("DELETE", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicybindings/" + NS + "-b"); call("DELETE", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicies/" + NS); print("cleanup ns", call("DELETE", "/api/v1/namespaces/" + NS)[0])
