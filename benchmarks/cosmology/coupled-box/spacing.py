"""Small fixed-PM comparison on the original verified C2 executable."""
import json
from pathlib import Path

CASES_EXTRA = {
    'static16': ('offset', 16, 64, 16, 0),
    'static32': ('offset', 32, 64, 16, 0),
    'cold16': ('mode', 16, 64, 8, 0),
    'cold32': ('mode', 32, 64, 8, 0),
}

if __name__ == '__main__':
    # The staged filename of the original run_case.py is case.py.
    from case import CASES, run, sha
    spec = json.loads(Path('case.json').read_bytes())
    if spec['spacing'] != sha(Path(__file__).read_bytes()) or spec['case'] not in CASES_EXTRA:
        raise ValueError('unknown spatial comparison')
    CASES.update(CASES_EXTRA)
    run()
