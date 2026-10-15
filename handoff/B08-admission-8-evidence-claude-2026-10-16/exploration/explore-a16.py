"""Slice 8 exploration: audit of admission-object writes against the A-08 trace,
and propagation lag of admission configuration (not acceptance evidence).

The kind apiserver logs Deployment writes of kubernetes-admin and every write of
the six admissionregistration.k8s.io kinds at RequestResponse to its stdout;
events are read through the pod log API and matched by Audit-Id.

Part A, the A-08 trace: inventory list S1, create MAP + binding, activation by
dry-run, a real SSA Update under the policy, delete binding and policy, list S2.
Prints each admission-object event and the Update event with timestamps and the
resourceVersions that the responses carry, plus the list RVs of S1/S2.

Part B, propagation lag, N rounds each:
  B1  policy active; DELETE binding; immediately SSA apply -> still mutated?
  B2  CREATE policy + binding; immediately SSA apply -> already mutated?
  B3  webhook config active; DELETE config; immediately SSA apply -> webhook called?
Every round waits until the previous configuration is fully gone or active.
Usage: python3 -I -B explore-a16.py ENDPOINT WORKDIR ROUNDS
Run 1 (explore-a16-run1.py) waited for a dry-run without the marker after each
round; admission-added fields are unowned, so the stored marker stayed and the
wait never ended. Run 2 removes the marker by JSON Patch instead.
"""
import base64, http.client, ipaddress, json, os, ssl, subprocess, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E, WORK, ROUNDS = sys.argv[1], sys.argv[2], int(sys.argv[3])
HOST, PORT = urllib.parse.urlparse(E).hostname, urllib.parse.urlparse(E).port
TS = str(int(time.time()))
NS = "a16x-" + TS
P = "b08.example.test/"
APPLY = "application/apply-patch+yaml"
ADM = "/apis/admissionregistration.k8s.io/v1/"
IMG = lambda c: "example.invalid/b08@sha256:" + c * 64
CALLS, LOCK = [], threading.Lock()
conn = http.client.HTTPConnection(HOST, PORT, timeout=30)


def call(method, path, body=None, ctype="application/json"):
    global conn
    data = None if body is None else json.dumps(body)
    for attempt in (1, 2):
        try:
            conn.request(method, path, body=data, headers={"Content-Type": ctype} if data else {})
            r = conn.getresponse()
            raw = r.read()
            try:
                obj = json.loads(raw or b"{}")
            except ValueError:
                obj = {"_raw": raw[:200].decode(errors="replace")}
            return r.status, obj, r.getheader("Audit-Id"), time.time()
        except (http.client.HTTPException, OSError):
            conn.close()
            conn = http.client.HTTPConnection(HOST, PORT, timeout=30)
            if attempt == 2:
                raise


def out(label, value):
    print(label + ": " + json.dumps(value, sort_keys=True), flush=True)


def deployment(name, image, notes=None):
    meta = {"name": name, "namespace": NS}
    if notes:
        meta["annotations"] = notes
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": meta,
            "spec": {"selector": {"matchLabels": {"app": name}},
                     "template": {"metadata": {"labels": {"app": name}},
                                  "spec": {"containers": [{"name": "app", "image": image}]}}}}


def apply_path(name, dry=False):
    return f"/apis/apps/v1/namespaces/{NS}/deployments/{name}?fieldManager=a-prime-executor&force=true" + ("&dryRun=All" if dry else "")


def marker_of(obj, key):
    return ((obj.get("metadata") or {}).get("annotations") or {}).get(P + key)


NS_SEL = {"matchLabels": {"kubernetes.io/metadata.name": NS}}
NOT_SYSTEM = [{"name": "not-system", "expression": "!request.userInfo.username.startsWith('system:')"}]


def map_policy(name, value):
    expr = (f"[JSONPatch{{op: \"add\", path: \"/metadata/annotations/b08.example.test~1map\", value: '{value}'}}]")
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy", "metadata": {"name": name},
            "spec": {"matchConstraints": {"resourceRules": [{"apiGroups": ["apps"], "apiVersions": ["v1"],
                                                             "operations": ["UPDATE"], "resources": ["deployments"]}],
                                          "namespaceSelector": NS_SEL},
                     "matchConditions": NOT_SYSTEM, "failurePolicy": "Fail", "reinvocationPolicy": "Never",
                     "mutations": [{"patchType": "JSONPatch", "jsonPatch": {"expression": expr}}]}}


def map_binding(policy):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicyBinding",
            "metadata": {"name": policy + "-b"},
            "spec": {"policyName": policy, "matchResources": {"namespaceSelector": NS_SEL}}}


def host_ip():
    _, nodes, _, _ = call("GET", "/api/v1/nodes")
    node_ips = [a["address"] for n in nodes["items"] for a in n["status"]["addresses"] if a["type"] == "InternalIP"]
    lines = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, check=True).stdout
    for line in lines.splitlines():
        iface = ipaddress.ip_interface(line.split()[3])
        for ip in node_ips:
            if ipaddress.ip_address(ip) in iface.network and str(iface.ip) != ip:
                return str(iface.ip)
    raise SystemExit("no host address")


def certificates(ip):
    os.makedirs(WORK)
    run = lambda *a: subprocess.run(a, cwd=WORK, check=True, capture_output=True)
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
        "-keyout", "ca.key", "-out", "ca.crt", "-days", "1", "-subj", "/CN=a16-explore-ca")
    run("openssl", "req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
        "-keyout", "leaf.key", "-out", "leaf.csr", "-subj", "/CN=" + ip)
    with open(os.path.join(WORK, "ext.cnf"), "w") as f:
        f.write(f"subjectAltName=IP:{ip}\nextendedKeyUsage=serverAuth\n")
    run("openssl", "x509", "-req", "-in", "leaf.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial",
        "-out", "leaf.crt", "-days", "1", "-extfile", "ext.cnf")
    return open(os.path.join(WORK, "ca.crt"), "rb").read()


class Hook(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        review = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        req = review["request"]
        meta = (req.get("object") or {}).get("metadata", {})
        tag = self.path.split("?")[0].strip("/")
        with LOCK:
            CALLS.append({"tag": tag, "name": meta.get("name"), "dryRun": bool(req.get("dryRun")), "t": time.time()})
        key = P + "webhook"
        op = ({"op": "add", "path": "/metadata/annotations", "value": {key: tag}} if meta.get("annotations") is None else
              {"op": "add", "path": "/metadata/annotations/" + key.replace("/", "~1"), "value": tag})
        response = {"uid": req["uid"], "allowed": True, "patchType": "JSONPatch",
                    "patch": base64.b64encode(json.dumps([op]).encode()).decode()}
        body = json.dumps({"apiVersion": "admission.k8s.io/v1", "kind": "AdmissionReview", "response": response}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def webhook_config(name, url, ca):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingWebhookConfiguration", "metadata": {"name": name},
            "webhooks": [{"name": name + ".b08.example.test", "clientConfig": {"url": url, "caBundle": base64.b64encode(ca).decode()},
                          "rules": [{"apiGroups": ["apps"], "apiVersions": ["v1"], "operations": ["UPDATE"],
                                     "resources": ["deployments"], "scope": "Namespaced"}],
                          "namespaceSelector": NS_SEL, "matchConditions": NOT_SYSTEM, "failurePolicy": "Fail",
                          "sideEffects": "None", "admissionReviewVersions": ["v1"], "timeoutSeconds": 5,
                          "reinvocationPolicy": "Never"}]}


def await_dry(name, image, predicate, what, limit=60):
    for i in range(limit * 10):
        code, obj, _, _ = call("PATCH", apply_path(name, dry=True), deployment(name, image), APPLY)
        if predicate(code, obj):
            return i + 1
        time.sleep(0.1)
    raise SystemExit("not observed: " + what)


def clear_marker(name, key, what, limit=60):
    """Removes the marker by JSON Patch until no mutator re-adds it. Fields added
    by admission are not owned by the applier, so a later apply keeps them."""
    path = f"/apis/apps/v1/namespaces/{NS}/deployments/{name}"
    for i in range(limit * 10):
        code, obj, _, _ = call("GET", path)
        if marker_of(obj, key) is None:
            return i
        code, obj, _, _ = call("PATCH", path, [{"op": "remove", "path": "/metadata/annotations/" + (P + key).replace("/", "~1")}],
                               "application/json-patch+json")
        if code == 200 and marker_of(obj, key) is None:
            return i + 1
        time.sleep(0.1)
    raise SystemExit("not observed: " + what)


def audit_events(ids):
    _, pods, _, _ = call("GET", "/api/v1/namespaces/kube-system/pods?labelSelector=" + urllib.parse.quote("component=kube-apiserver"))
    pod = pods["items"][0]["metadata"]["name"]
    _, _, _, _ = call("GET", "/version")
    conn.request("GET", f"/api/v1/namespaces/kube-system/pods/{pod}/log")
    text = conn.getresponse().read().decode()
    found = {}
    for line in text.splitlines():
        if line.startswith('{"kind":"Event"'):
            ev = json.loads(line)
            if ev["auditID"] in ids and ev["stage"] == "ResponseComplete":
                found[ev["auditID"]] = ev
    return found


def ev_summary(ev):
    resp = ev.get("responseObject") or {}
    return {"verb": ev.get("verb"), "resource": (ev.get("objectRef") or {}).get("resource"), "name": (ev.get("objectRef") or {}).get("name"),
            "user": (ev.get("user") or {}).get("username"), "code": (ev.get("responseStatus") or {}).get("code"),
            "received": ev.get("requestReceivedTimestamp"), "stage": ev.get("stageTimestamp"),
            "response_kind": resp.get("kind"), "response_rv": (resp.get("metadata") or {}).get("resourceVersion"),
            "response_deletionTimestamp": (resp.get("metadata") or {}).get("deletionTimestamp"),
            "annotations": {k: v for k, v in (ev.get("annotations") or {}).items() if not k.startswith("authorization.k8s.io/")}}


def inventory_rv():
    rvs = {}
    for res in ("mutatingadmissionpolicies", "mutatingadmissionpolicybindings", "mutatingwebhookconfigurations"):
        _, obj, _, _ = call("GET", ADM + res)
        rvs[res] = {"list_rv": obj["metadata"]["resourceVersion"], "items": sorted(i["metadata"]["name"] for i in obj["items"])}
    return rvs


def main():
    out("namespace", {"code": call("POST", "/api/v1/namespaces", {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NS}})[0]})
    for name in ("trace", "lag"):
        code, _, _, _ = call("PATCH", apply_path(name), deployment(name, IMG("a")), APPLY)
        out("create " + name, {"code": code})
    time.sleep(3)

    # Part A: the A-08 trace with audit.
    ids = {}
    s1 = inventory_rv()
    pol = "a16x-trace-" + TS
    code, obj, ids["create policy"], _ = call("POST", ADM + "mutatingadmissionpolicies", map_policy(pol, "trace"))
    code, obj, ids["create binding"], _ = call("POST", ADM + "mutatingadmissionpolicybindings", map_binding(pol))
    out("A activation dry-runs", {"n": await_dry("trace", IMG("b"), lambda c, o: c == 200 and marker_of(o, "map") == "trace", "trace active")})
    code, obj, ids["update"], _ = call("PATCH", apply_path("trace"), deployment("trace", IMG("b")), APPLY)
    out("A update", {"code": code, "marker": marker_of(obj, "map"), "rv": obj["metadata"]["resourceVersion"]})
    code, obj, ids["delete binding"], _ = call("DELETE", ADM + "mutatingadmissionpolicybindings/" + pol + "-b")
    code, obj, ids["delete policy"], _ = call("DELETE", ADM + "mutatingadmissionpolicies/" + pol)
    s2 = inventory_rv()
    out("A S1", s1)
    out("A S2", s2)
    time.sleep(2)
    events = audit_events(set(ids.values()))
    for label, i in ids.items():
        out("A event " + label, ev_summary(events[i]) if i in events else {"missing": i})

    # Part B1: deactivation lag of a MAP binding.
    clear_marker("lag", "map", "initial")
    b1 = []
    for r in range(ROUNDS):
        pol = f"a16x-b1-{TS}-{r}"
        call("POST", ADM + "mutatingadmissionpolicies", map_policy(pol, f"r{r}"))
        call("POST", ADM + "mutatingadmissionpolicybindings", map_binding(pol))
        await_dry("lag", IMG("b"), lambda c, o: c == 200 and marker_of(o, "map") == f"r{r}", f"b1 round {r} active")
        code_d, _, aid_d, t_d = call("DELETE", ADM + "mutatingadmissionpolicybindings/" + pol + "-b")
        code_u, obj, aid_u, t_u = call("PATCH", apply_path("lag"), deployment("lag", IMG("c" if r % 2 else "d")), APPLY)
        b1.append({"round": r, "delete": code_d, "update": code_u, "mutated": marker_of(obj, "map") == f"r{r}",
                   "gap_ms": round((t_u - t_d) * 1000, 1), "audit_delete": aid_d, "audit_update": aid_u})
        call("DELETE", ADM + "mutatingadmissionpolicies/" + pol)
        clear_marker("lag", "map", f"b1 round {r} gone")
    out("B1 deactivation", {"rounds": len(b1), "mutated_after_delete": sum(x["mutated"] for x in b1),
                            "gap_ms_median": sorted(x["gap_ms"] for x in b1)[len(b1) // 2]})
    for x in b1:
        if x["mutated"]:
            out("B1 mutated round", x)
    # Audit order for the mutated rounds: delete event and update event timestamps.
    hits = [x for x in b1 if x["mutated"]][:5]
    if hits:
        evs = audit_events({x["audit_delete"] for x in hits} | {x["audit_update"] for x in hits})
        for x in hits:
            out("B1 audit order round %d" % x["round"], {"delete": ev_summary(evs[x["audit_delete"]]) if x["audit_delete"] in evs else None,
                                                         "update": ev_summary(evs[x["audit_update"]]) if x["audit_update"] in evs else None})

    # Part B2: activation lag of a MAP.
    b2 = []
    for r in range(ROUNDS):
        pol = f"a16x-b2-{TS}-{r}"
        call("POST", ADM + "mutatingadmissionpolicies", map_policy(pol, f"s{r}"))
        _, _, _, t_c = call("POST", ADM + "mutatingadmissionpolicybindings", map_binding(pol))
        code_u, obj, _, t_u = call("PATCH", apply_path("lag"), deployment("lag", IMG("c" if r % 2 else "d")), APPLY)
        b2.append({"round": r, "update": code_u, "mutated": marker_of(obj, "map") == f"s{r}", "gap_ms": round((t_u - t_c) * 1000, 1)})
        call("DELETE", ADM + "mutatingadmissionpolicybindings/" + pol + "-b")
        call("DELETE", ADM + "mutatingadmissionpolicies/" + pol)
        clear_marker("lag", "map", f"b2 round {r} gone")
    out("B2 activation", {"rounds": len(b2), "mutated_immediately": sum(x["mutated"] for x in b2)})

    # Part B3: deactivation lag of a mutating webhook configuration.
    ip = host_ip()
    ca = certificates(ip)
    server = ThreadingHTTPServer((ip, 0), Hook)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(os.path.join(WORK, "leaf.crt"), os.path.join(WORK, "leaf.key"))
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"https://{ip}:{server.server_address[1]}"
    b3 = []
    try:
        for r in range(ROUNDS):
            name = f"a16x-b3-{TS}-{r}"
            call("POST", ADM + "mutatingwebhookconfigurations", webhook_config(name, f"{url}/w{r}", ca))
            await_dry("lag", IMG("b"), lambda c, o: c == 200 and marker_of(o, "webhook") == f"w{r}", f"b3 round {r} active")
            code_d, _, _, t_d = call("DELETE", ADM + "mutatingwebhookconfigurations/" + name)
            code_u, obj, _, t_u = call("PATCH", apply_path("lag"), deployment("lag", IMG("c" if r % 2 else "d")), APPLY)
            b3.append({"round": r, "delete": code_d, "update": code_u, "called": marker_of(obj, "webhook") == f"w{r}",
                       "gap_ms": round((t_u - t_d) * 1000, 1)})
            clear_marker("lag", "webhook", f"b3 round {r} gone")
    finally:
        server.shutdown()
    out("B3 webhook deactivation", {"rounds": len(b3), "called_after_delete": sum(x["called"] for x in b3)})
    for x in b3:
        if x["called"]:
            out("B3 called round", x)
    out("cleanup", {"namespace": call("DELETE", "/api/v1/namespaces/" + NS)[0]})


main()
