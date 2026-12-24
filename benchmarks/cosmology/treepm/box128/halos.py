"""Friends-of-friends groups. usage: halos.py OUT.npz [--check] STATE A ..."""
import sys, numpy as np, numba as nb
from today import read, BOX, COUNT
LINK = 0.2 * BOX / 128

@nb.njit
def root(up, i):
    while up[i] != i:
        up[i] = up[up[i]]; i = up[i]
    return i

@nb.njit
def groups(x, box, link, m):
    n = len(x); cell = np.empty(n, np.int64)
    for i in range(n):
        c = 0
        for k in range(3): c = c * m + min(int(x[i, k] / box * m), m - 1)
        cell[i] = c
    first = np.zeros(m**3 + 1, np.int64)
    for c in cell: first[c + 1] += 1
    for c in range(m**3): first[c + 1] += first[c]
    at = first[:-1].copy(); order = np.empty(n, np.int64)
    for i in range(n): order[at[cell[i]]] = i; at[cell[i]] += 1
    p = x[order]; up = np.arange(n)
    for a in range(m):
      for b in range(m):
        for c in range(m):
          h = (a * m + b) * m + c
          if first[h] == first[h + 1]: continue
          for da in range(-1, 2):
            for db in range(-1, 2):
              for dc in range(-1, 2):
                if (da, db, dc) < (0, 0, 0): continue
                g = (((a + da) % m) * m + (b + db) % m) * m + (c + dc) % m
                for i in range(first[h], first[h + 1]):
                  for j in range(i + 1 if g == h else first[g], first[g + 1]):
                    ri, rj = root(up, i), root(up, j)
                    if ri == rj: continue
                    s = 0.0
                    for k in range(3):
                      d = abs(p[i, k] - p[j, k]); d = min(d, box - d); s += d * d
                    if s <= link * link: up[max(ri, rj)] = min(ri, rj)
    out = np.empty(n, np.int64)
    for i in range(n): out[order[i]] = root(up, i)
    return out

args = sys.argv[2:]; check = args[0] == "--check"; args = args[check:]
out = {}
for path, a in zip(args[::2], args[1::2]):
    x = read(path)[2]; label = groups(x, BOX, LINK, 512)
    size = np.sort(np.unique(label, return_counts=True)[1])[::-1]
    print(a, "groups of at least 32:", int((size >= 32).sum()), "largest", size[:3], flush=True)
    if check:
        from scipy.spatial import cKDTree
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        q = cKDTree(x, boxsize=BOX).query_pairs(LINK, output_type="ndarray")
        k, other = connected_components(coo_matrix((np.ones(len(q), bool), (q[:, 0], q[:, 1])), shape=(len(x),) * 2), directed=False)
        print("same sizes as SciPy:", np.array_equal(size, np.sort(np.bincount(other))[::-1]), k)
    out[f"a{float(a):.6f}"] = size[size >= 20]
np.savez_compressed(sys.argv[1], **out)
