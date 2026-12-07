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

# gradient-like bases G (U x n)
offs = np.argwhere(np.abs(gk).sum(-1) > 0)
def Gbar():
    R, Cc, Vv = [], [], []
    for o in offs:
        t = (xyz + o) % N
        k = owner_of[t[:, 0] + N * (t[:, 1] + N * t[:, 2])]
        for a in range(3):
            R.append(3 * np.arange(n) + a); Cc.append(k); Vv.append(np.full(n, gk[tuple(o)][a]))
    return sp.csr_matrix((np.concatenate(Vv), (np.concatenate(R), np.concatenate(Cc))), shape=(U, n))
def Grow():
    # (G phi)_i = sum_j g_ij phi_j using the jittered curl coefficients
    R, Cc, Vv = [], [], []
    for a in range(3):
        R.append(3 * i + a); Cc.append(j); Vv.append(g[:, a])
    return sp.csr_matrix((np.concatenate(Vv), (np.concatenate(R), np.concatenate(Cc))), shape=(U, n))
Dfull = D + S
x = np.random.default_rng(2).standard_normal(U)
for _ in range(40):
    x /= np.linalg.norm(x); y = (A @ x) / Dfull; lamJ = x @ y * 1.0; x = y
lamJ = np.linalg.norm(x) * 1.05
def smooth(G, k):
    G = G.tocsc().astype(float)
    for _ in range(k):
        G = G - sp.diags(1 / (lamJ * Dfull)) @ (A @ G)
    return G
def aux_solver(G):
    G = sp.csr_matrix(G)
    As = (G.T @ A @ G).toarray()
    As = (As + As.T) / 2
    w, Q = np.linalg.eigh(As)
    keep = w > 1e-12 * w.max()
    inv = (Q[:, keep] / w[keep]) @ Q[:, keep].T
    return lambda r: G @ (inv @ (G.T @ r))
cand = sys.argv[3].split(",")
shift = float(sys.argv[2])
F = fourier(shift)
for c in cand:
    name, k = c.split(":"); k = int(k)
    G0 = Gbar() if name == "bar" else Grow()
    G = smooth(G0, k)
    rel = np.linalg.norm((C @ G).toarray() if sp.issparse(C @ G) else C @ G) / sp.linalg.norm(G)
    X = aux_solver(G)
    def P(r):
        z = F(r); z = z + X(r - A @ z); return z + F(r - A @ z)
    def P2(r):
        z = X(r); z = z + F(r - A @ z); return z + X(r - A @ z)
    it1, res1 = 0, 0.0; it2, res2 = pcg(P2, b)
    print(f"N={N} shift={shift} G={name} smooth={k} |CG|/|G|={rel:.3f}  F-X-F {it1} ({res1:.1e})  X-F-X {it2} ({res2:.1e})", flush=True)
