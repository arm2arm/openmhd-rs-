"""Write the independent REANA inputs. No submission or local evolution."""

import argparse
import hashlib
import json
import lzma
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
IMAGE_SHA = 'aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7'
PREFIX = 'magnetic::carried::heat::tests::'
FLAGS = './solver --exact --nocapture --test-threads=1'
CONTROLS = {
    'gas': 'the_exact_shock_keeps_mass_and_becomes_that_of_a_gas',
    'jump': 'convergence::check_perpendicular_jump_in_shock_frame',
    'energy': 'the_energy_of_gas_and_field_is_conserved',
    'regression': 'a_magnetic_shock_heats_the_gas_as_the_exact_one',
}
SERIES = {
    'heat': (96, 192, 288, 384),
    'force': (96, 192, 288, 384),
    'half': (96, 192, 384),
    'long': (96, 192, 384),
}


def commands(phase):
    if phase == 'controls':
        for name, test in CONTROLS.items():
            yield name, f'{FLAGS} {PREFIX}{test}'
    elif phase == 'profiles':
        for mode, sizes in SERIES.items():
            for n in sizes:
                settings = f'env SHOCK_MODE={mode} SHOCK_N={n}'
                yield f'{mode}-{n}', f'{settings} {FLAGS} --ignored {PREFIX}convergence::downstream'
    else:
        raise ValueError(phase)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def script(command, binary_sha):
    return f"""set -eu
cat solver.part* | xz -dc > solver
echo '{binary_sha}  solver' | sha256sum -c -
chmod +x solver
export RAYON_NUM_THREADS=4 OMP_NUM_THREADS=1 RUST_TEST_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max 2>/dev/null || true; sha256sum solver) > receipt
rc=0
{command} > progress 2>&1 || rc=$?
date -u >> receipt
echo "status $rc" >>receipt
sha256sum progress >>receipt
tail -3 progress
exit "$rc"
"""


def prepare(phase, binary, dest, *, matrix=commands):
    sys.path.insert(0, str(HERE.parents[4] / 'scripts'))
    from reana_cases import IMAGE

    if not IMAGE.endswith('@sha256:' + IMAGE_SHA):
        raise SystemExit('Use the image pinned in scripts/reana_cases.py at 9cbae8879')
    digest = sha(binary)
    compressed = lzma.compress(binary, preset=2)
    chunks = {f'solver.part{i:03d}': compressed[k:k + 3400000]
              for i, k in enumerate(range(0, len(compressed), 3400000))}
    step = dict(name='control', environment=IMAGE, compute_backend='kubernetes',
                kubernetes_memory_limit='4Gi', kubernetes_cpu_request='4',
                kubernetes_cpu_limit='4', commands=['bash execute.sh'])
    spec = {'version': '0.9.0', 'inputs': {'files': [*chunks, 'execute.sh']},
            'workflow': {'type': 'serial', 'specification': {'steps': [step]}},
            'outputs': {'files': ['progress', 'receipt']}}
    dest.mkdir(parents=True, exist_ok=False)
    for name, command in matrix(phase):
        case = dest / name
        case.mkdir()
        for filename, data in chunks.items():
            (case / filename).write_bytes(data)
        (case / 'execute.sh').write_text(script(command, digest))
        (case / 'reana.yaml').write_text(json.dumps(spec))
        print(case, digest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['controls', 'profiles'])
    parser.add_argument('binary', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    prepare(args.phase, args.binary.read_bytes(), args.directory)
