"""One REANA workflow per additional force, timestep or opening comparison."""
import json
from pathlib import Path

EXTRA = {
    **{f'cold{n}-{suffix}': ('mode', n, pm, steps, 0)
       for n in (16, 32)
       for suffix, pm, steps in [('half', 64, 16), ('pm96', 96, 8), ('pm128', 128, 8)]},
    'offset16-tree03': ('offset', 16, 32, 8, 0.3),
    'offset16-tree05': ('offset', 16, 32, 8, 0.5),
}

if __name__ == '__main__':
    from case import CASES, run, sha
    spec = json.loads(Path('case.json').read_bytes())
    if spec['refinement'] != sha(Path(__file__).read_bytes()) or spec['case'] not in EXTRA:
        raise ValueError('unknown refinement case')
    CASES.update(EXTRA)
    run()
