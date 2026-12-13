"""Work discretization control grid, with matched legacy runs at each size."""
import json
from pathlib import Path

if __name__ == '__main__':
    from case import CASES, RESTART, run, sha
else:
    from run_case import CASES, RESTART
from crossing import CASES_CROSS, RESTART_CROSS

BASE = {k: CASES[k] for k in ('uniform', 'expansion', 'offset', 'mode', 'warm')}
SOURCES = {**BASE, **CASES_CROSS}
WORK = {'face-'+k: (*args,'--face-work') for k, args in SOURCES.items()}
WORK.update({'old-'+k: CASES_CROSS[k] for k in sorted(RESTART_CROSS)})
RESUME = {name for name in WORK if name.split('-', 1)[1] in RESTART_CROSS | RESTART}


if __name__ == '__main__':
    spec = json.loads(Path('case.json').read_bytes())
    if (spec['experiment'] != sha(Path(__file__).read_bytes()) or spec['case'] not in WORK
            or spec['crossing'] != sha(Path('crossing.py').read_bytes())):
        raise ValueError('unknown work comparison')
    CASES.update(WORK)
    RESTART.update(RESUME)
    run()
