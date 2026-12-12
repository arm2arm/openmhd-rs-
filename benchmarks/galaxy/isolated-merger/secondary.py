"""Measure off-centre structure in the primary run and optional continuation."""
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import gaussian_filter

from review import frame, cores


def apertures(path):
    a, b, _, _ = frame(path)
    c, _ = cores(b[:,:3])
    x = b[:,:3] - c[:2].mean(0)
    h = np.histogram2d(*x[:20000,:2].T, bins=200, range=[[-25,25]]*2)[0]
    grid = np.arange(-25+.125, 25, .25)
    k = gaussian_filter(h,3)
    k[grid[:,None]**2+grid**2 < 25] = 0
    pos = np.r_[grid[np.array(np.unravel_index(k.argmax(),k.shape))], 0.]
    def count(point):
        return np.count_nonzero((np.linalg.norm(x-point,axis=1)<2).reshape(4,-1), axis=1)
    return np.r_[a[:3], np.linalg.norm(pos), count(0), count(pos)]


def measure(dest, primary, continuation=None):
    files = sorted(primary.glob('frame-*.bin'))
    assert len(files)==386
    if continuation:
        extra = sorted(continuation.glob('frame-*.bin'))
        assert extra[0].read_bytes()==files[-1].read_bytes()
        files.extend(extra[1:])
    rows = np.stack([apertures(f) for f in files[338:]])
    assert np.array_equal(rows[:,0],np.arange(6760,rows[-1,0]+1,20))
    dest.mkdir(parents=True, exist_ok=True)
    np.savetxt(dest/'apertures.csv', rows, fmt='%.12g', delimiter=',', comments='',
               header='t_myr,gas_kpc,halo_kpc,knot_kpc,core_gas_a,core_gas_b,core_dm_a,core_dm_b,knot_gas_a,knot_gas_b,knot_dm_a,knot_dm_b')
    print('Final sample', rows[-1])
    print('Largest secondary gas fraction over last 760 Myr', rows[-39:,8:10].sum(axis=1).max()/20000)


if __name__ == '__main__':
    measure(*map(Path,sys.argv[1:]))
