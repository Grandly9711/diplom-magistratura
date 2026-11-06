"""Slice 8 exploration, part B4 (not acceptance evidence): how long a deleted
MutatingAdmissionPolicy binding or policy keeps mutating. Each round activates a
fresh policy+binding (dry-run shows its round marker), deletes the binding (B4a)
or the policy (B4b), then repeats dry-run SSA applies without pause until the
round marker is gone, and records the elapsed time and how many dry-runs were
still mutated. Usage: python3 -I -B explore-a16-lag.py ENDPOINT ROUNDS"""
import http.client, json, sys, time, urllib.parse
E, ROUNDS = sys.argv[1], int(sys.argv[2])
U = urllib.parse.urlparse(E)
conn = http.client.HTTPConnection(U.hostname, U.port, timeout=30)
TS = str(int(time.time())); NS = "a16l-" + TS
ADM = "/apis/admissionregistration.k8s.io/v1/"
IMG = "example.invalid/b08@sha256:" + "a" * 64
SEL = {"matchLabels": {"kubernetes.io/metadata.name": NS}}
def call(m, p, b=None, ct="application/json"):
    conn.request(m, p, body=None if b is None else json.dumps(b), headers={"Content-Type": ct} if b is not None else {})
    r = conn.getresponse(); raw = r.read()
    return r.status, (json.loads(raw) if raw else {})
def dep(img):
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": "lag", "namespace": NS},
            "spec": {"selector": {"matchLabels": {"app": "lag"}}, "template": {"metadata": {"labels": {"app": "lag"}},
            "spec": {"containers": [{"name": "app", "image": img}]}}}}
DRY = f"/apis/apps/v1/namespaces/{NS}/deployments/lag?fieldManager=x&force=true&dryRun=All"
def marker(o): return ((o.get("metadata") or {}).get("annotations") or {}).get("b08.example.test/map")
def policy(name, v):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy", "metadata": {"name": name},
            "spec": {"matchConstraints": {"resourceRules": [{"apiGroups": ["apps"], "apiVersions": ["v1"], "operations": ["UPDATE"], "resources": ["deployments"]}], "namespaceSelector": SEL},
                     "failurePolicy": "Fail", "reinvocationPolicy": "Never",
                     "mutations": [{"patchType": "JSONPatch", "jsonPatch": {"expression": f"[JSONPatch{{op: \"add\", path: \"/metadata/annotations/b08.example.test~1map\", value: '{v}'}}]"}}]}}
def binding(p):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicyBinding", "metadata": {"name": p + "-b"},
            "spec": {"policyName": p, "matchResources": {"namespaceSelector": SEL}}}
print("ns", call("POST", "/api/v1/namespaces", {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NS}})[0])
print("create", call("PATCH", f"/apis/apps/v1/namespaces/{NS}/deployments/lag?fieldManager=x&force=true", dep(IMG), "application/apply-patch+yaml")[0])
time.sleep(2)
for variant in ("binding", "policy"):
    res = []
    for r in range(ROUNDS):
        p = f"a16l-{variant}-{TS}-{r}"; v = f"{variant[0]}{r}"
        call("POST", ADM + "mutatingadmissionpolicies", policy(p, v)); call("POST", ADM + "mutatingadmissionpolicybindings", binding(p))
        t0 = time.time()
        while marker(call("PATCH", DRY, dep(IMG), "application/apply-patch+yaml")[1]) != v:
            if time.time() - t0 > 60: raise SystemExit("not active")
        activation = time.time() - t0
        target = ADM + ("mutatingadmissionpolicybindings/" + p + "-b" if variant == "binding" else "mutatingadmissionpolicies/" + p)
        code, _ = call("DELETE", target); td = time.time(); still = 0
        while True:
            c, o = call("PATCH", DRY, dep(IMG), "application/apply-patch+yaml")
            if marker(o) != v: break
            still += 1
            if time.time() - td > 60: raise SystemExit("never gone")
        lag = time.time() - td
        res.append({"activation_ms": round(activation * 1000), "lag_ms": round(lag * 1000, 1), "mutated_dry_runs_after_delete": still, "delete": code})
        other = ADM + ("mutatingadmissionpolicies/" + p if variant == "binding" else "mutatingadmissionpolicybindings/" + p + "-b")
        call("DELETE", other); time.sleep(0.3)
    lags = sorted(x["lag_ms"] for x in res); acts = sorted(x["activation_ms"] for x in res)
    print(f"B4 {variant}: " + json.dumps({"rounds": len(res), "lag_ms_min": lags[0], "lag_ms_median": lags[len(lags)//2], "lag_ms_max": lags[-1],
          "min_mutated_dry_runs_after_delete": min(x["mutated_dry_runs_after_delete"] for x in res),
          "activation_ms_median": acts[len(acts)//2], "activation_ms_max": acts[-1]}))
    print(f"B4 {variant} rounds: " + json.dumps(res))
print("cleanup ns", call("DELETE", "/api/v1/namespaces/" + NS)[0])
