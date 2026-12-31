//! Test-only jump treatment using a second moment of current magnetic samples.
use super::*;

pub(super) enum Moments {
    None,
    Local(Vec<Tensor3>),
    Global(Tensor3),
}

fn outer(b: Vec3) -> Tensor3 {
    b.map(|x| b.map(|y| x * y))
}

fn sum(a: Tensor3, b: Tensor3) -> Tensor3 {
    std::array::from_fn(|k| add(a[k], b[k]))
}

impl Moments {
    pub(super) fn new(part: Part, mesh: &OperatorMesh3, field: &[Vec3]) -> Self {
        match part {
            Part::Global => Self::Global(field.iter().copied().map(outer).fold([[0.; 3]; 3], sum)),
            Part::Local => {
                let mut cells: Vec<_> = field.iter().copied().map(outer).collect();
                for f in mesh.face_endpoints() {
                    let (i, j) = (f.left, f.right.unwrap());
                    cells[i] = sum(cells[i], outer(field[j]));
                    cells[j] = sum(cells[j], outer(field[i]));
                }
                Self::Local(
                    mesh.face_endpoints()
                        .map(|f| sum(cells[f.left], cells[f.right.unwrap()]))
                        .collect(),
                )
            }
            _ => Self::None,
        }
    }

    pub(super) fn at(&self, face: usize) -> Option<Tensor3> {
        match self {
            Self::None => None,
            Self::Global(c) => Some(*c),
            Self::Local(c) => Some(c[face]),
        }
    }
}

// Sum of outer products of n × (B_i × B_j) over unordered pairs.
// Evaluate the second moment once, without traversing all pairs.
pub(super) fn project(c: Tensor3, n: Vec3, delta: Vec3) -> Vec3 {
    let v = c.map(|r| dot(r, n));
    let a = dot(n, v);
    let scale = c[0][0] + c[1][1] + c[2][2];
    let trace = a * scale - dot(v, v);
    if trace <= 64. * f64::EPSILON * scale * scale {
        return [0.; 3];
    }
    let b = dot(v, delta);
    std::array::from_fn(|k| (a * dot(c[k], delta) - v[k] * b) / trace)
}

#[test]
fn explicit_pairs() {
    let fields = [[1., 2., 3.], [-1., 5., 0.], [2., -3., 4.], [-1., 3., 1.]];
    let delta = [2., 5., -1.];
    let n = [0., 1., 0.];
    let mut total = [0.; 3];
    let mut size = 0.;
    for (i, &a) in fields.iter().enumerate() {
        for &b in &fields[..i] {
            let t = cross(n, cross(a, b));
            total = axpy(total, dot(t, delta), t);
            size += dot(t, t);
        }
    }
    let test = |field: [Vec3; 4], n, delta| {
        project(
            field.into_iter().map(outer).fold([[0.; 3]; 3], sum),
            n,
            delta,
        )
    };
    let value = test(fields, n, delta);
    assert_eq!(value, total.map(|x| x / size));
    assert_eq!(dot(n, value), 0.);
    let rotate = |[x, y, z]: Vec3| [z, x, y];
    assert_eq!(
        rotate(value),
        test(fields.map(rotate), rotate(n), rotate(delta))
    );
    assert_eq!(value, test(fields.map(|b| b.map(|v| -2. * v)), n, delta));
}

#[test]
fn singular_plane() {
    for v in [[0.; 3], [1., 2., 3.]] {
        assert_eq!(project(outer(v), [1., 0., 0.], [0., 1., 1.]), [0.; 3]);
    }
    let c = sum(outer([1., 0., 0.]), outer([0., 1., 0.]));
    assert_eq!(project(c, [0., 0., 1.], [2., 3., 4.]), [0.; 3]);
    assert_eq!(project(c, [1., 0., 0.], [2., 3., 4.]), [0., 3., 0.]);
}
