"""One diagnostic of the pressure rejection at varied force smoothing."""
from pathlib import Path
import json

VARIANTS = {f'{method}-sheet-{n}-eps{d}': ('crossing',n,64,192,0,'--softening',1/d,
               *(('--face-work',) if method == 'face' else ()))
            for n in (8,16) for d in (8,32) for method in ('face','old')}


if __name__ == '__main__':
    from case import CASES, run, sha
    spec = json.loads(Path('case.json').read_bytes())
    if (spec['experiment'] != sha(Path(__file__).read_bytes()) or spec['case'] not in VARIANTS
            or spec['crossing'] != sha(Path('crossing.py').read_bytes())):
        raise ValueError('unknown pressure diagnostic')
    CASES.update(VARIANTS)
    run()
