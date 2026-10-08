#!/usr/bin/env python3
"""Count K13 migration re-plans per createK13 call in saved kind baselines.

Each refused migration logs its raw 422 line, which names the namespace and
Deployment, followed by "K13 migration refused by its test precondition".
Refusals are grouped by that namespace/name pair (names are unique per round),
so a call's depth is its number of refusals. This attributes the figures in
the k13Replans comment (api_test.go) to saved logs; those runs are on earlier
source revisions with a limit of 3 and are not acceptance evidence.
Usage from the repository root:
    python3 -I handoff/B08-ambiguity-evidence-claude-2026-10-09/replan-depth.py LOG...
"""
import collections, hashlib, re, sys

for path in sys.argv[1:]:
    lines = open(path).read().splitlines()
    calls = collections.Counter()
    for i, line in enumerate(lines):
        if "K13 migration refused by its test precondition" in line:
            m = re.search(r"namespaces/([a-z0-9-]+)/deployments/([a-z0-9-]+)", lines[i - 1])
            if m is None:
                sys.exit(f"{path}:{i}: refusal without a preceding raw 422 line")
            calls[m.groups()] += 1
    depth = collections.Counter(calls.values())
    print(f"{path} sha256 {hashlib.sha256(open(path, 'rb').read()).hexdigest()[:16]}: "
          f"{len(calls)} calls with re-plans, by depth {dict(sorted(depth.items()))}")
