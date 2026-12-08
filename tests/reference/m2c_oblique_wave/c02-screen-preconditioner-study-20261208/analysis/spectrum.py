import sys, numpy as np, scipy.linalg as sl
d = sys.argv[1]
cells = np.fromfile(f"{d}/cells.f64").reshape(-1, 8)
n = len(cells); U = 3 * n
def load(name): return np.fromfile(f"{d}/{name}.f64").reshape(U, U).T
C, A = load("curl"), load("normal")
Mi_exact, Mi_shift = load("fourier_exact_inverse"), load("fourier_shift_inverse")
S = cells[:, 0:3].reshape(-1); D = cells[:, 3:6].reshape(-1); V = cells[:, 6]
Vw = np.repeat(V, 3)
K = np.sqrt(Vw)[:, None] * C
sv = np.linalg.svd(K, compute_uv=False)
print("asymmetry A", np.abs(A - A.T).max() / np.abs(A).max())
print("curl singular values: max %.4e" % sv.max())
for t in (1e-12, 1e-8, 1e-4, 1e-2, 0.05, 0.1, 0.2):
    print("  sv/max < %-6g : %d of %d" % (t, (sv < t * sv.max()).sum(), U))
ev = np.linalg.eigvalsh((A + A.T) / 2)
s = S.mean()
print("normal eig min %.4e max %.4e  mean screen %.4e" % (ev.min(), ev.max(), s))
for f in (1.5, 2, 4, 10, 100):
    print("  eig < %g*screen: %d" % (f, (ev < f * s).sum()))
for name, Mi in (("exact", Mi_exact), ("shift1/16", Mi_shift)):
    Mi = (Mi + Mi.T) / 2
    L = np.linalg.cholesky(Mi)
    g = np.linalg.eigvalsh(L.T @ A @ L)
    q = np.quantile(g, [0, .01, .05, .5, .95, .99, 1])
    print("M^-1 A %-9s kappa %.2f  quantiles %s" % (name, g.max() / g.min(), " ".join("%.3g" % x for x in q)))
Dj = np.diag(1 / (D + S))
g = np.sort(np.linalg.eigvals(Dj @ A).real)
print("Jacobi kappa %.2f min %.3g max %.3g" % (g.max() / g.min(), g.min(), g.max()))
