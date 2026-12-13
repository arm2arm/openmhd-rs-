"""Independent tetrahedral sampling and a NumPy periodic particle mesh."""
import numpy as np


def require(ok, message):
    if not ok:
        raise ValueError(message)


def peak(values):
    return float(np.max(np.abs(values)))


def tetra_rules():
    """Equal-volume octasection. Split the middle octahedron on AB to CD."""
    a, b, c, d = np.eye(4)
    ab, ac, ad = (a+b)/2, (a+c)/2, (a+d)/2
    bc, bd, cd = (b+c)/2, (b+d)/2, (c+d)/2
    children = np.array([[a, ab, ac, ad], [b, ab, bc, bd],
                         [c, ac, bc, cd], [d, ad, bd, cd],
                         [ab, cd, ac, ad], [ab, cd, ad, bd],
                         [ab, cd, bd, bc], [ab, cd, bc, ac]])
    require(peak(np.abs(np.linalg.det(children))-1/8) < 1e-14, "tetrahedron division")
    # Four equal weights, with mean 1/4, diagonal second moment 1/10,
    # and off-diagonal second moment 1/20 in barycentric coordinates.
    q = np.eye(4)/np.sqrt(5) + (1-1/np.sqrt(5))/4
    for level in range(3):
        require(peak(q.T @ q/len(q)-(np.eye(4)+1)/20) < 1e-14, "tetrahedron moments")
        yield q[:, 1:]
        if level != 2:
            q = (q @ children).reshape(-1, 4)


def sample(weights, owner, triangles, gas, n):
    # Rebuild generator-to-face tetrahedra without cutting any PM planes.
    count = len(gas)
    d = np.linalg.det(triangles)/6
    require(d.min() >= -1e-16, "negative oriented volume")
    volumes = np.bincount(owner, d, minlength=count)
    require(peak(volumes-gas[:, 6]) < 1e-12, "fan volume")
    centroid = np.zeros((count, 3))
    np.add.at(centroid, owner, triangles.sum(axis=1)*(0.25*d[:, None]))
    require(peak(centroid/volumes[:, None]-gas[:, 3:6]) < 1e-12, "fan centroid")
    x = (weights @ triangles + gas[owner, None, :3]).reshape(-1, 3)
    scale = np.repeat(d/volumes[owner]/len(weights), len(weights))
    return cic(n, x, np.repeat(owner, len(weights)), scale, count)


def cic(n, pos, owner=None, scale=None, count=None):
    if owner is None:
        count = len(pos)
        owner = np.arange(count)
        scale = np.ones(count)
    # Node order is x-fastest in the Rust archive.
    u = n*(pos % 1)
    left = np.floor(u).astype(np.int64)
    t = u-left
    axes = [(left[:, k] % n * n**k, (left[:, k]+1) % n * n**k) for k in range(3)]
    result = np.zeros(count*n**3)
    for corner in range(8):
        index, mass = owner*n**3, scale.copy()
        for k in range(3):
            bit = (corner >> k) & 1
            index += axes[k][bit]
            mass *= t[:, k] if bit else 1-t[:, k]
        result += np.bincount(index, mass, minlength=len(result))
    out = result.reshape(count, -1)
    require(peak(out.sum(axis=1)-1) < 1e-11, "sample weights")
    return out


class Mesh:
    def __init__(self, n):
        self.n = n
        f = np.fft.fftfreq(n, 1/n)*2*np.pi
        k = np.array(np.meshgrid(f, f, f, indexing="ij"))[::-1]
        k2 = np.sum(k*k, axis=0)
        k2[0, 0, 0] = np.inf
        self.kernel = -4*np.pi/k2
        k[np.abs(k) == abs(f[n//2])] = 0
        self.gradient = -1j*k
        self.green = np.fft.ifftn(self.kernel).real*n**3

    def solve(self, rows, masses):
        n = self.n
        total = (masses @ rows).reshape(n, n, n)
        freq = self.kernel*np.fft.fftn(total)
        phi = np.fft.ifftn(freq).real.ravel()*n**3
        g = np.fft.ifftn(self.gradient*freq, axes=(1, 2, 3)).real.reshape(3, -1)*n**3
        return rows @ g.T, rows @ phi

    def particle_self(self, rows, masses):
        # Use the actual eight (or fewer) occupied grid nodes and their
        # periodic Green matrix. No gas diagonal is removed.
        out = []
        for row, m in zip(rows, masses):
            ids = np.flatnonzero(row)
            indices = np.array(np.unravel_index(ids, self.green.shape))
            matrix = self.green[tuple(indices[:, :, None]-indices[:, None, :])]
            out.append(m*(row[ids] @ matrix @ row[ids]))
        return np.array(out)


def force_comparisons(mesh, gas, dark, triangles, owner, rows, force, masses):
    count = len(gas)
    values = {}
    trial = cic(mesh.n, gas[:, :3]+gas[:, 3:6])
    rules = tetra_rules()
    for key in ("centroid", "4", "32", "256"):
        if key != "centroid":
            trial = sample(next(rules), owner, triangles, gas, mesh.n)
        g, _ = mesh.solve(np.concatenate((trial, dark)), masses)
        err = g-force
        values[key] = [
            float(np.sqrt(np.mean(np.sum(r*r, axis=1))))
            for r in (err[:count], err[count:])
        ] + [float(np.mean(np.abs(trial-rows).sum(axis=1)))]
    return values
