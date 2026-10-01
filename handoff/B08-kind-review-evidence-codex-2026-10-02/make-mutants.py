"""Rebuild three isolated Go probe mutants; never modify the reviewed package.

Run with uv run --no-project --offline python. Each mutant must fail its
named live probe on a separately opted-in disposable controller stand.
"""

from pathlib import Path
import shutil

source = Path(__file__).resolve().parents[2] / 'conformance' / 'b08ext'
root = Path('/tmp/aprime-b08-controller-mutants')
root.mkdir(parents=True, exist_ok=True)
shutil.copy2(source.parent.parent / 'go.mod', root / 'go.mod')
mutations = {
    'replicas': ('api_test.go', 'delete(spec, "replicas")', 'spec["replicas"] = 1'),
    'psa': ('controllers_test.go', 'map[string]any{"runAsNonRoot": true,', 'map[string]any{"runAsNonRoot": false,'),
    'gc': ('controllers_test.go', 'metadata(t, owned)["ownerReferences"] = []any{map[string]any{"apiVersion": "v1", "kind": "ConfigMap", "name": "owner", "uid": ownerUID}}', '// Mutant: omit the owner reference.'),
}
for name, (file, old, new) in mutations.items():
    dest = root / name
    dest.mkdir(exist_ok=True)
    for go in source.glob('*.go'):
        shutil.copy2(go, dest / go.name)
    text = (dest / file).read_text()
    assert text.count(old) == 1, (name, text.count(old))
    (dest / file).write_text(text.replace(old, new))
    if name == 'gc':
        file = dest / 'controllers_test.go'
        file.write_text(file.read_text().replace('const controllerTimeout = 120 * time.Second', 'const controllerTimeout = 5 * time.Second'))
