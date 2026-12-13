"""Review the separately registered fixed-PM spatial pair."""
import json
from pathlib import Path
import sys
from spacing import CASES_EXTRA
from review import build, CASES, digest, HERE, read, reduction, require

root, out = map(Path, sys.argv[1:])
pins = build(root)
prior = read(root/'amended.json')
require(prior['passed'] and prior['build']['binary'] == pins['binary']
        and prior['build']['source'] == pins['source'], 'unverified parent campaign')
pins.update(scriptref=read(root/'c2-static16/stage/case.json')['scriptref'],
            spacing=digest(HERE/'spacing.py'), protocol=digest(HERE/'SPACING.md'))
CASES.update(CASES_EXTRA)
runs = {}
for k in CASES_EXTRA:
    require(digest(root/('c2-'+k)/'stage/spacing.py') == pins['spacing'], 'driver')
    runs[k] = reduction(root, k, pins, 8)
    r = runs[k]
    print(k, r['seconds'], r.get('relative_errors'), r['face_mismatch'], r['raw_energy_fraction'])
require(len({v['workflow'] for v in runs.values()}) == 4, 'reused case')
improved = abs(runs['static32']['face_mismatch']) < abs(runs['static16']['face_mismatch'])
passed = improved and all(all(v['checks'].values()) for v in runs.values())
out.write_text(json.dumps(dict(passed=passed, improved=improved, runs=runs, build=pins),
                          indent=2, allow_nan=False)+'\n')
if not passed:
    raise SystemExit(1)
