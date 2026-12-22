"""Coordinate two real Retain commands on the same disposable API and PostgreSQL primary."""
from contextlib import contextmanager
import json
import select
import subprocess
import time


def enroll_slow(stand, plan, directory, intake):
    """Bind a second certificate login to the same plan. Private profile bytes stay in the stand."""
    stand.sql("""BEGIN;
        CREATE ROLE fixture_retain_slow LOGIN;
        GRANT pipeline_secureworkload_finalizer TO fixture_retain_slow;
        INSERT INTO pipeline_admission.secureworkload_retain_principals(login,role_oid,plan_id,api_group)
        SELECT rolname,oid,:'plan','aprime.example.test' FROM pg_roles WHERE rolname='fixture_retain_slow';
        COMMIT""", variables=[("plan",plan)])
    profile = json.loads(stand.execute("cat",directory+"/retain-db.json").stdout)
    user = "fixture_retain_slow"
    profile["DatabaseUser"] = user
    cert = f"/tmp/identity/{user}.pem"
    profile["Database"]["TLS"].update(CertificateFile=cert, KeyFile=f"/tmp/identity/{user}.key")
    der = stand.execute("openssl","x509","-in",cert,"-outform","DER").stdout
    profile["Database"]["CredentialDigest"] = intake["digest"](der)
    stand.execute("sh","-ec",'umask 077; cat > "$1"',"profile",directory+"/retain-slow-db.json",data=intake["encode"](profile))


@contextmanager
def pause_slow_login(stand):
    """Hold only the slow login's registry row. A disconnect rolls the barrier back."""
    cmd = ["docker","exec","-i",stand.name,"psql","-XqAt","-h","/tmp","-U","postgres","-d","postgres","-v","ON_ERROR_STOP=1"]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as session:
        try:
            session.stdin.write("BEGIN; SET LOCAL idle_in_transaction_session_timeout='20s';\n"
                                "SELECT pg_backend_pid() FROM pipeline_admission.secureworkload_retain_principals "
                                "WHERE login='fixture_retain_slow' FOR UPDATE;\n")
            session.stdin.flush()
            if not select.select([session.stdout],[],[],5)[0]:
                raise TimeoutError("could not lock slow database login")
            pid = int(session.stdout.readline())
            yield pid
        finally:
            session.stdin.close()
            session.wait(timeout=6)


def waiter(stand, holder, wait=True):
    query = """SELECT jsonb_build_object('db_at',clock_timestamp(),'holder',:holder,'pid',a.pid,'query_start',a.query_start,
        'login',a.usename,'tls',ssl.version,'client_dn',ssl.client_dn,'query',a.query)
        FROM pg_stat_activity a JOIN pg_stat_ssl ssl USING(pid) WHERE :holder=ANY(pg_blocking_pids(a.pid))
        AND a.usename='fixture_retain_slow' AND a.wait_event_type='Lock'
        AND a.query LIKE '%manage_secureworkload_finalizer%'"""
    until = time.monotonic()+7
    while True:
        raw = stand.sql(query,variables=[("holder",str(holder))])
        if raw:
            return json.loads(raw)
        if not wait or time.monotonic() >= until:
            raise RuntimeError("the original mTLS decision is no longer waiting on the selected login")
        time.sleep(.05)


def coordinate(stand, mode, wait, signal, sample, out, save):
    release = mode.startswith("replicas-release")
    with pause_slow_login(stand) as holder:
        signal("start-slow")
        first = waiter(stand, holder)
        signal("start-fast")
        sample("pinned", "pinned")
        if release:
            signal("delete")
            wait("denied.ready")
            sample("withheld", "releasing")
        last = waiter(stand, holder, wait=False)
        if (first["pid"],first["query_start"]) != (last["pid"],last["query_start"]):
            raise RuntimeError("slow decision timed out or was replaced")
    save(out/"sql-wait.json", [first,last])
    signal("unlocked")
    wait("stale.ready")
    sample("after_stale", "releasing" if release else "pinned")
    signal("continue")
    wait("replicas.ready")
    sample("final", "released")
