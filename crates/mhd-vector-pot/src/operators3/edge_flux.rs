//! Experimental static normal fluxes on a periodic unit cube.
use super::{CubicFaceMoments3, cross, cubic_face::metric_jets, dot, sub};
use moving_mesh::{
    parallel,
    three_d::{
        Boundary3, Vec3,
        fit::FitError3,
        operator_mesh::{MetricRadius3, OperatorFace3, OperatorMesh3},
    },
};
use std::collections::{BTreeMap, BTreeSet};

type Result<T> = std::result::Result<T, FitError3>;
type Edge = (usize, usize);

fn local(a: Vec3, b: Vec3) -> Vec3 {
    sub(a, b).map(|d| d - d.round())
}

fn ring_pairs(ring: &[usize]) -> impl Iterator<Item = Edge> + '_ {
    ring.iter()
        .copied()
        .zip(ring.iter().copied().cycle().skip(1))
}

fn check_polygon(f: OperatorFace3, ring: &[usize], vertices: &[Vec3]) -> Result<()> {
    if ring.len() < 3
        || ring.iter().any(|&v| v >= vertices.len())
        || ring.iter().collect::<BTreeSet<_>>().len() != ring.len()
    {
        return Err(FitError3::InvalidSample);
    }
    let mut area = 0.;
    let mut moment = [0.; 3];
    let mut turn = 0.;
    for (i, j) in ring_pairs(ring) {
        let a = local(vertices[i], f.centroid);
        let b = local(vertices[j], f.centroid);
        let wedge = dot(cross(a, b), f.normal);
        // Both polygon and individual edge must use one unambiguous lift.
        if a.iter().chain(sub(b, a).iter()).any(|x| x.abs() >= 0.5)
            || dot(a, f.normal).abs() > 1e-11
            || wedge <= 0.
        {
            return Err(FitError3::InvalidSample);
        }
        area += 0.5 * wedge;
        turn += wedge.atan2(dot(a, b));
        for k in 0..3 {
            moment[k] += wedge * (a[k] + b[k]) / 6.;
        }
    }
    if (turn - std::f64::consts::TAU).abs() > 1e-8
        || (area - f.area).abs() > 1e-9 * f.area + 1e-15
        || moment.iter().any(|m| m.abs() > 1e-9 * area)
    {
        return Err(FitError3::InvalidSample);
    }
    Ok(())
}

fn checked_edges(
    mesh: &OperatorMesh3,
    vertices: &[Vec3],
    polygons: &[Vec<usize>],
) -> Result<BTreeMap<Edge, usize>> {
    if polygons.len() != mesh.face_count()
        || vertices.iter().flatten().any(|x| !(0.0..1.0).contains(x))
    {
        return Err(FitError3::InvalidSample);
    }
    let mut table = BTreeMap::new();
    let mut sides = BTreeMap::new();
    for (j, ring) in polygons.iter().enumerate() {
        let f = mesh.face_at(j);
        let right = f.right.ok_or(FitError3::UnsupportedBoundary)?;
        if right == f.left {
            return Err(FitError3::InvalidSample);
        }
        check_polygon(f, ring, vertices)?;
        for (u, v) in ring_pairs(ring) {
            let next = table.len();
            let id = *table.entry((u.min(v), u.max(v))).or_insert(next);
            for (owner, forward) in [(f.left, u < v), (right, v < u)] {
                let bit = if forward { 1u8 } else { 2u8 };
                let pair = sides.entry((owner, id)).or_insert(0u8);
                if *pair & bit != 0 {
                    return Err(FitError3::DuplicateSample);
                }
                *pair |= bit;
            }
        }
    }
    if sides.values().any(|&s| s != 3) {
        return Err(FitError3::MissingNeighbour);
    }
    Ok(table)
}

struct Blend {
    centers: Vec<Vec3>,
    radii2: Vec<f64>,
    jets: Vec<[[f64; 20]; 3]>,
    bins: BTreeMap<[i32; 3], Vec<usize>>,
    size: i32,
}

fn address(x: Vec3, size: i32) -> [i32; 3] {
    x.map(|p| ((p * f64::from(size)).floor() as i32).rem_euclid(size))
}

impl Blend {
    fn new(mesh: &OperatorMesh3, samples: &[Vec3]) -> Result<Self> {
        let mut centers = Vec::new();
        let mut radii2 = Vec::new();
        let mut largest = 0.0_f64;
        for i in 0..mesh.cell_count() {
            let c = mesh.cell_at(i);
            let r = 2.5 * c.volume.cbrt();
            if r >= 0.5 || c.centroid.iter().any(|x| x.abs() >= 2.) {
                return Err(FitError3::UnsupportedBoundary);
            }
            largest = largest.max(r);
            centers.push(c.centroid);
            radii2.push(r * r);
        }
        // Bucket width is at least the largest support radius.
        let size = (1. / largest).floor() as i32;
        let mut bins = BTreeMap::<_, Vec<_>>::new();
        for (i, &x) in centers.iter().enumerate() {
            bins.entry(address(x, size)).or_default().push(i);
        }
        let shifted: Vec<_> = samples.iter().map(|&a| sub(a, samples[0])).collect();
        let jets = metric_jets(mesh, &shifted, MetricRadius3::TwoAndAHalfWidths)?;
        Ok(Self {
            centers,
            radii2,
            jets,
            bins,
            size,
        })
    }

    fn evaluate(&self, x: Vec3) -> Result<Vec3> {
        let point = CubicFaceMoments3 {
            covariance: [[0.; 3]; 3],
            third: [0.; 10],
        };
        let mut sum = [0.; 3];
        let mut mass = 0.;
        let [a, b, c] = address(x, self.size);
        // At size two, offsets -1 and +1 denote the same bucket.
        let neighbors =
            |j: i32| (0..self.size.min(3)).map(move |d| (j + d - 1).rem_euclid(self.size));
        for i in neighbors(a) {
            for j in neighbors(b) {
                for k in neighbors(c) {
                    let Some(bucket) = self.bins.get(&[i, j, k]) else {
                        continue;
                    };
                    for &index in bucket {
                        let d = local(x, self.centers[index]);
                        let q = dot(d, d) / self.radii2[index];
                        if q >= 1. {
                            continue;
                        }
                        let w = (1. - q).powi(4);
                        let basis = point.basis(d);
                        for (s, jet) in sum.iter_mut().zip(&self.jets[index]) {
                            *s += w * jet.iter().zip(basis).map(|(a, b)| a * b).sum::<f64>();
                        }
                        mass += w;
                    }
                }
            }
        }
        if mass == 0. {
            return Err(FitError3::InsufficientSamples);
        }
        Ok(sum.map(|v| v / mass))
    }
}

fn line(a: Vec3, b: Vec3, potential: impl Fn(Vec3) -> Result<Vec3>) -> Result<f64> {
    let d = local(b, a);
    let mut total = 0.;
    for (node, weight) in [
        (0.339_981_043_584_856_26, 0.652_145_154_862_546_1),
        (0.861_136_311_594_052_6, 0.347_854_845_137_453_85),
    ] {
        for t in [0.5 * (1. - node), 0.5 * (1. + node)] {
            let x = std::array::from_fn(|k| a[k] + t * d[k]);
            total += 0.5 * weight * dot(d, potential(x)?);
        }
    }
    if !total.is_finite() {
        return Err(FitError3::NonFinite);
    }
    Ok(total)
}

/// One signed integrated magnetic flux per face, outward from its left
/// cell, including the uniform field. This static diagnostic uses one
/// counterclockwise ring per face with shared periodic vertex IDs.
/// It requires short edges and compact supports on the unit torus.
/// It does not update the cell curl or the Riemann solver.
pub fn periodic_cubic_face_fluxes(
    mesh: &OperatorMesh3,
    vertices: &[Vec3],
    polygons: &[Vec<usize>],
    samples: &[Vec3],
    mean: Vec3,
) -> Result<Vec<f64>> {
    let domain = mesh.domain();
    if domain.boundary != Boundary3::Periodic || domain.anchor != [0.; 3] || domain.width != [1.; 3]
    {
        return Err(FitError3::UnsupportedBoundary);
    }
    if samples.len() != mesh.cell_count()
        || samples
            .iter()
            .flatten()
            .chain(&mean)
            .any(|x| !x.is_finite())
    {
        return Err(FitError3::InvalidSample);
    }
    let ids = checked_edges(mesh, vertices, polygons)?;
    let blend = Blend::new(mesh, samples)?;
    let mut edges = vec![(0, 0); ids.len()];
    for (&pair, &id) in &ids {
        edges[id] = pair;
    }
    let values = parallel::map(edges.len(), |i| {
        let (u, v) = edges[i];
        line(vertices[u], vertices[v], |x| blend.evaluate(x))
    })
    .into_iter()
    .collect::<Result<Vec<_>>>()?;
    let mut fluxes = Vec::with_capacity(polygons.len());
    for (j, ring) in polygons.iter().enumerate() {
        let f = mesh.face_at(j);
        let mut flux = 0.;
        for (u, v) in ring_pairs(ring) {
            let q = values[ids[&(u.min(v), u.max(v))]];
            flux += if u < v { q } else { -q };
        }
        flux += f.area * dot(f.normal, mean);
        if !flux.is_finite() {
            return Err(FitError3::NonFinite);
        }
        fluxes.push(flux);
    }
    Ok(fluxes)
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::three_d::{Domain3, Image3, fit::SampleKey3, operator_mesh::OperatorCell3};

    #[test]
    fn reversed_cubic_line_and_seam_are_exact() {
        let potential = |p: Vec3| Ok([p[0].powi(3), 0., 0.]);
        let a: Vec3 = [0.125, 0.4, 0.6];
        let b: Vec3 = [0.375, 0.5, 0.7];
        let value = (b[0].powi(4) - a[0].powi(4)) / 4.;
        assert!((line(a, b, potential).unwrap() - value).abs() < 1e-16);
        assert!((line(b, a, potential).unwrap() + value).abs() < 1e-16);
        let seam = line([0.875; 3], [0.125; 3], |_| Ok([1., 2., 3.])).unwrap();
        assert!((seam - 1.5).abs() < 1e-15);
    }

    fn cube() -> (OperatorMesh3, Vec<Vec3>, Vec<Vec<usize>>) {
        const N: usize = 6;
        let h = 1. / N as f64;
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let mut cells = Vec::new();
        let mut vertices = Vec::new();
        let mut faces = Vec::new();
        let mut polygons = Vec::new();
        let index = |[i, j, k]: [usize; 3]| ((i % N) * N + j % N) * N + k % N;
        for i in 0..N.pow(3) {
            let p = [i / (N * N), i / N % N, i % N];
            let centroid = p.map(|x| (x as f64 + 0.5) * h);
            cells.push(OperatorCell3 {
                id: SampleKey3::from_words(1, i as u64, Image3::ZERO).owner,
                centroid,
                winding: Image3::ZERO,
                volume: h.powi(3),
            });
            vertices.push(p.map(|x| x as f64 * h));
            for axis in 0..3 {
                let mut q = p;
                q[axis] += 1;
                let mut normal = [0.; 3];
                normal[axis] = 1.;
                let mut center = centroid;
                center[axis] += 0.5 * h;
                faces.push(OperatorFace3 {
                    left: i,
                    right: Some(index(q)),
                    right_image: Image3(q.map(|m| (m / N) as i64)),
                    centroid: center,
                    area: h * h,
                    normal,
                });
                let mut ring = vec![index(q)];
                q[(axis + 1) % 3] += 1;
                ring.push(index(q));
                q[(axis + 2) % 3] += 1;
                ring.push(index(q));
                q[(axis + 1) % 3] -= 1;
                ring.push(index(q));
                polygons.push(ring);
            }
        }
        (
            OperatorMesh3::from_metrics(domain, cells, faces).unwrap(),
            vertices,
            polygons,
        )
    }

    #[test]
    fn closed_periodic_fluxes_preserve_gauge_and_uniform_field() {
        let (mesh, vertices, rings) = cube();
        let mean = [0.25, -0.5, 0.125];
        let fluxes = |values: &[Vec3]| {
            periodic_cubic_face_fluxes(&mesh, &vertices, &rings, values, mean).unwrap()
        };
        let constant = fluxes(&vec![[1., 2., 3.]; mesh.cell_count()]);
        for (&q, f) in constant.iter().zip(mesh.faces()) {
            assert_eq!(q, dot(mean, f.normal) * f.area);
        }
        let samples: Vec<_> = (0..mesh.cell_count())
            .map(|i| [i % 7, i % 11, i % 5].map(|m| m as f64 / 32.))
            .collect();
        let flux = fluxes(&samples);
        let shifted: Vec<_> = samples.iter().map(|&a| sub(a, mean)).collect();
        assert_eq!(flux, fluxes(&shifted));
        assert_ne!(flux, constant);
        let mut balances = vec![0.; mesh.cell_count()];
        for (f, q) in mesh.faces().iter().zip(flux) {
            balances[f.left] += q;
            balances[f.right.unwrap()] -= q;
        }
        assert!(balances.iter().all(|q| q.abs() < 1e-14));
    }

    #[test]
    fn reject_reversed_duplicate_unpaired_and_displaced_vertices() {
        let (mesh, mut vertices, mut rings) = cube();
        rings[0].reverse();
        assert!(checked_edges(&mesh, &vertices, &rings).is_err());
        rings[0].reverse();
        let u = rings[0][0];
        rings[0][0] = rings[0][1];
        assert!(checked_edges(&mesh, &vertices, &rings).is_err());
        rings[0][0] = vertices.len();
        vertices.push(vertices[u]);
        assert!(matches!(
            checked_edges(&mesh, &vertices, &rings),
            Err(FitError3::MissingNeighbour)
        ));
        rings[0][0] = u;
        vertices[u][0] += 1e-4;
        assert!(checked_edges(&mesh, &vertices, &rings).is_err());
    }
}
