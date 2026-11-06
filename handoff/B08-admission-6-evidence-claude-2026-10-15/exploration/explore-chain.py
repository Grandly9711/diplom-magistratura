"""Slice 6 exploration: order of several mutators and reinvocation (not acceptance evidence).

One HTTPS webhook server in this process (host address in the kind docker
network, throwaway openssl CA) serves several MutatingWebhookConfigurations,
the behaviour chosen by URL path; MutatingAdmissionPolicies run beside them.
Scenarios are separated by the Deployment name prefix in matchConditions, so
every admission object is installed once, after all fixtures exist:

  s1  MAP mark (Never)    + webhook mark (Never)      order of MAP and webhook
  s2  MAP mark (IfNeeded) + webhook mark (Never)      MAP reinvoked after webhook?
  s3  MAP mark (Never)    + webhook mark (IfNeeded)   webhook reinvoked after MAP?
  s4  webhook A (IfNeeded, config aa-) + webhook B (Never, config bb-)
  s5  MAP strip (IfNeeded, unconditional remove RV) + webhook mark (Never)
  s6  MAP strip (Never)   + webhook mark (IfNeeded)
  s7  webhook strip (IfNeeded, conditional remove) + MAP mark (Never)

MAP mark writes .../map = after-webhook or before-webhook, by whether the
webhook marker is already in the object. Each case: a fresh SSA Update (and
its dry-run copy first), and for s5-s7 also a stale-RV SSA Update.
Usage (repository root): python3 -I -B explore-chain.py ENDPOINT WORKDIR
Run 1 (explore-chain-run1.py) did not see activation and printed no annotations;
run 2 prints them, the s1 webhook calls and the status of each admission object.
Run 2 showed the cause: the request path carries ?timeout=5s, so no mode matched
and the server patched nothing; run 3 drops the query.
"""
import base64, ipaddress, json, os, ssl, subprocess, sys, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E, WORK = sys.argv[1], sys.argv[2]
NS = "a14x-" + str(int(time.time()))
P = "b08.example.test/"
APPLY, JSONP = "application/apply-patch+yaml", "application/json-patch+json"
OLD, NEW = "example.invalid/b08@sha256:" + "a" * 64, "example.invalid/b08@sha256:" + "b" * 64
CALLS, LOCK = [], threading.Lock()


def call(method, path, body=None, ctype="application/json"):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(E + path, data=data, method=method, headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def out(label, value):
    print(label + ": " + json.dumps(value, sort_keys=True), flush=True)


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


def dpath(name):
    return f"/apis/apps/v1/namespaces/{NS}/deployments/{name}"


def apply_path(name, dry=False):
    return dpath(name) + "?fieldManager=a-prime-executor&force=false" + ("&dryRun=All" if dry else "")


def settled(name):
    for _ in range(120):
        code, obj = call("GET", dpath(name))
        meta, status = obj.get("metadata", {}), obj.get("status", {})
        if code == 200 and (meta.get("annotations") or {}).get("deployment.kubernetes.io/revision") \
                and status.get("observedGeneration") == meta.get("generation"):
            return obj
        time.sleep(0.5)
    raise SystemExit("not settled: " + name)


def create(name):
    code, obj = call("PATCH", apply_path(name), deployment(name, OLD), APPLY)
    if code not in (200, 201):
        raise SystemExit(f"create {name}: HTTP {code} {obj.get('message')}")
    return settled(name)


def advance(name, uid):
    code, _ = call("PATCH", dpath(name), [{"op": "test", "path": "/metadata/uid", "value": uid},
                   {"op": "add", "path": "/metadata/annotations/b08.example.test~1advance", "value": "1"}], JSONP)
    if code != 200:
        raise SystemExit(f"advance {name}: HTTP {code}")


def host_ip():
    _, nodes = call("GET", "/api/v1/nodes")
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
        "-keyout", "ca.key", "-out", "ca.crt", "-days", "1", "-subj", "/CN=a14-explore-ca")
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
        notes = meta.get("annotations") or {}
        kind = self.path.split("?")[0].strip("/")  # the API server appends ?timeout=5s
        ops = []
        if kind == "strip":
            if "resourceVersion" in meta:
                ops.append({"op": "remove", "path": "/metadata/resourceVersion"})
            ops.append({"op": "replace", "path": "/metadata/uid", "value": old.get("metadata", {}).get("uid")})
            ops.append(annotation_op(meta, P + "webhook", "stripped"))
        elif kind == "mark":
            ops.append(annotation_op(meta, P + "webhook", "1"))
        elif kind in ("markA", "markB"):
            ops.append(annotation_op(meta, P + ("wa" if kind == "markA" else "wb"), "1"))
        with LOCK:
            CALLS.append({"hook": kind, "name": meta.get("name"), "dryRun": bool(req.get("dryRun")),
                          "saw_map": notes.get(P + "map"), "saw_webhook": notes.get(P + "webhook"),
                          "saw_wa": notes.get(P + "wa"), "saw_wb": notes.get(P + "wb"),
                          "rv_present": "resourceVersion" in meta, "sent_rv": meta.get("resourceVersion"),
                          "old_rv": old.get("metadata", {}).get("resourceVersion")})
        response = {"uid": req["uid"], "allowed": True, "patchType": "JSONPatch",
                    "patch": base64.b64encode(json.dumps(ops).encode()).decode()}
        body = json.dumps({"apiVersion": "admission.k8s.io/v1", "kind": "AdmissionReview", "response": response}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def condition(prefixes):
    names = " || ".join(f"object.metadata.name.startsWith('{p}')" for p in prefixes)
    return [{"name": "probe-only", "expression": f"({names}) && !request.userInfo.username.startsWith('system:')"}]


def webhook_config(name, path, prefixes, reinvocation, url, ca):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingWebhookConfiguration", "metadata": {"name": name},
            "webhooks": [{"name": name + ".b08.example.test", "clientConfig": {"url": url + path, "caBundle": base64.b64encode(ca).decode()},
                          "rules": [{"apiGroups": ["apps"], "apiVersions": ["v1"], "operations": ["UPDATE"],
                                     "resources": ["deployments"], "scope": "Namespaced"}],
                          "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": NS}},
                          "matchConditions": condition(prefixes), "failurePolicy": "Fail", "matchPolicy": "Equivalent",
                          "sideEffects": "None", "admissionReviewVersions": ["v1"], "timeoutSeconds": 5,
                          "reinvocationPolicy": reinvocation}]}


MAP_MARK = ("[JSONPatch{op: \"add\", path: \"/metadata/annotations/b08.example.test~1map\", value: "
            "(has(object.metadata.annotations) && ('b08.example.test/webhook' in object.metadata.annotations) "
            "? 'after-webhook' : 'before-webhook')}]")
MAP_STRIP = ("[JSONPatch{op: \"remove\", path: \"/metadata/resourceVersion\"}, "
             "JSONPatch{op: \"replace\", path: \"/metadata/uid\", value: oldObject.metadata.uid}, "
             "JSONPatch{op: \"add\", path: \"/metadata/annotations/b08.example.test~1map\", value: 'stripped'}]")


def map_policy(name, expression, prefixes, reinvocation):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy", "metadata": {"name": name},
            "spec": {"matchConstraints": {"resourceRules": [{"apiGroups": ["apps"], "apiVersions": ["v1"],
                                                             "operations": ["UPDATE"], "resources": ["deployments"]}],
                                          "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": NS}}},
                     "matchConditions": condition(prefixes), "failurePolicy": "Fail", "reinvocationPolicy": reinvocation,
                     "mutations": [{"patchType": "JSONPatch", "jsonPatch": {"expression": expression}}]}}


def map_binding(policy):
    return {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicyBinding",
            "metadata": {"name": policy + "-b"},
            "spec": {"policyName": policy, "matchResources": {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": NS}}}}}


def main():
    ip = host_ip()
    ca = certificates(ip)
    server = ThreadingHTTPServer((ip, 0), Hook)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(os.path.join(WORK, "leaf.crt"), os.path.join(WORK, "leaf.key"))
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"https://{ip}:{server.server_address[1]}"
    out("server", {"url": url, "namespace": NS})
    out("namespace", {"code": call("POST", "/api/v1/namespaces", {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NS}})[0]})

    names = [f"s{i}-fresh" for i in range(1, 8)] + [f"s{i}-rv" for i in (5, 6, 7)]
    stale = {}
    for name in names:
        sent = create(name)
        if name.endswith("-rv"):
            advance(name, sent["metadata"]["uid"])
            stale[name] = sent
        settled(name)

    sfx = NS.split("-")[1]
    objects = [
        ("mutatingwebhookconfigurations", webhook_config("a14x-mark-never-" + sfx, "/mark", ["s1-", "s2-", "s5-"], "Never", url, ca)),
        ("mutatingwebhookconfigurations", webhook_config("a14x-mark-ifneeded-" + sfx, "/mark", ["s3-", "s6-"], "IfNeeded", url, ca)),
        ("mutatingwebhookconfigurations", webhook_config("aa-a14x-" + sfx, "/markA", ["s4-"], "IfNeeded", url, ca)),
        ("mutatingwebhookconfigurations", webhook_config("bb-a14x-" + sfx, "/markB", ["s4-"], "Never", url, ca)),
        ("mutatingwebhookconfigurations", webhook_config("a14x-strip-ifneeded-" + sfx, "/strip", ["s7-"], "IfNeeded", url, ca)),
    ]
    for policy, expression, prefixes, reinvocation in [
            ("a14x-map-mark-never-" + sfx, MAP_MARK, ["s1-", "s3-", "s7-"], "Never"),
            ("a14x-map-mark-ifneeded-" + sfx, MAP_MARK, ["s2-"], "IfNeeded"),
            ("a14x-map-strip-ifneeded-" + sfx, MAP_STRIP, ["s5-"], "IfNeeded"),
            ("a14x-map-strip-never-" + sfx, MAP_STRIP, ["s6-"], "Never")]:
        objects.append(("mutatingadmissionpolicies", map_policy(policy, expression, prefixes, reinvocation)))
        objects.append(("mutatingadmissionpolicybindings", map_binding(policy)))
    created = []
    try:
        for resource, body in objects:
            code, obj = call("POST", "/apis/admissionregistration.k8s.io/v1/" + resource, body)
            out("create " + body["metadata"]["name"], {"code": code, "message": obj.get("message")})
            created.append((resource, body["metadata"]["name"]))
        # Activation: wait until a dry-run of s1-fresh carries both markers.
        for i in range(90):
            _, live = call("GET", dpath("s1-fresh"))
            code, obj = call("PATCH", apply_path("s1-fresh", dry=True),
                             deployment("s1-fresh", NEW, live["metadata"]["resourceVersion"], live["metadata"]["uid"]), APPLY)
            notes = (obj.get("metadata") or {}).get("annotations") or {}
            if code == 200 and P + "map" in notes and P + "webhook" in notes:
                out("activation", {"attempts": i + 1, "map": notes.get(P + "map")})
                break
            time.sleep(1)
        else:
            with LOCK:
                seen = [c for c in CALLS if c["name"] == "s1-fresh"]
            out("activation NOT OBSERVED", {"code": code, "message": obj.get("message"), "annotations": notes,
                                            "webhook_calls": seen[-3:], "calls_total": len(CALLS)})
            for resource, name in created:
                code, obj = call("GET", f"/apis/admissionregistration.k8s.io/v1/{resource}/{name}")
                out("status " + name, {"code": code, "status": obj.get("status")})
            return
        time.sleep(3)
        for name in names:
            _, live = call("GET", dpath(name))
            if name.endswith("-rv"):
                sent_rv, sent_uid = stale[name]["metadata"]["resourceVersion"], stale[name]["metadata"]["uid"]
            else:
                sent_rv, sent_uid = live["metadata"]["resourceVersion"], live["metadata"]["uid"]
            body = deployment(name, NEW, sent_rv, sent_uid)
            results = {}
            for mode in (["dry", "real"] if name.endswith("-fresh") else ["real"]):
                since = len(CALLS)
                code, obj = call("PATCH", apply_path(name, dry=mode == "dry"), body, APPLY)
                notes = (obj.get("metadata") or {}).get("annotations") or {}
                with LOCK:
                    calls = [c for c in CALLS[since:] if c["name"] == name]
                results[mode] = {"code": code, "reason": obj.get("reason"), "message": (obj.get("message") or "")[:220],
                                 "map": notes.get(P + "map"), "webhook": notes.get(P + "webhook"),
                                 "wa": notes.get(P + "wa"), "wb": notes.get(P + "wb"), "calls": calls}
            time.sleep(0.5)
            _, after = call("GET", dpath(name))
            notes = after.get("metadata", {}).get("annotations") or {}
            out(name, {"sent_rv": sent_rv, "current_rv": live["metadata"]["resourceVersion"], **results,
                       "stored_image": after["spec"]["template"]["spec"]["containers"][0]["image"][-8:],
                       "stored": {k[len(P):]: v for k, v in notes.items() if k.startswith(P)}})
    finally:
        for resource, name in reversed(created):
            call("DELETE", f"/apis/admissionregistration.k8s.io/v1/{resource}/{name}")
        out("cleanup", {"deleted": len(created), "namespace": call("DELETE", "/api/v1/namespaces/" + NS)[0]})
        server.shutdown()


main()
