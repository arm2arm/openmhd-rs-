import sys, numpy as np, scipy.linalg as sl
d = sys.argv[1]; radius = int(sys.argv[2]); per = int(sys.argv[3]) if len(sys.argv) > 3 else 1
cells = np.fromfile(f"{d}/cells.f64").reshape(-1, 8)
n = len(cells); U = 3 * n; N = round(n ** (1/3))
def load(name): return np.fromfile(f"{d}/{name}.f64").reshape(U, U).T
C, A = load("curl"), load("normal"); A = (A + A.T) / 2
Mi = load("fourier_exact_inverse"); Mi = (Mi + Mi.T) / 2
S = cells[:, 0:3].reshape(-1); Dg = cells[:, 3:6].reshape(-1); slot = cells[:, 7].astype(int)
xyz = np.stack([slot % N, slot // N % N, slot // N // N], 1)
owner_of = np.empty(n, int); owner_of[slot] = np.arange(n)
# curl stencil radius in lattice offsets
rad = 0
for i in range(0, n, 37):
    js = np.nonzero(np.abs(C[3*i:3*i+3]).sum(0))[0] // 3
    off = (xyz[js] - xyz[i] + N // 2) % N - N // 2
    rad = max(rad, np.abs(off).max())
print("curl stencil lattice radius", rad)
cols = []
rq = []
for i in range(n):
    off = np.array([(a, b, c) for a in range(-radius, radius + 1) for b in range(-radius, radius + 1) for c in range(-radius, radius + 1)])
    t = (xyz[i] + off) % N
    patch = np.unique(owner_of[t[:, 0] + N * (t[:, 1] + N * t[:, 2])])
    idx = (3 * patch[:, None] + np.arange(3)).reshape(-1)
    w, v = sl.eigh(A[np.ix_(idx, idx)], np.diag(S[idx]), subset_by_index=[0, per - 1])
    for k in range(per):
        col = np.zeros(U); col[idx] = v[:, k]; cols.append(col); rq.append(w[k] / 1.0)
G = np.array(cols).T
rq = np.array(rq)
print("local minimizers Rayleigh A/S: min %.3f median %.3f max %.3f" % (rq.min(), np.median(rq), rq.max()))
ev, vec = np.linalg.eigh(A); s = S.mean(); low = vec[:, ev < 2 * s]
Q, R = np.linalg.qr(G)
rank = (np.abs(np.diag(R)) > 1e-10 * np.abs(np.diag(R)).max()).sum()
cap = np.linalg.norm(Q[:, :rank].T @ low, axis=0) ** 2
print("near-kernel(%d) captured mean %.3f min %.3f, basis rank %d" % (low.shape[1], cap.mean(), cap.min(), rank))
Dfull = Dg + S
lam = np.linalg.eigvalsh(np.diag(Dfull ** -.5) @ A @ np.diag(Dfull ** -.5)).max()
def kappa(B, name):
    B = (B + B.T) / 2
    w = np.linalg.eigvals(B @ A).real
    print("%-36s kappa %.2f  [%.3g, %.3g]" % (name, w.max() / w.min(), w.min(), w.max()))
aux = G @ np.linalg.pinv(G.T @ A @ G) @ G.T
Jac = np.diag(1 / Dfull) / lam
kappa(Mi + aux, "Mfft + local aux (exact)")
kappa(Jac + aux, "Jacobi + local aux (exact)")
kappa(Jac + aux + Mi, "Jacobi + Mfft + local aux (exact)")
