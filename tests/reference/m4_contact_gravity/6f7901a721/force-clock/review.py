"""Diagnostic for the measured changing-contact windows. Requires NumPy."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import sys
import numpy as np


def check(ok, label):
    if not ok:
        raise ValueError(label)


def maximum(x):
    return float(np.max(np.abs(x)))


class Mesh:
    """Periodic unit box. Use a Green function evaluated at CIC grid nodes."""
    def __init__(self, side):
        self.n = side
        self.corners = np.array(list(itertools.product((0, 1), repeat=3)))
        freq = np.fft.fftfreq(side, 1/side)*2*np.pi
        k = np.array(np.meshgrid(freq, freq, freq, indexing='ij'))
        k2 = np.sum(k*k, axis=0)
        k2[0, 0, 0] = np.inf
        self.kernel = -4*np.pi/k2
        if side % 2 == 0:
            k[abs(k) == abs(freq[side//2])] = 0
        self.negative_gradient = -1j*k
        green = np.fft.ifftn(self.kernel).real * side**3
        sep = self.corners[:, None, :] - self.corners[None, :, :]
        self.self_matrix = green[tuple(sep.transpose(2, 0, 1))]

    def evaluate(self, masses, pos):
        n = self.n
        x = (pos % 1)*n
        origin = np.floor(x).astype(int)
        idx = ((origin[:, None, :] + self.corners) % n).transpose(2, 0, 1)
        w1 = np.where(self.corners, (x-origin)[:,None,:], (1-(x-origin))[:,None,:])
        w = np.prod(w1, axis=-1)
        grad = np.stack([np.prod(w1[:, :, [k for k in range(3) if k != j]],axis=-1) *
                         n*(2*self.corners[:, j]-1) for j in range(3)], axis=-1)
        rho = np.zeros((n, n, n))
        np.add.at(rho, tuple(idx), masses[:,None]*w)
        kernel_rho = self.kernel*np.fft.fftn(rho)
        phi = np.fft.ifftn(kernel_rho).real[tuple(idx)]*n**3
        # The second component has the diagonal removed before gathering.
        node = np.stack([phi, phi - (w @ self.self_matrix.T)*masses[:,None]], axis=0)
        mu = np.einsum('tij,ij->ti', node, w)
        gradient_force = -np.einsum('tij,ijk->tik', node, grad)
        energy = .5*(mu @ masses)
        acc = np.fft.ifftn(self.negative_gradient*kernel_rho, axes=(1,2,3)).real*n**3
        force = np.einsum('dij,ij->id',acc[(slice(None),)+tuple(idx)],w)
        return energy, mu, gradient_force, force


def segment(mesh, left, right, order=5):
    m0, x0, _, _ = left
    m1, x1, _, _ = right
    dm, dx = m1 - m0, x1 - x0
    check(maximum(dx)<.1,'unexpected periodic displacement')
    pts = {0., 1.}
    # Split the path at every grid plane. Between planes the CIC energy
    # is a polynomial of degree at most eight in the path parameter.
    for a,b in zip((x0*mesh.n).ravel(),(x1*mesh.n).ravel()):
        if a==b:continue
        for grid in range(int(np.floor(min(a,b)))+1,int(np.ceil(max(a,b)))):
            q = (grid-a)/(b-a)
            if 0 < q < 1:
                pts.add(q)
    cuts=sorted(pts)
    points, weights = np.polynomial.legendre.leggauss(order)
    out = np.zeros((2,2,3))
    for start, end in zip(cuts,cuts[1:]):
        for point, weight in zip(points, weights):
            f=(start+end)/2 + point*(end-start)/2
            m=m0+f*dm
            _, mu, grad, spectral=mesh.evaluate(m, x0+f*dx)
            for s,i in enumerate((slice(None,27),slice(27,None))):
                out[s,:,0] += (weight*(end-start)/2)*(mu[:,i] @ dm[i])
                out[s,:,1] -= (weight*(end-start)/2)*np.einsum('ijk,j,jk->i',grad[:,i],m[i],dx[i])
                out[s,:,2] += (weight*(end-start)/2)*np.einsum('ij,i,ij',spectral[i],m[i],dx[i])
    return out


def rows_for(log, tag):
    return np.array([list(map(float, s.translate(str.maketrans('[],','   ')).split()[1:]))
                     for s in log if s.split()[0] in tag])


def review(path):
    n,g,side = map(int,re.fullmatch(r'gas([0-9]+)-kick([0-9]+)-pm([0-9]+)\.log',path.name).groups())
    h = 1/(256*n)
    mesh = Mesh(side)
    log = path.read_text().splitlines()
    check(log[-1].startswith('RESTART ['), 'restart')
    report = rows_for(log, {'START','INNER','CONTACT','END'})
    samples = rows_for(log,{'SAMPLE'}).reshape(2*n+1, 91, 11)
    hist = rows_for(log,{'HISTORY'})
    windows = rows_for(log, {'WINDOW'})
    check(report.shape == (2*n+1,19) and np.array_equal(report[:,0],h*np.arange(2*n+1)), 'snapshot clock')
    check(windows.shape==(3*n,11) and np.array_equal(windows[n::2],windows[n+1::2]),'restart window pair')
    windows=np.concatenate([windows[:n],windows[n::2]])
    check(np.array_equal(windows[:,0],np.arange(2*n)) and (windows[:,1]==2).all() and
          np.array_equal(windows[:,2],np.arange(2*n)==(3*n//8)), 'apply schedule')
    check(hist.shape==(3,9) and np.array_equal(hist[:,0],[8,9,10]) and (hist[:,2:6]>0).all() and
          (hist[:,6]<27*hist[:,1]).all(), 'mixed contact')
    check((report[:,15]>0).all() and np.isfinite(samples).all() and np.isfinite(report).all() and
          np.isfinite(windows).all() and np.isfinite(hist).all(), 'finite state and pressure')
    check((samples[:,:,0]==np.arange(91)).all() and (samples[:,:,1]>0).all(), 'ordered sources')
    check((samples[:,27:,1]==1/16).all(), 'DM mass')
    peak = {}
    def bound(label, x, tol=1.e-10):
        err=maximum(x)
        check(np.isfinite(err) and err <= tol, (label,err,tol))
        peak[label]=max(err,peak.get(label,0.))
    bound('interval budget',windows[:,6:])
    bound('face replay',hist[:,7])
    bound('combined momentum',np.diff(report[:,4:7]+report[:,9:12],axis=0))
    bound('mass',report[:,[3,8]]-report[0,[3,8]])
    states=[]
    grad_peak=np.zeros(2)
    for t,s in enumerate(samples):
        m,x,v,force=s[:,1],s[:,2:5],s[:,5:8],s[:,8:11]
        states.append((m,x,v,force))
        energy, mu, grad, spectral = mesh.evaluate(m,x)
        bound('sample PM force',force-spectral)
        bound('potential',energy-report[t,13:15])
        bound('spectral sum',m @ spectral)
        grad_peak=np.maximum(grad_peak,np.max(abs(np.einsum('i,tij->tj',m,grad)),axis=1))
        bound('gas momentum',m[:27] @ v[:27]-report[t,4:7])
        bound('DM momentum',m[27:] @ v[27:]-report[t,9:12])
        bound('DM kinetic',.5*np.sum(m[27:,None]*v[27:]**2)-report[t,12])
    total=np.zeros((2,2,3))
    for j,(start,end) in enumerate(zip(states,states[1:])):
        m0,x0,v0,f0=start
        m1,x1,v1,f1=end
        dv0=f0*(g*h/2) if j%g==0 else np.zeros_like(f0)
        dv1=f1*(g*h/2) if (j+1)%g==0 else np.zeros_like(f1)
        bound('opening peak',windows[j,3]-maximum(dv0[:27])*(2/h))
        bound('closing peak',windows[j,4]-maximum(dv1[:27])*(2/h))
        bound('drift',x0[27:]+h*(v0[27:]+dv0[27:])-x1[27:])
        bound('kick',v0[27:]+dv0[27:]+dv1[27:]-v1[27:])
        w0=m0*np.einsum('ij,ij->i',v0+.5*dv0,dv0)
        w1=m1*np.einsum('ij,ij->i',v1-.5*dv1,dv1)
        work=w0+w1
        bound('work',work.sum()-windows[j,5])
        bound('gas work',report[j+1,7]-report[j,7]-work[:27].sum())
        bound('DM work',report[j+1,12]-report[j,12]-work[27:].sum())
        integral=segment(mesh,start,end)
        bound('line integral',integral[:,:,:2].sum(axis=(0,2))-(report[j+1,13:15]-report[j,13:15]))
        total+=integral
    gain=report[-1,[7,12]]-report[0,[7,12]]
    dp=report[-1,13:15]-report[0,13:15]
    drift=gain.sum()+dp
    diff=total[:,:,1]+total[:,:,2]
    other=gain[:,None]+total[:,:,0]-total[:,:,2]
    bound('full residual',(diff+other).sum(axis=0)-drift)
    div=rows_for(log,{'CELL'})[:,-3:]
    check(div.shape==(27,3) and np.isfinite(div).all(),'final divergence')
    return dict(log=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),gas_substeps=n,
        force_stride=g,pm=side,gain=gain.tolist(),potential_change=dp.tolist(),drift=drift.tolist(),
        relative_pair=float(drift[1]/report[0,[7,12,14]].sum()),split=total.tolist(),mismatch=diff.tolist(),
        remainder=other.tolist(),gradient_sum_max=grad_peak.tolist(),minimum_pressure=float(report[:,15].min()),
        div_abs=np.max(abs(div),axis=0).tolist(),errors=peak,history=hist.tolist(),restart=log[-1])


if __name__=='__main__':
    data=review(Path(sys.argv[1]))
    print(json.dumps(data,sort_keys=True,allow_nan=False))
