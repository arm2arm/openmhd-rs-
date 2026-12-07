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
def patches(radius, stride):
    out = []
    o = np.array([(a, b, c) for a in range(-radius, radius + 1) for b in range(-radius, radius + 1) for c in range(-radius, radius + 1)])
    for centre in np.argwhere(np.ones((N // stride,) * 3)) * stride:
        t = (centre + o) % N
        p = np.unique(owner_of[t[:, 0] + N * (t[:, 1] + N * t[:, 2])])
        out.append((3 * p[:, None] + np.arange(3)).reshape(-1))
    return out
def schwarz(radius, stride):
    ps = patches(radius, stride)
    factors = [(idx, sl.cho_factor(A[idx][:, idx].toarray())) for idx in ps]
    def apply(r):
        z = np.zeros(U)
        for idx, f in factors:
            z[idx] += sl.cho_solve(f, r[idx])
        return z
    # damping from the largest eigenvalue of B A by power iteration
    x = np.random.default_rng(1).standard_normal(U)
    for _ in range(30):
        x /= np.linalg.norm(x); y = apply(A @ x); lam = x @ y; x = y
    return lambda r: apply(r) / (1.05 * lam)
def pcg(prec, b, cap=20000):
    x = np.zeros(U); r = b.copy(); z = prec(r); p = z.copy(); rz = r @ z; nb = np.linalg.norm(b); applies = 0
    for it in range(1, cap + 1):
        q = A @ p; alpha = rz / (p @ q); x += alpha * p; r -= alpha * q
        if np.linalg.norm(r) <= 1e-11 * nb:
            return it, np.linalg.norm(b - A @ x) / nb
        z = prec(r); rzn = r @ z; p = z + (rzn / rz) * p; rz = rzn
    return cap, np.nan
rng = np.arange(n)
defect = np.stack([((13 * rng * (k + 1) + 37 * k) % 97) / 64. - 0.75 for k in range(3)], 1).reshape(-1)
b = C.T @ (Vw * defect)
cache = {}
for v in variants:
    t = time.time()
    kind, *par = v.split(":")
    q = 0.0
    if kind.endswith("q"):
        q = float(par[-1]); par = par[:-1]; kind = kind[:-1]
    if kind == "fft":
        P = fourier(float(par[0]), q)
    elif kind == "mult":
        shift, radius, stride = float(par[0]), int(par[1]), int(par[2])
        key = (radius, stride)
        if key not in cache: cache[key] = schwarz(radius, stride)
        Sm, F = cache[key], fourier(shift, q)
        def P(r, Sm=Sm, F=F):
            z = Sm(r); z = z + F(r - A @ z); return z + Sm(r - A @ z)
    elif kind == "add":
        shift, radius, stride = float(par[0]), int(par[1]), int(par[2])
        key = (radius, stride)
        if key not in cache: cache[key] = schwarz(radius, stride)
        Sm, F = cache[key], fourier(shift, q)
        P = lambda r, Sm=Sm, F=F: Sm(r) + F(r)
    it, res = pcg(P, b)
    print(f"  {v:16s} iterations {it:5d} true residual {res:.2e}  ({time.time()-t:.1f}s)", flush=True)
