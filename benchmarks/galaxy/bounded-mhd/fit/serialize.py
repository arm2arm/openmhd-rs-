"""Static packet serialization only. No solves, geometry clipping or oracle imports."""

from itertools import product
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
AXES = 'xyz'
SIDES = ('lo', 'hi')
P1 = ['000', '100', '010', '001']
P2 = P1 + ['200', '020', '002', '110', '101', '011']
P3 = P1 + ['200', '110', '101', '020', '011', '002',
           '300', '210', '201', '120', '111', '102', '030', '021', '012', '003']
BASIS = {'1': P1, '2': P2, '3': P3}
# Index k is the literal o^k/k! in the restriction of a factorial monomial.
AT_WALL = {
    '-1/8': ['1', '-1/8', '1/128', '-1/3072'],
    '-1/2': ['1', '-1/2', '1/8', '-1/48'],
    '1/2': ['1', '1/2', '1/8', '1/48'],
    '-1': ['1', '-1', '1/2', '-1/6'],
    '1': ['1', '1', '1/2', '1/6'],
}


def save(name, value):
    path = HERE / name
    # One record per line for large indexed catalogues.
    text = ',\n'.join('  ' + json.dumps(k) + ': ' + json.dumps(v, separators=(',', ':'))
                       for k, v in sorted(value.items()))
    path.write_text('{\n' + text + '\n}\n', encoding='ascii')


def cell_id(index):
    return f'bf17000000000001{index + 1:016x}'


def grid(kind):
    # All lengths and positions are exact binary fractions.
    # Per-axis records are (generator, centroid, lower edge, upper edge).
    regular = [('1/4', '1/4', '0', '1/2'), ('3/4', '3/4', '1/2', '1')]
    central = [('1/4', '1/4', '1/8', '3/8'), ('1/2', '1/2', '3/8', '5/8'),
               ('3/4', '3/4', '5/8', '7/8')]
    graded = [('1/32', '1/32', '0', '1/16'), ('3/32', '5/16', '1/16', '9/16')]
    axes = {'unit8': [regular] * 3, 'graded8': [graded, regular, regular],
            'cube27': [central] * 3}[kind]
    points = list(product(*(range(len(axis)) for axis in axes)))
    # Lexicographic coordinates and CellId order deliberately differ.
    ids = {p: cell_id((5 * i + 3) % len(points)) for i, p in enumerate(points)}
    cells = []
    for p in points:
        small = kind == 'graded8' and p[0] == 0
        h, volume = ('1/4', '1/64') if small or kind == 'cube27' else ('1/2', '1/8')
        entries = [axis[j] for axis, j in zip(axes, p)]
        centre = [e[1] for e in entries]
        neighbours, planes = [], []
        for a in range(3):
            for side, step in enumerate((-1, 1)):
                q = list(p)
                q[a] += step
                if tuple(q) in ids:
                    neighbours.append(ids[tuple(q)])
                    continue
                face = centre[:]
                face[a] = entries[a][2 + side]
                offset = (('-1/8', None) if a == 0 else ('-1', '1')) if small else ('-1/2', '1/2')
                planes.append([AXES[a] + SIDES[side], offset[side], face])
        cells.append(dict(id=ids[p], generator=[e[0] for e in entries], centre=centre,
                          bounds=[e[2:] for e in entries], h=h, volume=volume,
                          neighbours=neighbours, planes=planes))
    return dict(box=[[axis[0][2], axis[-1][3]] for axis in axes], cells=cells)


def signature(planes, field, degree):
    return field + str(degree) + ':' + ','.join(key + '=' + o for key, o, _ in planes)


def design_catalogue(meshes):
    """Exact O1 inputs in factored form, from a Cartesian displacement table."""
    # Columns 0--3 are the divided powers, indexed by basis.json.
    factors = {
        '0': ['1','0','0','0'], '1': ['1','1','1/2','1/6'], '-1': ['1','-1','1/2','-1/6'],
        '2': ['1','2','2','4/3'], '-2': ['1','-2','2','-4/3'],
        '9/8': ['1','9/8','81/128','243/1024'], '-9/16': ['1','-9/16','81/512','-243/8192']
    }
    weights = {(): '1', ('1',): '1/2', ('1','1'): '1/3', ('2',): '1/5', ('2','2'): '1/9',
               ('9/8',): '64/145', ('9/8','2'): '64/401',
               ('9/16',): '256/337', ('9/16','1'): '256/593'}
    records = {'factors': factors}
    for name, mesh in meshes.items():
        n = 3 if name == 'cube27' else 2
        indices = list(product(range(n), repeat=3))
        for i, cell in zip(indices, mesh['cells']):
            rows = []
            for j, neighbour in zip(indices, mesh['cells']):
                delta = [y-x for x, y in zip(i, j)]
                if sum(map(abs, delta)) > 2:
                    continue
                d = list(map(str, delta))
                if name == 'graded8':
                    d[0] = {-1: '-9/16', 0: '0', 1: '9/8'}[delta[0]]
                    if i[0] == 0:
                        d[1:] = [{-1: '-2', 0: '0', 1: '2'}[t] for t in delta[1:]]
                w2 = weights[tuple(x.lstrip('-') for x in d if x != '0')]
                rows.append([neighbour['id'], d, w2])
            records[name + ':' + cell['id']] = sorted(rows)
    return records


def literal(planes, field, degree):
    """Transcribe plane restriction templates. Dependencies use intersection identities."""
    basis = BASIS[str(degree)]
    components = 'xyz' if field == 'A' else ['phi']
    xyz = [(AXES.index(key[0]), key, off) for key, off, _ in planes]
    rows = []
    for a, wall, off in xyz:
        for component in sorted(components, key=lambda k: k == AXES[a]):
            m = int(component == AXES[a])
            trace = 'dnAn' if m else component
            by_power = {}
            for j, power in enumerate(basis):
                v = int(power[a])
                if v < m:
                    continue
                restricted = power[:a] + '0' + power[a + 1:]
                col = components.index(component) * len(basis) + j
                by_power.setdefault(restricted, []).append([col, AT_WALL[off][v - m]])
            # At the unshifted origin, earlier value factors have nonzero
            # constant coefficients. Low Taylor rows therefore enter first.
            previous = [b for b, _, _ in xyz if b < a]
            value_count = sum(component != AXES[b] for b in previous)
            normal = next((b for b in previous if component == AXES[b]), None)
            available = degree - m - value_count
            for t, entries in by_power.items():
                order = sum(map(int, t))
                reason = None
                if order > available:
                    reason = 'value-factors'
                elif normal is not None and order == available and int(t[normal]):
                    reason = 'normal-derivative'
                rows.append([wall, trace, t, entries, reason])
    admissible = [[k, p] for k in components for p in basis
                  if all(int(p[a]) != int(k == AXES[a]) for a, _, _ in xyz)]
    return dict(raw=rows, shifted_basis=admissible)


def clouds():
    # These are graph inputs to a support unit, not purported tessellations.
    points = [[0, 0, 0], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0],
              [0, 0, 1], [0, 0, -1], [1, 1, 0], [1, 0, 1], [0, 1, 1], [-1, -1, 0]]
    out = {}
    for ring, radius in ((2, 4), (4, 6), (6, 8)):
        # Node 11 is the last required sample. 12 and 13 miss one bound each.
        data = points + [[radius, 0, 0], [radius, '1/16', 0], [0, -1, -1]]
        edges = [[j - 1, j] for j in range(1, ring)]
        edges += [[0, j] for j in range(ring, 11)]
        edges += [[ring - 1, 11], [0, 12], [11, 13]]
        out['ring' + str(ring)] = dict(points=data, edges=edges, expect='map',
                                      ids=list(range(12)), last_ring=ring)
    planar = [[x, y, 0] for x in range(-1, 3) for y in range(-1, 2)]
    planar[0], planar[4] = planar[4], planar[0]
    for name, data, why in [
        ('short', points, 'surplus'),
        ('plane', planar, 'rank'),
        ('cap', [[0, 0, 0]] + [[f'{j}/256', 0, 0] for j in range(1, 257)], 'capacity'),
        ('diameter', points, 'diameter'),
    ]:
        out[name] = dict(points=data, edges=[[0, j] for j in range(1, len(data))],
                         diameter='129/16' if name == 'diameter' else '2',
                         expect='BoundaryStencilCapacity' if why == 'capacity' else
                         'BoundaryResolutionUnresolved', reason=why)
    # A thin full-rank affine image. After column normalization x and z are nearly equal.
    out['thin'] = dict(points=[[0,0,0], [1,0,1], [-1,0,-1], [0,1,0], [0,-1,0],
                               [0,0,'1/134217728'], [0,0,'-1/134217728'], [1,1,1],
                               [1,0,'134217729/134217728'], [0,1,'1/134217728'],
                               [-1,-1,-1], [0,-1,'-1/134217728']],
                       edges=[[0,j] for j in range(1,12)],
                       expect='BoundaryResolutionUnresolved', reason='condition')
    for axis in AXES:
        out['opposite-' + axis] = dict(planes=[axis + s for s in SIDES],
                                          expect='BoundaryResolutionUnresolved', reason='opposite')
    out['all-six'] = dict(planes=[a + s for a in AXES for s in SIDES],
                           expect='BoundaryResolutionUnresolved', reason='opposite')
    return out


def main():
    save('basis.json', BASIS)
    meshes = {name: grid(name) for name in ('unit8', 'graded8', 'cube27')}
    save('meshes.json', meshes)
    save('design.json', design_catalogue(meshes))
    literals, cases = {}, {}
    for name, mesh in meshes.items():
        for i, cell in enumerate(mesh['cells']):
            planes = cell['planes']
            for field in ('A', 'phi'):
                degree = 3 if field == 'phi' and len(planes) == 3 else 2
                key = signature(planes, field, degree)
                literals[key] = literal(planes, field, degree)
                for order in ('given', 'reverse'):
                    case_id = f'fit-{name}-{i:02}-{field}-{order}'
                    cases[case_id] = dict(kind='fit', mesh=name, target=cell['id'], field=field,
                                          degree=degree, literal=key, order=order, expect='map')
                if name == 'cube27' and all(k.endswith('lo') for k, _, _ in planes):
                    for low in ([1, 2] if degree == 3 else [1]):
                        key = signature(planes, field, low)
                        literals[key] = literal(planes, field, low)
                        zero = not literals[key]['shifted_basis']
                        cases[f'diagnostic-{i:02}-{field}-p{low}'] = dict(
                            kind='fit', mesh=name, target=cell['id'], field=field, degree=low,
                            literal=key, order='given', expect='BoundaryResolutionUnresolved'
                            if zero else 'map', diagnostic=True)
        for damping in ('zero', 'variable'):
            cases['adjoint-' + name + '-' + damping] = dict(
                kind='adjoint', mesh=name, damping=damping, expect='map')
    save('constraints.json', literals)
    support = clouds()
    save('support.json', support)
    for name, rec in support.items():
        for field in ('A', 'phi'):
            cases[f'support-{name}-{field}'] = dict(
                kind='support', input=name, field=field, expect=rec['expect'])
    for name, rec in json.loads((HERE / 'controls.json').read_text()).items():
        cases['control-' + name] = dict(kind='control', input=name, expect=rec['expect'])
    for name, case in cases.items():
        case['family'] = ('B-ADJOINT' if case['kind'] == 'adjoint' or
                          name.startswith('control-column-') else 'B-FIT')
        case['command'] = f'python3 run.py reference {name} preflight.json outputs'
    save('cases.json', cases)


if __name__ == '__main__':
    main()
