"""A-07 exploration 2: JSON Patch test ops and a recreated target under the stripping MAP."""
import runpy, sys, time
sys.argv = ["x"]
src = open(sys.argv[0] if False else "/tmp/claude-1000/-home-user-code-university-magistr-diplom/1f0373f7-67a5-4ea2-99b9-41a750fd5c5f/scratchpad/a07/explore.py").read()
src = src.split('show("ns"')[0]
g = {}
exec(src, g)
call, show, deployment, map_policy, binding, apply_path, prepare, APPLY = (g[k] for k in
    ["call", "show", "deployment", "map_policy", "binding", "apply_path", "prepare", "APPLY"])
NS = g["NS"]
D = f"/apis/apps/v1/namespaces/{NS}/deployments/"
show("ns", call("POST", "/api/v1/namespaces", {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NS}}))
rv1, uid1 = prepare("p-json")
rv1r, uid1r = prepare("p-recreated")
MARK = 'JSONPatch{op: "add", path: "/metadata/annotations/b08.example.test~1mutated", value: "1"}'
expr = (f'[JSONPatch{{op: "remove", path: "/metadata/resourceVersion"}}, '
        f'JSONPatch{{op: "replace", path: "/metadata/uid", value: oldObject.metadata.uid}}, {MARK}]')
show("policy", call("POST", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicies", map_policy("a07-both", expr)))
show("binding", call("POST", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicybindings", binding("a07-both")))
_, cur, _ = call("GET", D + "p-json")
for i in range(30):
    res = call("PATCH", apply_path("p-json", dry=True), deployment("p-json", "registry.k8s.io/pause:3.9",
               cur["metadata"]["resourceVersion"], cur["metadata"]["uid"]), APPLY)
    if res[0] == 200 and (res[1]["metadata"].get("annotations") or {}).get("b08.example.test/mutated"):
        show("activation", res); break
    time.sleep(1)
show("json-patch test stale RV", call("PATCH", D + "p-json?fieldManager=a-prime-executor", [
    {"op": "test", "path": "/metadata/uid", "value": uid1},
    {"op": "test", "path": "/metadata/resourceVersion", "value": rv1},
    {"op": "replace", "path": "/spec/template/spec/containers/0/image", "value": "registry.k8s.io/pause:3.9"}],
    "application/json-patch+json"))
show("json-patch test stale UID", call("PATCH", D + "p-json?fieldManager=a-prime-executor", [
    {"op": "test", "path": "/metadata/uid", "value": "00000000-0000-4000-8000-000000000001"},
    {"op": "replace", "path": "/spec/template/spec/containers/0/image", "value": "registry.k8s.io/pause:3.9"}],
    "application/json-patch+json"))
_, after, _ = call("GET", D + "p-json")
print("p-json image after:", after["spec"]["template"]["spec"]["containers"][0]["image"])
# recreated target: delete and recreate, then apply with the old UID/RV
show("delete", call("DELETE", D + "p-recreated", {"kind": "DeleteOptions", "apiVersion": "v1", "preconditions": {"uid": uid1r}}))
for i in range(30):
    if call("GET", D + "p-recreated")[0] == 404: break
    time.sleep(1)
show("recreate", call("PATCH", apply_path("p-recreated"), deployment("p-recreated", "registry.k8s.io/pause:3.10"), APPLY))
show("apply with old UID/RV on recreated", call("PATCH", apply_path("p-recreated"),
     deployment("p-recreated", "registry.k8s.io/pause:3.9", rv1r, uid1r), APPLY))
_, after, _ = call("GET", D + "p-recreated")
print("recreated: image", after["spec"]["template"]["spec"]["containers"][0]["image"], "uid", after["metadata"]["uid"], "old uid", uid1r)
call("DELETE", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicybindings/a07-both-b")
call("DELETE", "/apis/admissionregistration.k8s.io/v1/mutatingadmissionpolicies/a07-both")
call("DELETE", f"/api/v1/namespaces/{NS}")
