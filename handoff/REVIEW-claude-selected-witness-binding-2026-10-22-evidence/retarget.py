#!/usr/bin/env python3
"""Claude review of 005/004: can pipeline_writer retarget effects.resource_id so a
foreign-resource Witness proof becomes 'bound'? Observation runner; read-only to
the repository snapshot given as argv[1]; output dir argv[2] (must not exist)."""
import importlib.util, json, sys
from pathlib import Path

root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
spec = importlib.util.spec_from_file_location("sel", root / "conformance/operationstore/postgresql/selected_binding.py")
sel = importlib.util.module_from_spec(spec); spec.loader.exec_module(sel)
binding, finalize, base = sel.binding, sel.finalize, sel.base
obs = {}

def retarget(c, a, resource):
    return c.writer.call(f"UPDATE pipeline_core.effects SET resource_id = '{resource}', updated_at = clock_timestamp() "
                         f"WHERE effect_id = '{a['effect']}';")

def state(c, a):
    return c.admin.value(f"SELECT state || '|' || state_version FROM pipeline_core.effect_attempts WHERE attempt_id = '{a['attempt']}';")

def finalize_after_retarget(c):
    a = c.attempt(); c.walk(a, "reserved", "executing", "verifying")
    other = binding.other_resource(c)
    bad = binding.evidence_about(c, a, other, "matches")
    r1 = retarget(c, a, other)
    r2 = c.controller.call(finalize.call(a, bad))
    r3 = retarget(c, a, base.RESOURCE)
    obs["finalize_after_retarget"] = {"writer_retarget": r1[0], "finalize": [r2[0], r2[1]],
                                      "writer_restore": r3[0], "final": state(c, a)}

def no_effect_after_retarget(c):
    a = c.attempt(); c.walk(a, "reserved", "executing", "verifying")
    other = binding.other_resource(c)
    binding.evidence_about(c, a, other, "no_effect_proven")
    r1 = retarget(c, a, other)
    r2 = c.writer.call(c.terminal(a, "failed_no_effect", "absence_proven"))
    r3 = retarget(c, a, base.RESOURCE)
    r4 = c.writer.call(c.retry(a))
    obs["no_effect_after_retarget"] = {"writer_retarget": r1[0], "terminal": r2[0], "writer_restore": r3[0],
                                       "retry_same_effect": r4[0], "final": state(c, a)}

def race_after_guard(c):
    """Interleaving: controller finalizes in an open transaction (guard passes on a
    genuinely bound proof); writer retargets the Effect before controller COMMIT."""
    a = c.attempt(); c.walk(a, "reserved", "executing", "verifying")
    good = finalize.proof(c, a)
    c.controller.ok("BEGIN ISOLATION LEVEL READ COMMITTED;")
    r1 = c.controller.call(finalize.call(a, good))
    other = binding.other_resource(c)
    r2 = retarget(c, a, other)
    r3 = c.controller.call("COMMIT;")
    obs["race_after_guard"] = {"finalize": [r1[0], r1[1]], "writer_retarget_before_commit": r2[0],
                               "commit": r3[0], "final": state(c, a)}

out.mkdir(parents=True)
stand = finalize.Stand(out)
try:
    stand.up()
    src = finalize.MIGRATION.read_text() + "\n" + binding.MIGRATION.read_text() + "\n" + sel.MIGRATION.read_text()
    stand.database("tpl_005", src)
    for name, fn in [("finalize_after_retarget", finalize_after_retarget),
                     ("no_effect_after_retarget", no_effect_after_retarget),
                     ("race_after_guard", race_after_guard)]:
        rec = base.run_case(stand, "tpl_005", name, fn, out / name)
        obs.setdefault(name, {})["run"] = rec
finally:
    obs["cleanup"] = stand.down()
    (out / "observations.json").write_text(json.dumps(obs, indent=2) + "\n")
print(json.dumps(obs, indent=1))
