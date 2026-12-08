import sys, numpy as np, scipy.linalg as sl
d = sys.argv[1]
cells = np.fromfile(f"{d}/cells.f64").reshape(-1, 8)
n = len(cells); U = 3 * n; N = round(n ** (1/3))
def load(name): return np.fromfile(f"{d}/{name}.f64").reshape(U, U).T
A = load("normal"); A = (A + A.T) / 2
out = {}
for nm in ("fourier_exact_inverse", "fourier_shift_inverse"):
    Mi = load(nm); out[nm] = (Mi + Mi.T) / 2
S = cells[:, 0:3].reshape(-1); Dg = cells[:, 3:6].reshape(-1); slot = cells[:, 7].astype(int)
xyz = np.stack([slot % N, slot // N % N, slot // N // N], 1)
owner_of = np.empty(n, int); owner_of[slot] = np.arange(n)
def patches(radius, stride):
    res = []
    for c in np.argwhere(np.ones((N // stride,) * 3)) * stride:
        off = np.array([(a, b, e) for a in range(-radius, radius + 1) for b in range(-radius, radius + 1) for e in range(-radius, radius + 1)])
        t = (c + off) % N
        p = np.unique(owner_of[t[:, 0] + N * (t[:, 1] + N * t[:, 2])])
        res.append((3 * p[:, None] + np.arange(3)).reshape(-1))
    return res
def schwarz(ps):
    B = np.zeros((U, U))
    for idx in ps:
        B[np.ix_(idx, idx)] += np.linalg.inv(A[np.ix_(idx, idx)])
    return B
def kappa(BA, name):
    w = np.linalg.eigvals(BA).real
    print("%-46s kappa %8.2f  [%.3g, %.3g]" % (name, w.max() / w.min(), w.min(), w.max()))
    return w
I = np.eye(U)
for radius, stride in ((0, 1), (1, 2), (1, 1), (2, 2)):
    ps = patches(radius, stride)
    Bs = schwarz(ps)
    lam = np.linalg.eigvals(Bs @ A).real.max()
    Bs = Bs / lam  # damped so the smoother is contractive
    tag = f"r{radius}s{stride}"
    kappa(Bs @ A, f"Schwarz {tag} alone")
    for nm, Mi in out.items():
        short = "exact" if "exact" in nm else "shift"
        kappa((Bs + Mi) @ A, f"Schwarz {tag} + Mfft {short} (additive)")
        # symmetric multiplicative: E = (I - Bs A)(I - Mi A)(I - Bs A); B A = I - E
        E = (I - Bs @ A) @ (I - Mi @ A) @ (I - Bs @ A)
        kappa(I - E, f"Schwarz {tag} * Mfft {short} * Schwarz")
