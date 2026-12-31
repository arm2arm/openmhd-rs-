"""Measure the nearest periodic dark particle in an existing lower-resolution output."""
from hashlib import sha256
from itertools import product
import json
from math import dist, fsum, isfinite
from pathlib import Path
from struct import iter_unpack, unpack_from

W = 50.
def read(side, expected, steps):
    data = Path(f'parent{side}.bin').read_bytes()
    assert sha256(data).hexdigest() == expected
    n = side**3
    a, step, repeats, _, ng, nd = unpack_from('<6d', data)
    assert a == .2 and step == steps and repeats == 0 and ng == nd == n
    assert len(data) == 48 + n * 184
    rows = [r[1:4] for r in iter_unpack('<7d', memoryview(data)[48+128*n:])]
    assert len(rows) == n and all(all(0 <= p < W for p in xyz) for xyz in rows)
    return rows

def separation(left, right):
    delta = (abs(u-v) for u, v in zip(left, right))
    return fsum(min(x, W-x)**2 for x in delta)**.5

def measure():
    body = Path('z4.json').read_bytes()
    receipt = json.loads(Path('z4-receipt.json').read_bytes())
    assert sha256(body).hexdigest() == receipt['output_sha256']
    assert receipt['output_sha256'] == '362e9b7434527e32c46a4df6504f898b6fb8b59733e7a4e7b9177ec988ba909b'
    record = json.loads(body)
    assert record['a'] == .2 and record['parent_step'] == 446
    assert record['parent'] == receipt['inputs']['a-0.2000.bin']
    high = read(64,record['parent'],446)
    members = record['dark_members']
    assert len(set(members)) == len(members) == record['host']['count']['dark'] == 203
    assert record['host']['leader_dark_row'] == 8349 and min(members) == 8349
    radius, anchor = min((sorted(separation(high[i], high[j])
                          for j in members if i != j)[39], i) for i in members)
    assert radius == record['r40_mpc_h'] and anchor == record['anchor'] == 126830
    centre = high[anchor]
    assert list(centre) == record['position']
    coarse = 'af8461883330280c0d6a83cacc11d2906c5fdd6d6c19edf2608dab7f59af98bf'
    low = read(32,coarse,237)
    best = sorted((separation(centre, x), i) for i,x in enumerate(low))
    images = [tuple(x+y for x,y in zip(centre, shift)) for shift in product([-W,0,W],repeat=3)]
    direct = sorted((min(dist(image,x) for image in images),i) for i,x in enumerate(low))
    assert [i for _,i in direct[:2]] == [i for _,i in best[:2]]
    difference = max(abs(d-e) for (d,_),(e,_) in zip(best,direct))
    assert difference < 1e-12
    assert best[0][0] < best[1][0]
    return dict(a=.2,box_comoving_mpc_h=W,selection='minimum periodic distance then lowest zero-based dark row',
                interpretation='Matched comoving location only. No particle or group identity follows.',
                high=dict(side=64,sha256=record['parent'],step=446,selection_receipt=receipt['name'],
                          anchor_dark_row=anchor,position_mpc_h=centre,original_members=len(members),
                          r40_mpc_h=radius,position_equal=True),
                low=dict(side=32,sha256=coarse,step=237,dark_rows=len(low),
                         nearest=[dict(dark_row=i,position_mpc_h=low[i],distance_mpc_h=d)
                                  for d,i in best[:2]]),
                crosscheck=dict(method='27 periodic images, all 32768 dark rows',max_sorted_distance_difference=difference,
                                two_nearest_rows_equal=True))

print(json.dumps(measure(),allow_nan=False,sort_keys=True,indent=2))
