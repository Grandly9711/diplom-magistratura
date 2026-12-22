"""Observe one enrolled Deployment after a local Retain decision using separate role credentials."""
import base64
from datetime import timedelta
import json
from pathlib import Path
import uuid


class RuntimeRole:
    """Own one private directory and process UID inside the disposable runtime."""

    def __init__(self, stand, run, uid, purpose):
        self.stand = stand
        self.run = run
        self.uid = str(uid)
        self.directory = "/tmp/retain-" + purpose
        self.command("mkdir", "-m", "700", self.directory)

    def command(self, *args, **options):
        return self.run(["docker", "exec", "-i", "--user", self.uid + ":" + self.uid, self.stand.name, "env", "-i", *args], **options)

    def write(self, name, data):
        path = self.directory + "/" + name
        self.command("sh", "-ec", 'umask 077; cat > "$1"', "fixture", path, data=data)
        return path

    def json(self, name, value):
        return self.write(name, json.dumps(value).encode())

    def install_tls(self, source, prefix):
        # The certificate issuer can read its originals. Its effective group may
        # hand these three files to just this process. All bytes stay in tmpfs.
        issuer = ["docker", "exec", "--user", "postgres:" + self.uid, self.stand.name]
        staging = self.run([*issuer, "mktemp", "-d", "/tmp/retain-enrollment.XXXXXXXX"]).stdout.decode().strip()
        names = {"CAFile": prefix + "-ca.pem", "CertificateFile": prefix + ".pem", "KeyFile": prefix + ".key"}
        try:
            for field, name in names.items():
                self.run([*issuer, "install", "-m", "0440", "--", source[field], staging + "/" + name])
            self.run([*issuer, "chmod", "0750", staging])
            self.command("sh", "-ec", 'umask 077; for name in "$3" "$4" "$5"; do cat "$1/$name" > "$2/$name"; done',
                         "fixture", staging, self.directory, *names.values())
        finally:
            self.run([*issuer, "rm", "-f", "--", *(staging + "/" + n for n in names.values())])
            self.run([*issuer, "rmdir", "--", staging])
        return source | {field: self.directory + "/" + name for field, name in names.items()}

    def database(self, user):
        source = dict(CAFile="/tmp/identity/ca.pem", CertificateFile="/tmp/identity/" + user + ".pem",
                      KeyFile="/tmp/identity/" + user + ".key", ServerName="db.fixture.test", LeafSPKIDigest=self.stand.server_pin)
        return dict(Address="127.0.0.1", Port=5432, Name="postgres", User=user, TLS=self.install_tls(source, "db"))


def public_key(command, keyfile):
    der = command("openssl", "pkey", "-in", keyfile, "-pubout", "-outform", "DER").stdout
    if len(der) != 44 or der[:12] != bytes.fromhex("302a300506032b6570032100"):
        raise ValueError("expected an Ed25519 public key")
    return der[12:]


def dispatch_once(stand, wire, directory, out, mode, work, args, command, release, target):
    """Send one authorized fixture Create and retain its response and independently enrolled comparison inputs."""
    intake = wire["intake"]
    role = RuntimeRole(stand, intake["run"], 32001, "executor")
    stand.execute("openssl", "genpkey", "-algorithm", "ed25519", "-out", "/tmp/identity/artifact.key")
    public = public_key(stand.execute, "/tmp/identity/artifact.key")
    expected, policy, cfg = wire["executor_inputs"](stand, args, command, release, target, public, role.directory)
    cfg["KubernetesTLS"] = role.install_tls(wire["receive"](stand, directory + "/executor-tls.json"), "api")
    cfg["Database"] = role.database("fixture_executor")
    role.json("policy.json", policy)
    config = role.json("config.json", cfg)

    enrolled = json.loads(stand.sql("""SELECT jsonb_build_object('ResourceID',resource_id,'TargetDigest',target_digest)
        FROM pipeline_core.effects WHERE effect_id=:'eid' AND operation_id=:'op'""", variables=args.items()))
    template = base64.b64decode(release["Template"], validate=True)
    comparison = dict(**enrolled, StoreID=work["StoreID"], OperationID=args["op"], EffectID=args["eid"], AttemptID=args["aid"],
                      TemplateDigest=intake["digest"](template), Template=release["Template"], ExpectedUID="",
                      OwnerAnnotation="example.invalid/owner", OwnerRef="00000000-0000-0000-0000-000000000201")
    intake["require"](comparison["ResourceID"] == work["ResourceID"] and comparison["TemplateDigest"] == work["Operation"]["SpecDigest"],
                      "independent comparison inputs differ from the admitted release")
    wire["save"](out / "observation-expected.json", comparison)
    wire["save"](out / "executor-expected.json", expected)
    process = role.command("/tmp/executor", config, check=False)
    (out / "executor.stderr.txt").write_bytes(process.stderr)
    (out / "executor.stdout.json").write_bytes(process.stdout)
    if not process.stdout:
        raise ValueError("executor produced no receipt: " + process.stderr.decode(errors="replace")[:350])
    result = json.loads(process.stdout)
    want = 201 if mode == "witness-present" else 403
    intake["require"](process.returncode == 0 and result["UseCommitted"] and result["Response"]["StatusCode"] == want,
                      "unexpected executor response or exit: " + str((result, process.returncode)))
    uses = json.loads(stand.sql(wire["dispatch"]["USE_EVENTS"], variables=args.items()))
    intake["require"]([(u["state"], u["invocation_id"]) for u in uses] ==
                      [("unused", None), ("use_authorized", expected["InvocationID"])], "expected one committed invocation")
    wire["save"](out / "executor-use.json", uses)
    version = stand.sql("SELECT pipeline_api.step_admitted_attempt(:'aid',2,'verifying')", "fixture_worker", variables=args.items())
    intake["require"](version == "3", "response did not reach verification")
    wire["save"](out / "dispatch-result.json", dict(exit_code=process.returncode, http_status=want, attempt_version=int(version)))
    return comparison


def observe(stand, wire, directory, out, mode, args, target, comparison):
    """Enroll a fresh public trust bundle, sign one named GET and verify the saved bytes in a separate process."""
    intake = wire["intake"]
    require, digest, b64 = (intake[key] for key in ("require", "digest", "b64"))
    witness = RuntimeRole(stand, intake["run"], 32002, "witness")
    checker = RuntimeRole(stand, intake["run"], 32003, "checker")
    signer = witness.directory + "/signing.key"
    witness.command("openssl", "genpkey", "-algorithm", "ed25519", "-out", signer)
    public = public_key(witness.command, signer)
    root_key = "/tmp/identity/obs-root.key"
    stand.execute("openssl", "genpkey", "-algorithm", "ed25519", "-out", root_key)
    root_public = stand.execute("openssl", "pkey", "-in", root_key, "-pubout").stdout
    key = str(uuid.uuid4())
    now = stand.now
    trust_type = "application/vnd.aprime.witness-trust.v1+json"
    doc = dict(version="aprime-witness-trust/v1", keyId=key, purpose="observation_witness", publicKey=b64(public),
               epoch=1, notBefore=intake["stamp"](now-timedelta(minutes=5)), notAfter=intake["stamp"](now+timedelta(hours=1)))
    # The signed v1 profile serializes the fields in TrustDocument declaration order.
    payload = json.dumps(doc, separators=(",", ":")).encode()
    frame = b" ".join((b"DSSEv1", str(len(trust_type)).encode(), trust_type.encode(), str(len(payload)).encode(), payload))
    stand.execute("sh", "-ec", "umask 077; cat > /tmp/identity/trust.pae", data=frame)
    signature = stand.execute("openssl", "pkeyutl", "-sign", "-rawin", "-inkey", root_key, "-in", "/tmp/identity/trust.pae").stdout
    trust = intake["encode"](dict(payloadType=trust_type, payload=b64(payload), signatures=[dict(keyid="operator", sig=b64(signature))]))
    (out / "observation-root.pem").write_bytes(root_public)
    (out / "observation-trust.json").write_bytes(trust)
    stand.sql((Path(__file__).resolve().parent / "testdata/retain-witness.sql").read_text(),
              variables=dict(scope=intake["SCOPE"], key=key, material=digest(public), bundle=digest(trust)).items())
    scope = dict(StoreID=comparison["StoreID"], ClusterID=args["cluster"], Namespace=target["namespace"], Deployment=target["name"],
                 Container="app", EndpointDigest=target["endpoint_digest"], LeafSPKIDigest=target["server_spki"])
    for role, purpose in ((witness, "witness"), (checker, "controller")):
        cfg = dict(Purpose=purpose, Scope=scope, TrustFile=role.write("trust.json", trust), TrustDigest=digest(trust),
                   RootPublicKey=role.write("root.pem", root_public), Database=role.database("fixture_obs_" + purpose))
        if purpose == "witness":
            tls = role.install_tls(wire["receive"](stand, directory + "/witness-tls.json"), "api")
            cfg.update(WitnessPrivateKey=signer, Kubernetes=dict(Endpoint=target["endpoint"], TLS=tls))
        role.json("config.json", cfg)
    for path in (signer, witness.directory + "/api.key", "/tmp/retain-executor/api.key", "/tmp/identity/obs-root.key"):
        checker.command("test", "!", "-r", path)
    witness.command("test", "!", "-r", checker.directory + "/db.key")
    request = str(uuid.uuid4())
    params = dict(request=request, attempt=comparison["AttemptID"], resource=comparison["ResourceID"])
    def controller(sql):
        return stand.sql(sql, "fixture_obs_controller", variables=params.items(), client_cert=True)
    nonce = controller("SELECT nonce FROM pipeline_api.issue_observation_request(:'request',:'attempt',:'resource','deployment-read-v1','aprime-observation/v1',60000)")
    receipt = json.loads(witness.command("/tmp/aprime-witness-capture", witness.directory + "/config.json", request).stdout)
    config = checker.directory + "/config.json"
    check = json.loads(checker.command("/tmp/aprime-observation-check", "--config", config, "--verification", receipt["VerificationID"]).stdout)
    current = json.loads(controller("SELECT pipeline_api.read_current_observation(:'attempt')"))
    checked = json.loads(checker.command("/tmp/aprime-observation-inspect", config, checker.json("expected.json", comparison)).stdout)
    for name, value in (("witness-receipt", receipt), ("signature-check", check), ("current-observation", current),
                        ("observation-match", checked), ("observation-request", dict(params, nonce=nonce, scope=scope))):
        wire["save"](out / (name + ".json"), value)
    want = ("fields_match", "unbound") if mode == "witness-present" else ("currently_absent", "absent")
    require(check["signatureStatus"] == "valid" and (checked["DesiredState"], checked["Incarnation"]) == want and
            checked["EffectHistory"] == "unknown" and checked["VerificationID"] == receipt["VerificationID"] and
            checked["RequestID"] == request, "signed current observation differs from the admitted comparison")
