"""Measure the two Retain workers at their shared PostgreSQL login on the disposable primary."""
from datetime import datetime, timedelta, timezone
import json
import re
import time


LOGIN = "fixture_retain"
APP = "aprime-secureworkload-retain/v1"
PREFIX = "retain-sample|%n|%c|%l|%u|%a|"
OPTIONS = "authentication,authorization,setup_durations"
QUERY = "SELECT pipeline_api.manage_secureworkload_finalizer($1::uuid,$2::uuid,$3::text,$4::jsonb,$5::jsonb)"
MS = r"(\d+\.\d{3})"
READY = re.compile(r"connection ready: setup total=" + MS + r" ms, fork=" + MS + r" ms, authentication=" + MS + r" ms")
EXECUTE = re.compile(r"duration: " + MS + r" ms\s+execute [^:]+: " + re.escape(QUERY))
PARSE_OR_BIND = re.compile(r"duration: " + MS + r" ms\s+(?:parse|bind) [^:]+: " + re.escape(QUERY))
AUTHORIZED = f"connection authorized: user={LOGIN} database=postgres application_name={APP} SSL enabled (protocol=TLSv1.3,"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def marker(stand, plan, edge):
    # The server writes the already registered plan and its own clock into the same log as the sessions.
    stand.sql(f"SELECT set_config('application_name', :'tag', false);\nDO $$ BEGIN RAISE LOG 'Retain window {edge}'; END $$;",
              variables=[("tag", "retain-window/" + plan)])


def function_stats(stand, plan):
    """Read the primary's cumulative count for the exact enrolled function, independently of statement logging."""
    query = """SELECT jsonb_build_object('plan_id', p.plan_id, 'db_at', clock_timestamp(),
        'primary', (pg_control_system()).system_identifier::text,
        'stats_reset', (SELECT stats_reset FROM pg_stat_database WHERE datname=current_database()),
        'calls', coalesce((SELECT calls FROM pg_stat_user_functions WHERE
            funcid='pipeline_api.manage_secureworkload_finalizer(uuid,uuid,text,jsonb,jsonb)'::regprocedure), 0))
        FROM pipeline_admission.plans p WHERE p.plan_id=:'plan'"""
    return json.loads(stand.sql(query, variables=[("plan", plan)]))


def begin(stand, plan):
    """Enable native session timings before either worker starts. Limit statement logging to the fixture login."""
    stand.sql(f"""ALTER SYSTEM SET log_line_prefix='{PREFIX}';
        ALTER SYSTEM SET log_connections='{OPTIONS}';
        ALTER SYSTEM SET log_disconnections=on;
        ALTER ROLE fixture_retain SET log_min_duration_statement=0;
        ALTER ROLE fixture_retain SET log_parameter_max_length=0;
        ALTER ROLE fixture_retain SET track_functions='pl';
        SELECT pg_reload_conf();""")
    applied = """SELECT current_setting('log_line_prefix') = :'prefix'
        AND replace(current_setting('log_connections'), ' ', '') = :'options'
        AND current_setting('log_disconnections') = 'on'"""
    deadline = time.monotonic() + 5
    while stand.sql(applied, variables=[("prefix", PREFIX), ("options", OPTIONS)]) != "t":
        require(time.monotonic() < deadline, "session log configuration did not take effect on the primary")
        time.sleep(0.05)
    before = function_stats(stand, plan)
    marker(stand, plan, "begin")
    return before


def save_log(stand, plan, path):
    """Keep the primary's original LOG lines for the observed workers and their two plan markers."""
    marker(stand, plan, "end")
    log = stand.execute("grep", "-F", "retain-sample|", "/tmp/postgres.log").stdout.decode()
    records = [line.split("|", 6) for line in log.splitlines() if line.startswith("retain-sample|")]
    records = [fields for fields in records if len(fields) == 7 and fields[6].startswith("LOG:  ")]
    sessions = {sid for _, _, sid, _, user, app, msg in records if user == LOGIN and
                (app == APP or msg.startswith("LOG:  " + AUTHORIZED))}
    selected = [fields for fields in records if fields[2] in sessions or
                (fields[4:6] == ["postgres", "retain-window/" + plan] and fields[6].startswith("LOG:  Retain window "))]
    path.write_text("".join("|".join(fields) + "\n" for fields in selected), encoding="utf-8")
    return function_stats(stand, plan)


def thousandths(value):
    """PostgreSQL prints fractional seconds and milliseconds with exactly three decimal places here."""
    require(re.fullmatch(MS, value), "invalid PostgreSQL timestamp or duration")
    return int(value.replace(".", ""))


def distribution(values):
    """Return observed sample sizes and nearest-rank percentiles in microseconds."""
    ordered = sorted(values)
    require(ordered, "no PostgreSQL timings")
    return {"count": len(ordered), **{f"p{p}": ordered[(p * len(ordered) + 99) // 100 - 1] for p in (50, 95, 99)}}


def counter_delta(snapshots, plan, begin_ms, end_ms):
    """Bracket the log with observations of the same plan, primary and statistics epoch."""
    before, after = snapshots["before"], snapshots["after"]
    require(before["plan_id"] == after["plan_id"] == plan and before["primary"] == after["primary"]
            and re.fullmatch(r"[0-9]+", before["primary"]) and before["stats_reset"] == after["stats_reset"],
            "function counters are from different registrations, primaries or statistics epochs")
    for snapshot in (before, after):
        require(type(snapshot["calls"]) is int and snapshot["calls"] >= 0, "invalid PostgreSQL function counter")
    first, last = (datetime.fromisoformat(s["db_at"]) for s in (before, after))
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    ms = timedelta(milliseconds=1)
    require(first.utcoffset() is not None and last.utcoffset() is not None
            and (first - epoch) // ms <= begin_ms < end_ms <= (last - epoch) // ms,
            "function counter snapshots do not bracket the PostgreSQL window")
    return after["calls"] - before["calls"]


def session_timings(events):
    """Separate one authenticated backend's setup from each completed execution on that backend."""
    messages = [msg for _, _, msg in events]
    require(all(n == events[0][0] + i for i, (n, _, _) in enumerate(events)),
            "duplicate, missing or unordered PostgreSQL session line")
    # The app name in the prefix becomes available after authorization.
    require(len(events) >= 4 and messages[0].startswith(f'connection authenticated: identity="CN={LOGIN}" method=cert ')
            and messages[1].startswith(AUTHORIZED) and messages[-1].startswith("disconnection: session time:")
            and all(app == APP for _, app, _ in events[2:]), "incomplete authenticated PostgreSQL session")
    ready = READY.fullmatch(messages[2])
    require(ready, "missing PostgreSQL connection-ready timing")
    executed = []
    for msg in messages[3:-1]:
        if PARSE_OR_BIND.fullmatch(msg):
            continue
        completed = EXECUTE.fullmatch(msg)
        require(completed, "unexpected PostgreSQL statement or session event")
        executed.append(thousandths(completed[1]))
    return thousandths(ready[1]), executed


def measure(path, plan, decisions, snapshots):
    """Count authenticated sessions and completed executions separately. Reject partial or mixed captures."""
    records = [line.split("|", 6) for line in path.read_text(encoding="utf-8").splitlines()]
    require(len(records) > 2 and all(len(row) == 7 and row[0] == "retain-sample" for row in records),
            "missing or malformed PostgreSQL session log")
    for row, edge in ((records[0], "begin"), (records[-1], "end")):
        require(row[4:] == ["postgres", "retain-window/" + plan, "LOG:  Retain window " + edge],
                "missing PostgreSQL window marker for this plan")
    begin_ms, end_ms = (thousandths(row[1]) for row in (records[0], records[-1]))
    delta = counter_delta(snapshots, plan, begin_ms, end_ms)
    sessions = {}
    for _, at, sid, number, user, app, log in records[1:-1]:
        require(user == LOGIN and log.startswith("LOG:  ") and begin_ms <= thousandths(at) <= end_ms
                and re.fullmatch(r"[0-9a-f]+\.[0-9a-f]+", sid), "unexpected PostgreSQL session or time")
        sessions.setdefault(sid, []).append((int(number), app, log.removeprefix("LOG:  ")))

    setup, executed, per_session = [], [], []
    for events in sessions.values():
        startup_us, calls_us = session_timings(events)
        setup.append(startup_us)
        executed.extend(calls_us)
        per_session.append(len(calls_us))
    require(delta == len(executed), "statement executions disagree with the independent PostgreSQL function counter")
    require(len(executed) >= decisions > 0, "fewer PostgreSQL executions than acknowledged worker decisions")
    return {"authenticated_sessions": len(setup), "completed_executions": len(executed), "stdout_decisions": decisions,
            "function_calls_delta": delta,
            "executions_per_session": sorted(per_session), "window_ms": end_ms - begin_ms,
            "sessions_per_second_in_window": round(len(setup) * 1000 / (end_ms - begin_ms), 3),
            "backend_setup_us": distribution(setup), "statement_execute_us": distribution(executed)}
