"""Reconcile the 48-core follow-up and measure the secondary concentration."""
import ast
import json
from pathlib import Path
import sys
import numpy as np
from review import frame, cores
from secondary import measure


def follow(root, job, dest):
    primary = root/'pair-1702'
    folder = root/f'pair-{job}'
    lines = (root/f'pair-{job}.log').read_text().splitlines()
    assert lines[0]=='remnant: OK' and lines[-1].startswith('END 5000 ')
    src, sha, *args = json.loads((folder/'config.json').read_text())
    assert src.startswith('c15221cb') and args==['2','5000','2','10','0.4']
    ranks = [json.loads(s[8:]) for s in lines if s.startswith('binding ')]
    assert len(ranks)==2 and len({r['node'] for r in ranks})==1
    assert all(len(set(r['cpus']))==24 for r in ranks)
    assert set(ranks[0]['cpus']).isdisjoint(ranks[1]['cpus'])
    audits = [float(s.split()[1]) for s in lines if s.startswith('AUDIT ')]
    assert len(audits)==2 and min(audits)>=0 and max(audits)<.03
    files=sorted(folder.glob('frame-*.bin'))
    logrows=[ast.literal_eval('['+s.split(' ', 2)[2].replace('] [', '],[')+']')
             for s in lines if s.startswith('FRAME ')]
    assert len(logrows)==len(files)==116
    assert files[0].read_bytes()==(primary/files[0].name).read_bytes()
    hashes, metrics = [], []
    for path, (v,r,c) in zip(files, logrows):
        a,b,area,checksum=frame(path)
        center,half=cores(b[:,:3])
        assert np.array_equal(a,np.r_[v,r,np.ravel(c)])
        assert np.allclose(center,c,atol=1e-9,rtol=0) and np.allclose(half,r,atol=1e-9,rtol=0)
        assert np.allclose(np.linalg.norm(center[::2]-center[1::2],axis=1), a[1:3], atol=1e-9, rtol=0)
        assert a[6]<1e-5 and a[10]<1e-10
        hashes.append(checksum)
        metrics.append(np.r_[a[:3],half,np.mean(area<.03**2),a[6],a[8],a[10]])
    m=np.array(metrics)
    assert np.array_equal(m[:,0],np.arange(7700,10001,20))
    measure(dest,primary,folder)
    ap=np.loadtxt(dest/'apertures.csv', delimiter=',', skiprows=1)
    f=ap[:,8:10].sum(axis=1)/20000
    small=(f<.05)&(ap[:,1]<5)&(ap[:,2]<10)
    start=np.flatnonzero(~small)[-1]+1
    valid=bool(small[-39:].all())
    rec=dict(source=src, binary_sha256=sha.split()[0], cores=48, ranks=2, threads=24,
             elapsed_s=float(lines[-1].split()[-1]), unique_new_frames=115, replayed_step=3850,
             force_relative_l2=audits, final_gas_kpc=m[-1,1], final_halo_kpc=m[-1,2],
             fraction_below_pressure_area=m[-1,7], maximum_kpc=m[:,1:3].max(axis=0).tolist(),
             final_secondary_fraction=f[-1], maximum_last_760_myr=f[-39:].max(),
             coalescence_and_secondary_from_myr=ap[start,0] if start<len(ap) else None,
             posthoc_check_passed=valid, frame_sha256=hashes)
    np.savetxt(dest/'continuation.csv',m,delimiter=',',fmt='%.12g',comments='',
               header='t_myr,gas_kpc,halo_kpc,gas_a_r50,gas_b_r50,dm_a_r50,dm_b_r50,fraction_below_pressure_area,drift_km_s,min_area_kpc2,force_imbalance')
    (dest/'continuation.json').write_text(json.dumps(rec,indent=2,allow_nan=False)+'\n')
    print({k:v for k,v in rec.items() if k!='frame_sha256'})


if __name__=='__main__':
    follow(Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3]))
