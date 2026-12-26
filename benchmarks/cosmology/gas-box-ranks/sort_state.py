"""Sort the rows of a stored box along a Hilbert curve: IN OUT."""
import sys, numpy as np
w = np.fromfile(sys.argv[1], '<f8'); n, m = int(w[4]), int(w[5]); B = 21
def hilbert(x):
    X = [np.minimum((x[:, k] / 50.0 * 2**B).astype(np.uint64), 2**B - 1) for k in range(3)]
    M = np.uint64(1 << (B - 1)); Q = M
    while Q > 1:                                 # Skilling 2004
        P = Q - np.uint64(1)
        for i in range(3):
            hit = (X[i] & Q) != 0
            t = np.where(hit, 0, (X[0] ^ X[i]) & P).astype(np.uint64)
            X[0] = np.where(hit, X[0] ^ P, X[0] ^ t); X[i] = X[i] ^ t
        Q = Q >> np.uint64(1)
    for i in (1, 2): X[i] = X[i] ^ X[i-1]
    t = np.zeros_like(X[0]); Q = M
    while Q > 1:
        t = np.where((X[2] & Q) != 0, t ^ (Q - np.uint64(1)), t); Q = Q >> np.uint64(1)
    X = [v ^ t for v in X]; key = np.zeros_like(t)
    for b in range(B - 1, -1, -1):
        for i in range(3): key = (key << np.uint64(1)) | ((X[i] >> np.uint64(b)) & np.uint64(1))
    return key
c = w[6:6+16*n].reshape(n, 16); d = w[6+16*n:6+16*n+7*m].reshape(m, 7); rest = w[6+16*n+7*m:]
c = c[np.argsort(hilbert(c[:, :3]), kind='stable')]; d = d[np.argsort(hilbert(d[:, 1:4]), kind='stable')]
j = np.linalg.norm(np.diff(c[:, :3], axis=0), axis=1); print(n, m, rest.size, 'median step', np.median(j), 'mean spacing', 50/n**(1/3))
np.concatenate([w[:6], c.ravel(), d.ravel(), rest]).tofile(sys.argv[2])
