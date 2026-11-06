"""A-13 exploration against a disposable kind stand (not acceptance evidence).

A mutating webhook served by this process (HTTPS on the host address in the
stand's docker network, throwaway openssl CA) answers Deployment UPDATEs of
non-system users with a JSON Patch built from request.oldObject. The mode is
chosen by the Deployment name prefix:

  w-marker-*  add a marker annotation only
  w-norv-*    remove metadata.resourceVersion + marker
  w-uid-*     replace metadata.uid with oldObject.metadata.uid + marker
  w-both-*    both + marker
  c-*         not matched (control)

Every fixture and third-party write happens before the webhook is installed.
Usage (repository root):

  python3 -I -B explore-webhook.py ENDPOINT WORKDIR

WORKDIR must not exist; certificates and keys stay there, not in evidence.
Run 1 (explore-webhook-run1.py) used a pause image that starts on kind; its
status writes made the recorded fresh RV stale before activation (409). Run 2
uses the unpullable images of the Go probes and re-reads fresh UID/RV right
before each request; stale values are still the ones recorded before.
"""
import base64, json, os, ssl, subprocess, sys, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E, WORK = sys.argv[1], sys.argv[2]
NS = "a13x-" + str(int(time.time()))
MARK_KEY = "b08.example.test/webhook"
APPLY = "application/apply-patch+yaml"
JSONP = "application/json-patch+json"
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


def brief(res):
    code, obj = res
    meta = obj.get("metadata", {})
    return {"code": code, "kind": obj.get("kind"), "reason": obj.get("reason"), "message": obj.get("message"),
            "causes": (obj.get("details") or {}).get("causes"), "uid": meta.get("uid"),
            "rv": meta.get("resourceVersion"), "marker": (meta.get("annotations") or {}).get(MARK_KEY)}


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
    code, obj = call("PATCH", dpath(name), [{"op": "test", "path": "/metadata/uid", "value": uid},
                     {"op": "add", "path": "/metadata/annotations/b08.example.test~1advance", "value": "1"}], JSONP)
    if code != 200:
        raise SystemExit(f"advance {name}: HTTP {code}")


def host_ip():
    _, nodes = call("GET", "/api/v1/nodes")
    node_ips = [a["address"] for n in nodes["items"] for a in n["status"]["addresses"] if a["type"] == "InternalIP"]
    import ipaddress
    lines = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, check=True).stdout
    for line in lines.splitlines():
        cidr = line.split()[3]
        iface = ipaddress.ip_interface(cidr)
        for ip in node_ips:
            if ipaddress.ip_address(ip) in iface.network and str(iface.ip) != ip:
                return str(iface.ip), node_ips
    raise SystemExit(f"NOT EXERCISED: no host address next to {node_ips}")


def certificates(ip):
    os.makedirs(WORK)
    run = lambda *a: subprocess.run(a, cwd=WORK, check=True, capture_output=True)
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
        "-keyout", "ca.key", "-out", "ca.crt", "-days", "1", "-subj", "/CN=a13-explore-ca")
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
        obj, old = req.get("object") or {}, req.get("oldObject") or {}
        name = obj.get("metadata", {}).get("name", "")
        meta = obj.get("metadata", {})
        ops = []
        mode = name.split("-")[1] if name.startswith("w-") else "none"
        if mode in ("norv", "both") and "resourceVersion" in meta:
            ops.append({"op": "remove", "path": "/metadata/resourceVersion"})
        if mode in ("uid", "both"):
            ops.append({"op": "replace", "path": "/metadata/uid", "value": old.get("metadata", {}).get("uid")})
        if mode != "none":
            if meta.get("annotations") is None:
                ops.append({"op": "add", "path": "/metadata/annotations", "value": {MARK_KEY: "1"}})
            else:
                ops.append({"op": "add", "path": "/metadata/annotations/" + MARK_KEY.replace("/", "~1"), "value": "1"})
        with LOCK:
            CALLS.append({"name": name, "dryRun": bool(req.get("dryRun")), "operation": req.get("operation"),
                          "user": req.get("userInfo", {}).get("username"),
                          "sent_uid": meta.get("uid"), "sent_rv": meta.get("resourceVersion"),
                          "old_uid": old.get("metadata", {}).get("uid"), "old_rv": old.get("metadata", {}).get("resourceVersion"),
                          "options": (req.get("options") or {}).get("kind"), "ops": [o["op"] + " " + o["path"] for o in ops]})
        response = {"uid": req["uid"], "allowed": True}
        if ops:
            response["patchType"] = "JSONPatch"
            response["patch"] = base64.b64encode(json.dumps(ops).encode()).decode()
        body = json.dumps({"apiVersion": "admission.k8s.io/v1", "kind": "AdmissionReview", "response": response}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def calls_for(name, since):
    with LOCK:
        return [c for c in CALLS[since:] if c["name"] == name]


def main():
    ip, node_ips = host_ip()
    ca = certificates(ip)
    server = ThreadingHTTPServer((ip, 0), Hook)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(os.path.join(WORK, "leaf.crt"), os.path.join(WORK, "leaf.key"))
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"https://{ip}:{server.server_address[1]}/a13"
    out("server", {"url": url, "node_ips": node_ips, "namespace": NS})

    out("namespace", brief(call("POST", "/api/v1/namespaces", {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NS}})))
    fixtures = {}
    for mode in ["marker", "norv", "uid", "both"]:
        for case in ["rv", "uid", "rec", "json", "fresh"]:
            name = f"w-{mode}-{case}"
            sent = create(name)
            if case in ("rv", "json"):
                advance(name, sent["metadata"]["uid"])
            if case == "rec":
                code, _ = call("DELETE", dpath(name), {"kind": "DeleteOptions", "apiVersion": "v1",
                               "preconditions": {"uid": sent["metadata"]["uid"]}})
                for _ in range(120):
                    if call("GET", dpath(name))[0] == 404:
                        break
                    time.sleep(0.5)
                create(name)
            current = settled(name)
            if case == "uid":
                sent = json.loads(json.dumps(current))
                sent["metadata"]["uid"] = "00000000-0000-4000-8000-000000000001"
            if case == "fresh":
                sent = current
            fixtures[name] = (sent, current)
    for case in ["rv", "uid", "rec", "json"]:
        name = f"c-{case}"
        sent = create(name)
        if case in ("rv", "json"):
            advance(name, sent["metadata"]["uid"])
        if case == "rec":
            call("DELETE", dpath(name), {"kind": "DeleteOptions", "apiVersion": "v1", "preconditions": {"uid": sent["metadata"]["uid"]}})
            for _ in range(120):
                if call("GET", dpath(name))[0] == 404:
                    break
                time.sleep(0.5)
            create(name)
        current = settled(name)
        if case == "uid":
            sent = json.loads(json.dumps(current))
            sent["metadata"]["uid"] = "00000000-0000-4000-8000-000000000001"
        fixtures[name] = (sent, current)

    config = "a13x-" + NS
    hook = {"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingWebhookConfiguration",
            "metadata": {"name": config},
            "webhooks": [{"name": "a13.b08.example.test", "clientConfig": {"url": url, "caBundle": base64.b64encode(ca).decode()},
                          "rules": [{"apiGroups": ["apps"], "apiVersions": ["v1"], "operations": ["UPDATE"],
                                     "resources": ["deployments"], "scope": "Namespaced"}],
                          "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": NS}},
                          "matchConditions": [{"name": "probe-only", "expression":
                                               "object.metadata.name.startsWith('w-') && !request.userInfo.username.startsWith('system:')"}],
                          "failurePolicy": "Fail", "matchPolicy": "Equivalent", "sideEffects": "None",
                          "admissionReviewVersions": ["v1"], "timeoutSeconds": 5, "reinvocationPolicy": "Never"}]}
    out("webhook config", brief(call("POST", "/apis/admissionregistration.k8s.io/v1/mutatingwebhookconfigurations", hook)))
    try:
        for i in range(60):
            _, live = call("GET", dpath("w-marker-fresh"))
            body = deployment("w-marker-fresh", NEW, live["metadata"]["resourceVersion"], live["metadata"]["uid"])
            res = call("PATCH", apply_path("w-marker-fresh", dry=True), body, APPLY)
            if res[0] == 200 and (res[1]["metadata"].get("annotations") or {}).get(MARK_KEY):
                out("activation", {"attempts": i + 1, **brief(res)})
                break
            time.sleep(1)
        else:
            out("activation NOT OBSERVED", brief(res))
            return
        for name in sorted(fixtures):
            sent, _ = fixtures[name]
            case = name.split("-")[-1]
            _, current = call("GET", dpath(name))
            if case in ("uid", "fresh"):
                sent = json.loads(json.dumps(current))
                if case == "uid":
                    sent["metadata"]["uid"] = "00000000-0000-4000-8000-000000000001"
            since = len(CALLS)
            if case == "json":
                r = call("PATCH", dpath(name), [
                    {"op": "test", "path": "/metadata/uid", "value": sent["metadata"]["uid"]},
                    {"op": "test", "path": "/metadata/resourceVersion", "value": sent["metadata"]["resourceVersion"]},
                    {"op": "replace", "path": "/spec/template/spec/containers/0/image", "value": NEW}], JSONP)
            else:
                r = call("PATCH", apply_path(name), deployment(name, NEW, sent["metadata"]["resourceVersion"], sent["metadata"]["uid"]), APPLY)
            time.sleep(0.5)
            _, after = call("GET", dpath(name))
            am = after.get("metadata", {})
            out(name, {"response": brief(r), "sent_uid": sent["metadata"]["uid"], "sent_rv": sent["metadata"]["resourceVersion"],
                       "current_uid": current["metadata"]["uid"], "current_rv": current["metadata"]["resourceVersion"],
                       "stored_uid": am.get("uid"), "stored_rv": am.get("resourceVersion"),
                       "stored_image": after["spec"]["template"]["spec"]["containers"][0]["image"],
                       "stored_marker": (am.get("annotations") or {}).get(MARK_KEY),
                       "webhook_calls": calls_for(name, since)})
    finally:
        out("delete webhook config", brief(call("DELETE", "/apis/admissionregistration.k8s.io/v1/mutatingwebhookconfigurations/" + config)))
        out("delete namespace", brief(call("DELETE", "/api/v1/namespaces/" + NS)))
        server.shutdown()


main()
