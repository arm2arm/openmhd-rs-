import sys, numpy as np, scipy.linalg as sl
d = sys.argv[1]
cells = np.fromfile(f"{d}/cells.f64").reshape(-1, 8)
n = len(cells); U = 3 * n; N = round(n ** (1/3))
def load(name): return np.fromfile(f"{d}/{name}.f64").reshape(U, U).T
C, A = load("curl"), load("normal"); A = (A + A.T) / 2
Mi = load("fourier_exact_inverse"); Mi = (Mi + Mi.T) / 2
M = np.linalg.inv(Mi); M = (M + M.T) / 2
S = cells[:, 0:3].reshape(-1); Dg = cells[:, 3:6].reshape(-1); V = cells[:, 6]; slot = cells[:, 7].astype(int)
xyz = np.stack([slot % N, slot // N % N, slot // N // N], 1)
w, X = sl.eigh(A, M)
print("generalized eig range", w.min(), w.max())
Vw = np.repeat(V, 3)
# lattice Fourier content: map owner field to slot grid
def spectrum(x):
    f = np.zeros((N, N, N, 3))
    f[xyz[:, 0], xyz[:, 1], xyz[:, 2]] = x.reshape(-1, 3)
    F = np.fft.fftn(f, axes=(0, 1, 2))
    k = np.fft.fftfreq(N) * N
    K = np.stack(np.meshgrid(k, k, k, indexing='ij'), -1)
    kk = np.abs(K).max(-1)  # lattice max-norm wavenumber
    P = (np.abs(F) ** 2).sum(-1)
    return kk, P, F, K
def describe(x, tag):
    x = x / np.linalg.norm(x)
    kk, P, F, K = spectrum(x)
    mean_k = (kk * P).sum() / P.sum()
    # longitudinal fraction relative to continuous wavevector direction
    kn = np.linalg.norm(K, axis=-1, keepdims=True); kn[kn == 0] = 1
    long = (np.abs((F * (K / kn)).sum(-1)) ** 2).sum() / (np.abs(F) ** 2).sum()
    curl_energy = (C @ x) @ (Vw * (C @ x)); screen = x @ (S * x)
    print("%-10s lattice |k| mean %.2f of %d  longitudinal %.2f  curl/screen %.2f  Ax/Mx %.3g" %
          (tag, mean_k, N // 2, long, curl_energy / screen, (x @ A @ x) / (x @ M @ x)))
for j in list(range(4)) + list(range(len(w) - 4, len(w))):
    describe(X[:, j], "eig %.3g" % w[j])
