"""Registered first-crossing cases and independent one-dimensional comparison."""
import json
from pathlib import Path

CASES_CROSS = {f'sheet-{n}-{steps}': ('crossing', n, 64, steps, 0)
               for n in (8, 16) for steps in (192, 384)}
RESTART_CROSS = {k for k, cfg in CASES_CROSS.items() if cfg[3] == 192}


def profile(y, n):
    import numpy as np
    from scipy.optimize import brentq

    def columns(name):
        return np.column_stack([y[f'{name}_{i}'] for i in range(n)])

    rho, entropy, pos = (columns(k) for k in ('rho', 'entropy', 'dm_x'))
    cold = np.flatnonzero(y['a'] <= 0.3125)[-1]
    a = y['a'][cold]
    tau = 2*np.pi

    def x(u):
        return u - (a/0.4)*np.sin(tau*(u-0.5))/tau

    labels = np.arange(n)/n
    # Invert the single stream at fixed Eulerian boundaries using an
    # independent bracketed root finder. Endpoints are known by symmetry.
    edges = [0.] + [brentq(lambda u: x(u)-b, 0., 1.) for b in labels[1:]] + [1.]
    density = np.diff(edges)*n
    mean = 0.16 * 3 / (8*np.pi)
    normalized = rho / mean
    mid = n // 2
    sep = pos[:, mid+1] - pos[:, mid-1]
    times = y['a']
    reverse = np.flatnonzero((sep[:-1] > 0) & (sep[1:] <= 0))
    fold = None
    if len(reverse):
        i = reverse[0]
        fold = float(times[i] + (times[i+1]-times[i])*sep[i]/(sep[i]-sep[i+1]))
    k = entropy[:, mid-1:mid+1].mean(axis=1)
    result = dict(early_a=float(a), early_position_rms_cells=float(
                      n*np.sqrt(np.mean((pos[cold]-x(labels))**2))),
                  early_density_l1=float(np.mean(abs(normalized[cold]-density))),
                  initial_peak=float(np.max(normalized[0])), final_peak=float(np.max(normalized[-1])),
                  initial_gap=float(sep[0]), minimum_gap=float(np.min(sep)), first_reversal=fold,
                  early_entropy_ratio=float(k[cold]/k[0]), final_entropy_ratio=float(k[-1]/k[0]),
                  initial_entropy_spread=float(np.ptp(entropy[0])/k[0]),
                  gas_plane_mass_error=float(np.max(abs(normalized.mean(axis=1)-1))))
    checks = dict(planes=result['gas_plane_mass_error'] < 1e-10,
                  initial_entropy=result['initial_entropy_spread'] < 1e-10,
                  early_dm=result['early_position_rms_cells'] < .1,
                  early_gas=result['early_density_l1'] < .1,
                  reversal=fold is not None and a < fold < times[-1] and result['initial_gap'] > 0
                           and result['minimum_gap'] < 0,
                  compression=result['final_peak'] > result['initial_peak'],
                  heating=result['final_entropy_ratio'] >= 1.05)
    return result, checks


if __name__ == '__main__':
    from case import CASES, RESTART, run, sha
    spec = json.loads(Path('case.json').read_bytes())
    if spec['crossing'] != sha(Path(__file__).read_bytes()) or spec['case'] not in CASES_CROSS:
        raise ValueError('unknown first-crossing case')
    CASES.update(CASES_CROSS)
    RESTART.update(RESTART_CROSS)
    run()
