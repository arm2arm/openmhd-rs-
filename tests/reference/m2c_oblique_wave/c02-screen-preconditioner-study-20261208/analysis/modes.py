import sys, time, numpy as np, scipy.sparse as sp, scipy.linalg as sl
d = sys.argv[1]; variants = sys.argv[2].split(",")
rows = np.fromfile(f"{d}/rows.f64").reshape(-1, 5)
cells = np.fromfile(f"{d}/cells.f64").reshape(-1, 8)
n = len(cells); U = 3 * n; N = round(n ** (1/3))
S = cells[:, 0:3].reshape(-1); D = cells[:, 3:6].reshape(-1); V = cells[:, 6]; slot = cells[:, 7].astype(int)
xyz = np.stack([slot % N, slot // N % N, slot // N // N], 1)
owner_of = np.empty(n, int); owner_of[slot] = np.arange(n)
i, j = rows[:, 0].astype(int), rows[:, 1].astype(int); g = rows[:, 2:5]
# (g x x)_a = sum eps_abc g_b x_c
eps = np.zeros((3, 3, 3)); eps[0,1,2]=eps[1,2,0]=eps[2,0,1]=1; eps[0,2,1]=eps[2,1,0]=eps[1,0,2]=-1
R, Cc, Vv = [], [], []
for a in range(3):
    for c in range(3):
        coef = (eps[a, :, c][None, :] * g).sum(1)
        m = coef != 0
        R.append(3 * i[m] + a); Cc.append(3 * j[m] + c); Vv.append(coef[m])
C = sp.csr_matrix((np.concatenate(Vv), (np.concatenate(R), np.concatenate(Cc))), shape=(U, U))
Vw = np.repeat(V, 3)
A = (C.T @ sp.diags(Vw) @ C + sp.diags(S)).tocsr()
print(f"N={N} unknowns={U} A nnz/row={A.nnz/U:.0f}", flush=True)
# averaged kernel and Fourier preconditioner
off = (xyz[j] - xyz[i]) % N
gk = np.zeros((N, N, N, 3))
np.add.at(gk, (off[:, 0], off[:, 1], off[:, 2]), g / n)
ghat = np.stack([N**3 * np.fft.ifftn(gk[..., a]) for a in range(3)], -1)
def cross_matrix(v):
    z = np.zeros(v.shape[:-1] + (3, 3), complex)
    z[..., 0, 1] = -v[..., 2]; z[..., 0, 2] = v[..., 1]; z[..., 1, 0] = v[..., 2]
    z[..., 1, 2] = -v[..., 0]; z[..., 2, 0] = -v[..., 1]; z[..., 2, 1] = v[..., 0]
    return z
K = cross_matrix(ghat)
KK = np.einsum('...ba,...bc->...ac', K.conj(), K) * V.mean()
Sbar = S.reshape(-1, 3).mean(0); Dbar = D.reshape(-1, 3).mean(0)
kk = np.fft.fftfreq(N) * N
sig2 = sum(np.sin(np.pi * k / N) ** 2 for k in np.meshgrid(kk, kk, kk, indexing="ij")) / 3
def fourier(shift, q=0.0):
    w = (sig2 ** q)[..., None, None] if q > 0 else 1.0
    M = KK + np.diag(Sbar) + w * np.diag(shift * Dbar)
    Minv = np.linalg.inv(M)
    def solve(r):
        f = np.zeros((N, N, N, 3)); f[xyz[:, 0], xyz[:, 1], xyz[:, 2]] = r.reshape(-1, 3)
        F = np.stack([np.fft.fftn(f[..., a]) for a in range(3)], -1)
        Z = np.einsum('...ab,...b->...a', Minv, F)
        z = np.stack([np.fft.ifftn(Z[..., a]).real for a in range(3)], -1)
        return z[xyz[:, 0], xyz[:, 1], xyz[:, 2]].reshape(-1)
    return solve

import scipy.sparse.linalg as sla
shift = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0625
M = KK + np.diag(Sbar) + np.diag(shift * Dbar)
w, Q = np.linalg.eigh(M)
Mh = np.einsum('...ab,...b,...cb->...ac', Q, w ** -0.5, Q.conj())
def half(r):
    f = np.zeros((N, N, N, 3)); f[xyz[:, 0], xyz[:, 1], xyz[:, 2]] = r.reshape(-1, 3)
    F = np.stack([np.fft.fftn(f[..., a]) for a in range(3)], -1)
    Z = np.einsum('...ab,...b->...a', Mh, F)
    z = np.stack([np.fft.ifftn(Z[..., a]).real for a in range(3)], -1)
    return z[xyz[:, 0], xyz[:, 1], xyz[:, 2]].reshape(-1)
op = sla.LinearOperator((U, U), matvec=lambda y: half(A @ half(y)), dtype=float)
kk = np.fft.fftfreq(N) * N
kmag = np.sqrt(sum(k ** 2 for k in np.meshgrid(kk, kk, kk, indexing="ij")))
CV = C
def describe(tag, lam, y):
    x = half(y); x /= np.linalg.norm(x)
    f = np.zeros((N, N, N, 3)); f[xyz[:, 0], xyz[:, 1], xyz[:, 2]] = x.reshape(-1, 3)
    F = np.stack([np.fft.fftn(f[..., a]) for a in range(3)], -1)
    e = (abs(F) ** 2).sum(-1); e /= e.sum()
    shells = [e[(kmag >= lo) & (kmag < hi)].sum() for lo, hi in [(0, 1.5), (1.5, 3), (3, 5), (5, 7), (7, 99)]]
    # longitudinal fraction: k . F / |k|
    kv = np.stack(np.meshgrid(kk, kk, kk, indexing="ij"), -1)
    lon = (abs((kv * F).sum(-1)) ** 2 / np.maximum((kv ** 2).sum(-1), 1e-30)).sum() / (abs(F) ** 2).sum()
    curl = x @ (C.T @ (Vw * (C @ x))); scr = x @ (S * x)
    print(f"{tag} lambda={lam:.4g} shells(|k|<1.5,<3,<5,<7,>=7)={np.round(shells,3)} longitudinal={lon:.3f} curl/screen={curl/scr:.3g}", flush=True)
hi = sla.eigsh(op, k=4, which="LA", tol=1e-6)
lo = sla.eigsh(op, k=4, which="SA", tol=1e-6, maxiter=20000)
print("kappa", hi[0].max() / lo[0].min())
for l, v in zip(hi[0], hi[1].T): describe("high", l, v)
for l, v in zip(lo[0], lo[1].T): describe("low ", l, v)
