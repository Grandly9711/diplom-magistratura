"""A-07 exploration against a disposable kind stand (not evidence)."""
import json, sys, time, urllib.request, urllib.error

E = "http://127.0.0.1:18007"
NS = "a07x-" + str(int(time.time()))


def call(method, path, body=None, ctype="application/json"):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(E + path, data=data, method=method, headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b"{}"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), dict(e.headers)


def show(label, res):
    code, obj, headers = res
    meta = obj.get("metadata", {})
    print(f"{label}: HTTP {code} kind={obj.get('kind')} reason={obj.get('reason')} msg={obj.get('message')!r} "
          f"rv={meta.get('resourceVersion')} ann={meta.get('annotations')} warn={headers.get('Warning')}")
    return res


def deployment(name, image, rv=None, uid=None):
    meta = {"name": name, "namespace": NS}
    if rv:
        meta["resourceVersion"] = rv
    if uid:
        meta["uid"] = uid
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": meta,
            "spec": {"selector": {"matchLabels": {"app": name}},
                     "template": {"metadata": {"labels": {"app": name}},
                                  "spec": {"containers": [{"name": "app", "image": image}]}}}}


def map_policy(name, expression):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy",
            "metadata": {"name": name},
            "spec": {"matchConstraints": {"resourceRules": [{"apiGroups": ["apps"], "apiVersions": ["v1"],
                                                             "operations": ["UPDATE"], "resources": ["deployments"]}],
                                          "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": NS}}},
                     "matchConditions": [{"name": "probe-only", "expression": "object.metadata.name.startsWith('p-') && !request.userInfo.username.startsWith('system:')"}],
                     "failurePolicy": "Fail", "reinvocationPolicy": "Never",
                     "mutations": [{"patchType": "JSONPatch", "jsonPatch": {"expression": expression}}]}}


def binding(policy):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicyBinding",
            "metadata": {"name": policy + "-b"},
            "spec": {"policyName": policy,
                     "matchResources": {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": NS}}}}}


APPLY = "application/apply-patch+yaml"


def apply_path(name, dry=False):
    return f"/apis/apps/v1/namespaces/{NS}/deployments/{name}?fieldManager=a-prime-executor&force=false" + ("&dryRun=All" if dry else "")


def prepare(name):
    show("create " + name, call("PATCH", apply_path(name), deployment(name, "registry.k8s.io/pause:3.10"), APPLY))
    time.sleep(2)
    _, observed, _ = call("GET", f"/apis/apps/v1/namespaces/{NS}/deployments/{name}")
    rv1, uid = observed["metadata"]["resourceVersion"], observed["metadata"]["uid"]
    show("advance " + name, call("PATCH", f"/apis/apps/v1/namespaces/{NS}/deployments/{name}",
                                 [{"op": "test", "path": "/metadata/uid", "value": uid},
                                  {"op": "add", "path": "/metadata/annotations/b08.example.test~1advance", "value": "1"}],
                                 "application/json-patch+json"))
    return rv1, uid


def scenario(policy, expression, name, stale):
    print(f"\n=== {policy}: {expression}")
    rv1, uid = prepare(name)
    show("policy", call("POST", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicies", map_policy(policy, expression)))
    show("binding", call("POST", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicybindings", binding(policy)))
    _, cur, _ = call("GET", f"/apis/apps/v1/namespaces/{NS}/deployments/{name}")
    fresh = deployment(name, "registry.k8s.io/pause:3.9", cur["metadata"]["resourceVersion"], cur["metadata"]["uid"])
    for i in range(30):
        res = call("PATCH", apply_path(name, dry=True), fresh, APPLY)
        if res[0] == 200 and (res[1]["metadata"].get("annotations") or {}).get("b08.example.test/mutated"):
            show("activation dry-run", res)
            break
        time.sleep(1)
    else:
        show("activation NOT OBSERVED", res)
    body = deployment(name, "registry.k8s.io/pause:3.9", rv1 if stale == "rv" else cur["metadata"]["resourceVersion"],
                      uid if stale == "rv" else "00000000-0000-4000-8000-000000000001")
    show("stale " + stale + " apply", call("PATCH", apply_path(name), body, APPLY))
    _, after, _ = call("GET", f"/apis/apps/v1/namespaces/{NS}/deployments/{name}")
    print("after image:", after["spec"]["template"]["spec"]["containers"][0]["image"], "uid", after["metadata"]["uid"], "ann", after["metadata"].get("annotations"))
    call("DELETE", f"/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicybindings/{policy}-b")
    call("DELETE", f"/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicies/{policy}")
    time.sleep(3)


show("ns", call("POST", "/api/v1/namespaces", {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NS}}))
MARK = 'JSONPatch{op: "add", path: "/metadata/annotations/b08.example.test~1mutated", value: "1"}'
scenario("a07-marker-only", f"[{MARK}]", "p-marker", "rv")
scenario("a07-remove-rv", f'[JSONPatch{{op: "remove", path: "/metadata/resourceVersion"}}, {MARK}]', "p-norv", "rv")
scenario("a07-uid-from-old", f'[JSONPatch{{op: "replace", path: "/metadata/uid", value: oldObject.metadata.uid}}, {MARK}]', "p-uid", "uid")
scenario("a07-rv-from-old", f'[JSONPatch{{op: "replace", path: "/metadata/resourceVersion", value: oldObject.metadata.resourceVersion}}, {MARK}]', "p-rvold", "rv")
# control without any policy
print("\n=== control, no policy")
rv1, uid = prepare("p-control")
show("stale rv apply (control)", call("PATCH", apply_path("p-control"), deployment("p-control", "registry.k8s.io/pause:3.9", rv1, uid), APPLY))
call("DELETE", f"/api/v1/namespaces/{NS}")
