"""Slice 7 exploration: audit traces of MutatingAdmissionPolicy versus mutating webhook
(not acceptance evidence).

The kind apiserver runs with --audit-log-path=- and a policy that logs Deployment
requests of kubernetes-admin: namespace a15x-meta at Metadata, a15x-req at Request,
every other namespace at RequestResponse. Events are read back through the pod log
API of kube-apiserver and matched by the Audit-Id header of each response.

Scenarios, separated by the Deployment name prefix in matchConditions; every
admission object is installed once, after all fixtures exist:

  m1  MAP JSONPatch mark (Never)                 MAP mutates
  m2  MAP JSONPatch set to the present value     MAP matches, object unchanged
  m3  MAP JSONPatch strip RV/UID (Never)         A-07: stale RV written?
  m4  MAP ApplyConfiguration mark (Never)        other patch type
  w1  webhook mark (Never)                       webhook mutates
  w2  webhook allowed, empty patch               webhook matches, object unchanged
  w3  webhook strip RV/UID (Never)               A-13
  c1  MAP mark (IfNeeded) + webhook mark         A-14 safe: reinvocation round
  f1  MAP unconditional remove RV (IfNeeded) + webhook mark   A-14 unsafe: refusal
  x1  no mutator                                 control

Each scenario: a dry-run fresh SSA Update, a fresh SSA Update and, for m3/w3/x1, a
stale-RV SSA Update. Usage: python3 -I -B explore-audit.py ENDPOINT WORKDIR
"""
import base64, ipaddress, json, os, ssl, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E, WORK = sys.argv[1], sys.argv[2]
TS = str(int(time.time()))
NAMESPACES = {"meta": "a15x-meta", "req": "a15x-req", "rr": "a15x-rr-" + TS}
P = "b08.example.test/"
APPLY, JSONP = "application/apply-patch+yaml", "application/json-patch+json"
OLD, NEW = "example.invalid/b08@sha256:" + "a" * 64, "example.invalid/b08@sha256:" + "b" * 64
CALLS, LOCK = [], threading.Lock()


def call(method, path, body=None, ctype="application/json"):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(E + path, data=data, method=method, headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}"), r.headers.get("Audit-Id")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), e.headers.get("Audit-Id")


def out(label, value):
    print(label + ": " + json.dumps(value, sort_keys=True), flush=True)


def deployment(ns, name, image, rv=None, uid=None, notes=None):
    meta = {"name": name, "namespace": ns}
    if rv:
        meta["resourceVersion"] = rv
    if uid:
        meta["uid"] = uid
    if notes:
        meta["annotations"] = notes
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": meta,
            "spec": {"selector": {"matchLabels": {"app": name}},
                     "template": {"metadata": {"labels": {"app": name}},
                                  "spec": {"containers": [{"name": "app", "image": image}]}}}}


def dpath(ns, name):
    return f"/apis/apps/v1/namespaces/{ns}/deployments/{name}"


def apply_path(ns, name, dry=False):
    return dpath(ns, name) + "?fieldManager=a-prime-executor&force=false" + ("&dryRun=All" if dry else "")


def settled(ns, name):
    for _ in range(120):
        code, obj, _ = call("GET", dpath(ns, name))
        meta, status = obj.get("metadata", {}), obj.get("status", {})
        if code == 200 and (meta.get("annotations") or {}).get("deployment.kubernetes.io/revision") \
                and status.get("observedGeneration") == meta.get("generation"):
            return obj
        time.sleep(0.5)
    raise SystemExit("not settled: " + name)


def create(ns, name):
    notes = {P + "const": "1"} if name.startswith("m2") else None
    code, obj, _ = call("PATCH", apply_path(ns, name), deployment(ns, name, OLD, notes=notes), APPLY)
    if code not in (200, 201):
        raise SystemExit(f"create {name}: HTTP {code} {obj.get('message')}")
    return settled(ns, name)


def advance(ns, name, uid):
    code, _, _ = call("PATCH", dpath(ns, name), [{"op": "test", "path": "/metadata/uid", "value": uid},
                      {"op": "add", "path": "/metadata/annotations/b08.example.test~1advance", "value": "1"}], JSONP)
    if code != 200:
        raise SystemExit(f"advance {name}: HTTP {code}")


def host_ip():
    _, nodes, _ = call("GET", "/api/v1/nodes")
    node_ips = [a["address"] for n in nodes["items"] for a in n["status"]["addresses"] if a["type"] == "InternalIP"]
    lines = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, check=True).stdout
    for line in lines.splitlines():
        iface = ipaddress.ip_interface(line.split()[3])
        for ip in node_ips:
            if ipaddress.ip_address(ip) in iface.network and str(iface.ip) != ip:
                return str(iface.ip)
    raise SystemExit(f"NOT EXERCISED: no host address next to {node_ips}")


def certificates(ip):
    os.makedirs(WORK)
    run = lambda *a: subprocess.run(a, cwd=WORK, check=True, capture_output=True)
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
        "-keyout", "ca.key", "-out", "ca.crt", "-days", "1", "-subj", "/CN=a15-explore-ca")
    run("openssl", "req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
        "-keyout", "leaf.key", "-out", "leaf.csr", "-subj", "/CN=" + ip)
    with open(os.path.join(WORK, "ext.cnf"), "w") as f:
        f.write(f"subjectAltName=IP:{ip}\nextendedKeyUsage=serverAuth\n")
    run("openssl", "x509", "-req", "-in", "leaf.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial",
        "-out", "leaf.crt", "-days", "1", "-extfile", "ext.cnf")
    return open(os.path.join(WORK, "ca.crt"), "rb").read()


def annotation_op(meta, key, value):
    if meta.get("annotations") is None:
        return {"op": "add", "path": "/metadata/annotations", "value": {key: value}}
    return {"op": "add", "path": "/metadata/annotations/" + key.replace("~", "~0").replace("/", "~1"), "value": value}


class Hook(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        review = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        req = review["request"]
        obj, old = req.get("object") or {}, req.get("oldObject") or {}
        meta = obj.get("metadata", {})
        kind = self.path.split("?")[0].strip("/")  # the API server appends ?timeout=5s
        ops = []
        if kind == "strip":
            if "resourceVersion" in meta:
                ops.append({"op": "remove", "path": "/metadata/resourceVersion"})
            ops.append({"op": "replace", "path": "/metadata/uid", "value": old.get("metadata", {}).get("uid")})
            ops.append(annotation_op(meta, P + "webhook", "stripped"))
        elif kind == "mark":
            ops.append(annotation_op(meta, P + "webhook", "1"))
        with LOCK:
            CALLS.append({"hook": kind, "ns": meta.get("namespace"), "name": meta.get("name"), "dryRun": bool(req.get("dryRun")),
                          "rv_present": "resourceVersion" in meta})
        response = {"uid": req["uid"], "allowed": True}
        if kind != "noop":
            response.update({"patchType": "JSONPatch", "patch": base64.b64encode(json.dumps(ops).encode()).decode()})
        body = json.dumps({"apiVersion": "admission.k8s.io/v1", "kind": "AdmissionReview", "response": response}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


NS_SELECTOR = {"matchExpressions": [{"key": "kubernetes.io/metadata.name", "operator": "In", "values": sorted(NAMESPACES.values())}]}


def condition(prefixes):
    names = " || ".join(f"object.metadata.name.startsWith('{p}')" for p in prefixes)
    return [{"name": "probe-only", "expression": f"({names}) && !request.userInfo.username.startsWith('system:')"}]


def webhook_config(name, path, prefixes, reinvocation, url, ca):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingWebhookConfiguration", "metadata": {"name": name},
            "webhooks": [{"name": name + ".b08.example.test", "clientConfig": {"url": url + path, "caBundle": base64.b64encode(ca).decode()},
                          "rules": [{"apiGroups": ["apps"], "apiVersions": ["v1"], "operations": ["UPDATE"],
                                     "resources": ["deployments"], "scope": "Namespaced"}],
                          "namespaceSelector": NS_SELECTOR,
                          "matchConditions": condition(prefixes), "failurePolicy": "Fail", "matchPolicy": "Equivalent",
                          "sideEffects": "None", "admissionReviewVersions": ["v1"], "timeoutSeconds": 5,
                          "reinvocationPolicy": reinvocation}]}


MAP_MARK = ("[JSONPatch{op: \"add\", path: \"/metadata/annotations/b08.example.test~1map\", value: "
            "(has(object.metadata.annotations) && ('b08.example.test/webhook' in object.metadata.annotations) "
            "? 'after-webhook' : 'before-webhook')}]")
MAP_CONST = "[JSONPatch{op: \"add\", path: \"/metadata/annotations/b08.example.test~1const\", value: '1'}]"
MAP_STRIP = ("(has(object.metadata.resourceVersion) ? [JSONPatch{op: \"remove\", path: \"/metadata/resourceVersion\"}] : []) + "
             "[JSONPatch{op: \"replace\", path: \"/metadata/uid\", value: oldObject.metadata.uid}, "
             "JSONPatch{op: \"add\", path: \"/metadata/annotations/b08.example.test~1map\", value: 'stripped'}]")
MAP_STRIP_HARD = ("[JSONPatch{op: \"remove\", path: \"/metadata/resourceVersion\"}, "
                  "JSONPatch{op: \"add\", path: \"/metadata/annotations/b08.example.test~1map\", value: 'hard'}]")
MAP_APPLY = ("Object{metadata: Object.metadata{annotations: {\"b08.example.test/map\": \"apply\"}}}")


def map_policy(name, patch_type, expression, prefixes, reinvocation):
    mutation = {"patchType": patch_type}
    mutation["jsonPatch" if patch_type == "JSONPatch" else "applyConfiguration"] = {"expression": expression}
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy", "metadata": {"name": name},
            "spec": {"matchConstraints": {"resourceRules": [{"apiGroups": ["apps"], "apiVersions": ["v1"],
                                                             "operations": ["UPDATE"], "resources": ["deployments"]}],
                                          "namespaceSelector": NS_SELECTOR},
                     "matchConditions": condition(prefixes), "failurePolicy": "Fail", "reinvocationPolicy": reinvocation,
                     "mutations": [mutation]}}


def map_binding(policy):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicyBinding",
            "metadata": {"name": policy + "-b"},
            "spec": {"policyName": policy, "matchResources": {"namespaceSelector": NS_SELECTOR}}}


def audit_events():
    _, pods, _ = call("GET", "/api/v1/namespaces/kube-system/pods?labelSelector=" + urllib.parse.quote("component=kube-apiserver"))
    pod = pods["items"][0]["metadata"]["name"]
    req = urllib.request.Request(E + f"/api/v1/namespaces/kube-system/pods/{pod}/log")
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode()
    events = {}
    for line in text.splitlines():
        if line.startswith('{"kind":"Event"'):
            ev = json.loads(line)
            events.setdefault(ev["auditID"], []).append(ev)
    return events, len(text)


def summary(ev):
    req, resp = ev.get("requestObject") or {}, ev.get("responseObject") or {}
    return {"level": ev["level"], "stage": ev["stage"], "code": ev.get("responseStatus", {}).get("code"),
            "annotations": ev.get("annotations"),
            "requestObject_rv": (req.get("metadata") or {}).get("resourceVersion"),
            "requestObject_has_marker": any(k.startswith(P + "m") or k.startswith(P + "w") for k in ((req.get("metadata") or {}).get("annotations") or {})),
            "responseObject_markers": {k[len(P):]: v for k, v in ((resp.get("metadata") or {}).get("annotations") or {}).items() if k.startswith(P)},
            "responseObject_rv": (resp.get("metadata") or {}).get("resourceVersion")}


def main():
    ip = host_ip()
    ca = certificates(ip)
    server = ThreadingHTTPServer((ip, 0), Hook)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(os.path.join(WORK, "leaf.crt"), os.path.join(WORK, "leaf.key"))
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"https://{ip}:{server.server_address[1]}"
    out("server", {"url": url, "namespaces": NAMESPACES})
    for ns in NAMESPACES.values():
        out("namespace " + ns, {"code": call("POST", "/api/v1/namespaces", {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": ns}})[0]})

    scenarios = ["m1", "m2", "m3", "m4", "w1", "w2", "w3", "c1", "f1", "x1"]
    stale_kinds = ("m3", "w3", "x1")
    stale = {}
    for ns in NAMESPACES.values():
        for s in scenarios:
            names = [s + "-fresh"] + ([s + "-rv"] if s in stale_kinds else [])
            for name in names:
                sent = create(ns, name)
                if name.endswith("-rv"):
                    advance(ns, name, sent["metadata"]["uid"])
                    stale[(ns, name)] = sent
                settled(ns, name)

    sfx = TS
    objects = [
        ("mutatingwebhookconfigurations", webhook_config("a15x-mark-" + sfx, "/mark", ["w1-", "c1-", "f1-"], "Never", url, ca)),
        ("mutatingwebhookconfigurations", webhook_config("a15x-noop-" + sfx, "/noop", ["w2-"], "Never", url, ca)),
        ("mutatingwebhookconfigurations", webhook_config("a15x-strip-" + sfx, "/strip", ["w3-"], "Never", url, ca)),
    ]
    for policy, ptype, expression, prefixes, reinvocation in [
            ("a15x-map-mark-" + sfx, "JSONPatch", MAP_MARK, ["m1-"], "Never"),
            ("a15x-map-const-" + sfx, "JSONPatch", MAP_CONST, ["m2-"], "Never"),
            ("a15x-map-strip-" + sfx, "JSONPatch", MAP_STRIP, ["m3-"], "Never"),
            ("a15x-map-apply-" + sfx, "ApplyConfiguration", MAP_APPLY, ["m4-"], "Never"),
            ("a15x-map-chain-" + sfx, "JSONPatch", MAP_MARK, ["c1-"], "IfNeeded"),
            ("a15x-map-hard-" + sfx, "JSONPatch", MAP_STRIP_HARD, ["f1-"], "IfNeeded")]:
        objects.append(("mutatingadmissionpolicies", map_policy(policy, ptype, expression, prefixes, reinvocation)))
        objects.append(("mutatingadmissionpolicybindings", map_binding(policy)))
    created = []
    requests = []
    try:
        for resource, body in objects:
            code, obj, _ = call("POST", "/apis/admissionregistration.k8s.io/v1/" + resource, body)
            out("create " + body["metadata"]["name"], {"code": code, "message": obj.get("message")})
            created.append((resource, body["metadata"]["name"]))
        rr = NAMESPACES["rr"]
        for i in range(90):
            _, live, _ = call("GET", dpath(rr, "c1-fresh"))
            code, obj, _ = call("PATCH", apply_path(rr, "c1-fresh", dry=True),
                                deployment(rr, "c1-fresh", NEW, live["metadata"]["resourceVersion"], live["metadata"]["uid"]), APPLY)
            notes = (obj.get("metadata") or {}).get("annotations") or {}
            if code == 200 and notes.get(P + "map") == "after-webhook" and P + "webhook" in notes:
                out("activation", {"attempts": i + 1})
                break
            time.sleep(1)
        else:
            out("activation NOT OBSERVED", {"code": code, "message": obj.get("message"), "annotations": notes})
            return
        time.sleep(3)
        for level, ns in NAMESPACES.items():
            for s in scenarios:
                for name, mode in [(s + "-fresh", "dry"), (s + "-fresh", "real")] + ([(s + "-rv", "stale")] if s in stale_kinds else []):
                    _, live, _ = call("GET", dpath(ns, name))
                    if mode == "stale":
                        sent_rv, sent_uid = stale[(ns, name)]["metadata"]["resourceVersion"], stale[(ns, name)]["metadata"]["uid"]
                    else:
                        sent_rv, sent_uid = live["metadata"]["resourceVersion"], live["metadata"]["uid"]
                    notes = {P + "const": "1"} if s == "m2" else None
                    since = len(CALLS)
                    code, obj, audit_id = call("PATCH", apply_path(ns, name, dry=mode == "dry"),
                                               deployment(ns, name, NEW, sent_rv, sent_uid, notes), APPLY)
                    with LOCK:
                        hooks = [c["hook"] for c in CALLS[since:] if c["name"] == name and c["ns"] == ns]
                    markers = {k[len(P):]: v for k, v in ((obj.get("metadata") or {}).get("annotations") or {}).items() if k.startswith(P)}
                    requests.append({"level": level, "name": name, "mode": mode, "code": code, "auditID": audit_id,
                                     "message": (obj.get("message") or "")[:160], "markers": markers, "hooks": hooks})
                    time.sleep(0.2)
        time.sleep(2)
        events, size = audit_events()
        out("audit log", {"bytes": size, "events": sum(len(v) for v in events.values())})
        for r in requests:
            evs = events.get(r["auditID"], [])
            out(f'{r["level"]} {r["name"]} {r["mode"]}', {**r, "events": [summary(e) for e in evs]})
    finally:
        for resource, name in reversed(created):
            call("DELETE", f"/apis/admissionregistration.k8s.io/v1/{resource}/{name}")
        out("cleanup", {"deleted": len(created)})
        server.shutdown()


main()
