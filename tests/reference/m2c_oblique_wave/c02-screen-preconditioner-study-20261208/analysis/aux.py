import sys, numpy as np
np.set_printoptions(precision=4)
d = sys.argv[1]
cells = np.fromfile(f"{d}/cells.f64").reshape(-1, 8)
n = len(cells); U = 3 * n; N = round(n ** (1/3))
def load(name): return np.fromfile(f"{d}/{name}.f64").reshape(U, U).T
C, A = load("curl"), load("normal"); A = (A + A.T) / 2
Mi = load("fourier_exact_inverse"); Mi = (Mi + Mi.T) / 2
S = cells[:, 0:3].reshape(-1); Dg = cells[:, 3:6].reshape(-1); V = cells[:, 6]; slot = cells[:, 7].astype(int)
xyz = np.stack([slot % N, slot // N % N, slot // N // N], 1)
# averaged row kernel by lattice offset
gk = np.zeros((N, N, N, 3))
for i in range(n):
    for j in range(n):
        B = C[3*i:3*i+3, 3*j:3*j+3]
        if not B.any(): continue
        g = np.array([B[2, 1], B[0, 2], B[1, 0]])
        o = tuple((xyz[j] - xyz[i]) % N)
        gk[o] += g / n
# Gbar: (G phi)_j = sum_delta gk[delta] phi_{slot_j + delta}
owner_of = np.empty(n, int); owner_of[slot] = np.arange(n)
G = np.zeros((U, n))
offs = np.argwhere(np.abs(gk).sum(-1) > 0)
for j in range(n):
    for o in offs:
        t = tuple((xyz[j] + o) % N)
        k = owner_of[t[0] + N * (t[1] + N * t[2])]
        G[3*j:3*j+3, k] += gk[tuple(o)]
print("C Gbar relative", np.linalg.norm(C @ G) / np.linalg.norm(G), " (regular should be 0)")
ev, vec = np.linalg.eigh(A)
s = S.mean()
low = vec[:, ev < 2 * s]
def capture(Gm, name):
    Q, _ = np.linalg.qr(Gm)
    cap = np.linalg.norm(Q.T @ low, axis=0) ** 2
    rq = np.einsum('ij,ij->j', Gm, A @ Gm) / np.einsum('ij,ij->j', Gm, S[:, None] * Gm)
    print("%-22s near-kernel(%d) captured mean %.3f min %.3f | Rayleigh A/S of columns median %.2f max %.2f" %
          (name, low.shape[1], cap.mean(), cap.min(), np.median(rq), rq.max()))
    return Q
capture(G, "Gbar")
Dfull = Dg + S
lam = np.linalg.eigvalsh(np.diag(Dfull ** -.5) @ A @ np.diag(Dfull ** -.5)).max()
Gs = G.copy()
for k in range(1, 4):
    Gs = Gs - (1.0 / lam) * (A @ Gs) / Dfull[:, None]
    capture(Gs, f"Gbar smoothed x{k}")
# auxiliary-space preconditioner kappa with exact sub-solves
def kappa(B, name):
    B = (B + B.T) / 2
    w = np.linalg.eigvals(B @ A).real
    print("%-40s kappa %.2f  [%.3g, %.3g]" % (name, w.max() / w.min(), w.min(), w.max()))
Jac = np.diag(1 / Dfull)
for Gm, nm in ((G, "Gbar"), (Gs, "Gbar smoothed x3")):
    As = Gm.T @ A @ Gm
    aux = Gm @ np.linalg.pinv(As) @ Gm.T
    kappa(Mi + aux, f"Mfft + {nm} exact aux")
    kappa((1/lam) * Jac + aux + Mi, f"Jacobi + Mfft + {nm} exact aux")
    kappa((1/lam) * Jac + aux, f"Jacobi + {nm} exact aux")
kappa(Mi, "Mfft alone")
