//! PM sampling only. The reciprocal short field is always integrated over
//! the current gas volumes. No short interaction is evaluated on gas sites.
use super::*;
use mhd_core::cross;
use std::{borrow::Cow, sync::Arc};

const TETS: usize = 6 * 4;
const MAX_SITES: usize = 165_888;

#[derive(Clone, Copy)]
struct Site {
    // Measured from the volume centroid in the unwrapped owner chart.
    offset: Vec3,
    weight: f64,
}

#[derive(Clone)]
pub(super) struct Sites {
    level: u32,
    // Each site has a single owner. Its row is implicit in the block index.
    initial: Option<Arc<Vec<Site>>>,
}

pub(super) struct Sampled {
    pub gas: Vec<Vec3>,
    pub dm: Vec<Vec3>,
    /// Gas quadrature sites, excluding the live particles.
    pub count: usize,
    /// Array payload at the sampled long solve. Excludes the FFT, reference
    /// solve, geometry, allocator overhead and small bookkeeping arrays.
    pub payload_bytes: usize,
    pub digest: String,
}

fn inventory(gas: &PeriodicMhd3) -> Result<()> {
    let g = gas.geometry();
    let domain = g.domain();
    check(
        domain.anchor == [0.; 3]
            && domain.width == [1.; 3]
            && domain.boundary == Boundary3::Periodic
            && g.cells().len() == N
            && gas.cells().len() == N,
        "expected the periodic unit product",
    )?;
    for (i, c) in g.cells().iter().enumerate() {
        check(
            c.generator.id.entity() == EntityId::new(1, i as u64)
                && c.incidences.len() == 6
                && g.oriented_faces(g.cell_ref(i)?)?
                    .all(|f| f.vertices().len() == 4),
            "changed gas quadrature owners or topology",
        )?;
    }
    Ok(())
}

// The four symmetric degree-two nodes on each leaf tetrahedron have
// barycentric coordinates (b+s,b,b,b) and permutations, s=1/√5.
fn sample(out: &mut Vec<Site>, tet: [Vec3; 4], level: u32, weight: f64) {
    let [a, b, c, d] = tet;
    if level == 0 {
        let s = 1. / 5_f64.sqrt();
        let base: Vec3 = from_fn(|k| (a[k] + b[k] + c[k] + d[k]) * ((1. - s) / 4.));
        for v in tet {
            out.push(Site {
                offset: from_fn(|k| base[k] + s * v[k]),
                weight: weight / 4.,
            });
        }
        return;
    }
    // Same octasection and child ordering as adaptation/volume/sample.py.
    let mid = |p: Vec3, q: Vec3| from_fn(|k| (p[k] + q[k]) / 2.);
    let (ab, ac, ad) = (mid(a, b), mid(a, c), mid(a, d));
    let (bc, bd, cd) = (mid(b, c), mid(b, d), mid(c, d));
    for child in [
        [a, ab, ac, ad],
        [b, ab, bc, bd],
        [c, ac, bc, cd],
        [d, ad, bd, cd],
        [ab, cd, ac, ad],
        [ab, cd, ad, bd],
        [ab, cd, bd, bc],
        [ab, cd, bc, ac],
    ] {
        sample(out, child, level - 1, weight / 8.);
    }
}

// inventory() has already certified six quadrilateral faces on every cell.
fn build(gas: &PeriodicMhd3, level: u32) -> Result<Vec<Site>> {
    check(level <= 2, "unsupported sampling depth")?;
    let per_owner = TETS * 4 * 8_usize.pow(level);
    check(N * per_owner <= MAX_SITES, "gas site budget")?;
    let g = gas.geometry();
    let mut sites = Vec::new();
    sites.try_reserve_exact(N * per_owner)?;
    for (i, cell) in g.cells().iter().enumerate() {
        let start = sites.len();
        let mut volume = 0.;
        for face in g.oriented_faces(g.cell_ref(i)?)? {
            let b = face.centroid_offset();
            let mut c = face.vertices().last().ok_or("missing gas face")?;
            for d in face.vertices() {
                let dv = dot(b, cross(c, d)) / 6.;
                check(dv.is_finite() && dv > 0., "invalid oriented tetrahedron")?;
                sample(&mut sites, [[0.; 3], b, c, d], level, dv);
                volume += dv;
                c = d;
            }
        }
        let row = &mut sites[start..];
        check(
            row.len() == per_owner && (volume - cell.volume).abs() <= 1e-12,
            "gas fan volume or size",
        )?;
        let mut sum = 0.;
        let mut moment = [0.; 3];
        for site in row {
            site.weight /= volume;
            sum += site.weight;
            for (k, m) in moment.iter_mut().enumerate() {
                site.offset[k] -= cell.centroid_offset[k];
                *m += site.weight * site.offset[k];
            }
        }
        check(
            (sum - 1.).abs() <= 1e-11 && norm(moment) <= 1e-12,
            "gas sample weights or first moment",
        )?;
    }
    Ok(sites)
}

fn catalog(gas: &PeriodicMhd3, dm: &[Point], sites: &[Site]) -> Result<(Vec<Point>, String)> {
    check(
        dm.len() == N
            && dm
                .iter()
                .enumerate()
                .all(|(i, p)| p.id().entity() == EntityId::new(2, i as u64)),
        "changed dark matter quadrature inventory",
    )?;
    let mut points = Vec::new();
    points.try_reserve_exact(sites.len() + dm.len())?;
    let row_len = sites.len() / N;
    for (i, row) in sites.chunks_exact(row_len).enumerate() {
        let c = &gas.geometry().cells()[i];
        let center: Vec3 = from_fn(|k| c.generator.position[k] + c.centroid_offset[k]);
        let m = gas.cells()[i].conserved[0];
        for site in row {
            let id = EntityId::new(3, points.len() as u64);
            let x = from_fn(|k| wrapped(center[k] + site.offset[k]));
            points.push(Point::from_canonical_momentum(
                ParticleId::new(id),
                m * site.weight,
                x,
                [0.; 3],
            )?);
        }
    }
    points.extend_from_slice(dm);
    // Hash the actual force input and gather weights in catalogue order.
    // The strategy is deliberately absent so identical inputs compare equal.
    let bytes = mhd_io::digest_rows(
        &[b"volume-expansion-sites-v1"],
        points.iter().enumerate(),
        |w, (j, p)| {
            let id = p.id().entity();
            let (owner, weight) = match sites.get(j) {
                Some(site) => (
                    gas.geometry().cells()[j / row_len].generator.id.entity(),
                    site.weight,
                ),
                None => (id, 1.),
            };
            for label in [owner, id] {
                w.u64(label.namespace());
                w.u64(label.counter());
            }
            w.float(weight);
            w.float(p.mass());
            w.floats(&p.position());
        },
    );
    let mut digest = String::new();
    for byte in bytes {
        write!(digest, "{byte:02x}")?;
    }
    Ok((points, digest))
}

impl Sites {
    pub(super) fn new(gas: &PeriodicMhd3, level: u32, retained: bool) -> Result<Self> {
        check(level <= 2, "unsupported sampling depth")?;
        inventory(gas)?;
        let initial = retained
            .then(|| build(gas, level))
            .transpose()?
            .map(Arc::new);
        Ok(Self { level, initial })
    }

    fn current(&self, gas: &PeriodicMhd3) -> Result<Cow<'_, [Site]>> {
        inventory(gas)?;
        Ok(match &self.initial {
            Some(row) => Cow::Borrowed(row.as_slice()),
            None => Cow::Owned(build(gas, self.level)?),
        })
    }

    /// The caller supplies the integrated field for this very same state.
    /// The mesh needs a CIC Gaussian split and octree for the long-only API.
    pub(super) fn evaluate(
        &self,
        pm: &ParticleMesh,
        gas: &PeriodicMhd3,
        dm: &[Point],
        base: &Force,
    ) -> Result<Sampled> {
        let full = &base.value.acceleration;
        check(
            full.gas.len() == N && full.particles.len() == N,
            "integrated acceleration inventory",
        )?;
        let sites = self.current(gas)?;
        let count = sites.len();
        let (points, digest) = catalog(gas, dm, &sites)?;
        let masses: Vec<_> = gas.cells().iter().map(|c| c.conserved[0]).collect();
        let g = gas.geometry();
        let integrated = pm
            .treepm_volume_long(g, NODE_LIMIT)?
            .forces(g, &masses, dm, 1.)?;
        let sampled = pm.tree_long(&points, 1.)?;
        check(sampled.len() == points.len(), "incomplete carrier force")?;
        let (carriers, dark) = sampled.split_at(count);
        let mut result = Sampled {
            gas: Vec::with_capacity(N),
            dm: Vec::with_capacity(N),
            count,
            payload_bytes: count * size_of::<Site>()
                + points.len()
                    * (size_of::<Point>() + size_of::<[(usize, f64); 8]>() + size_of::<Vec3>()),
            digest,
        };
        let row_len = count / N;
        for (i, (row, forces)) in sites
            .chunks_exact(row_len)
            .zip(carriers.chunks_exact(row_len))
            .enumerate()
        {
            let mut gather = [0.; 3];
            for (site, a) in row.iter().zip(forces) {
                for (total, x) in gather.iter_mut().zip(a) {
                    *total += site.weight * x;
                }
            }
            result.gas.push(from_fn(|k| {
                full.gas[i][k] + (gather[k] - integrated.gas[i][k])
            }));
            result.dm.push(from_fn(|k| {
                full.particles[i][k] + (dark[i][k] - integrated.particles[i][k])
            }));
        }
        let mut net = [0.; 3];
        for (m, a) in masses
            .into_iter()
            .zip(&result.gas)
            .chain(dm.iter().map(Point::mass).zip(&result.dm))
        {
            for (sum, x) in net.iter_mut().zip(a) {
                *sum += m * x;
            }
        }
        check(norm(net) <= 2e-11, "nonreciprocal sampled force")?;
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Result<State> {
        State::new(Setup::parse(&["static", "offset", "30", "2"])?)
    }

    #[test]
    fn tetrahedral_moments() -> Result<()> {
        let run = fixture()?;
        let gas = run.gas.synchronized();
        assert!(Sites::new(gas, 3, false).is_err());
        assert!(Sites::new(gas, u32::MAX, true).is_err());
        for level in 0..=2 {
            let tet = [[0.; 3], [1., 0., 0.], [0., 1., 0.], [0., 0., 1.]];
            let mut row = vec![];
            sample(&mut row, tet, level, 1.);
            assert_eq!(row.len(), 4 * 8_usize.pow(level));
            assert_eq!(row.iter().map(|s| s.weight).sum::<f64>(), 1.);
            for k in 0..3 {
                let mean: f64 = row.iter().map(|s| s.weight * s.offset[k]).sum();
                assert!((mean - 0.25).abs() < 1e-14);
                for l in 0..3 {
                    let second: f64 = row
                        .iter()
                        .map(|s| s.weight * s.offset[k] * s.offset[l])
                        .sum();
                    let expected = if k == l { 0.1 } else { 0.05 };
                    assert!((second - expected).abs() < 1e-14);
                }
            }
            let sites = Sites::new(gas, level, false)?;
            assert_eq!(sites.current(gas)?.len(), N * TETS * row.len());
        }
        Ok(())
    }

    #[test]
    fn retained_shape_and_fresh_width() -> Result<()> {
        let mut run = fixture()?;
        let gas = run.gas.synchronized();
        let held = Sites::new(gas, 0, true)?;
        let fresh = Sites::new(gas, 0, false)?;
        let (initial, key) = catalog(gas, &run.points, &held.current(gas)?)?;
        assert_eq!(catalog(gas, &run.points, &fresh.current(gas)?)?.1, key);
        run.gas.advance_kdk(WIDTH / 2., |_| Ok(vec![[0.; 3]; N]))?;
        let gas = run.gas.synchronized();
        let (retained, changed) = catalog(gas, &run.points, &held.current(gas)?)?;
        let (rebuilt, other) = catalog(gas, &run.points, &fresh.current(gas)?)?;
        assert_ne!(key, changed);
        assert_ne!(changed, other);
        let variance = |points: &[Point], i: usize, center: f64| {
            let block = TETS * 4;
            let row = &points[i * block..(i + 1) * block];
            let m: f64 = row.iter().map(Point::mass).sum();
            let x = |p: &Point| (p.position()[0] - center + 0.5).rem_euclid(1.) - 0.5;
            assert!((m - gas.cells()[i].conserved[0]).abs() < 1e-15);
            assert!(row.iter().map(|p| p.mass() * x(p)).sum::<f64>().abs() / m < 1e-13);
            row.iter().map(|p| p.mass() * x(p).powi(2)).sum::<f64>() / m
        };
        let mut max_change = 0_f64;
        for (i, c) in gas.geometry().cells().iter().enumerate() {
            let center = c.generator.position[0] + c.centroid_offset[0];
            let old = variance(&retained, i, center);
            let new = variance(&rebuilt, i, center);
            assert!((old - 1. / 108.).abs() < 1e-13);
            assert!((new - c.central_second_moment()?[0][0] / c.volume).abs() < 1e-13);
            max_change = max_change.max((new - old).abs());
        }
        assert!(max_change > 1e-10);
        assert_ne!(initial[0].position(), retained[0].position());
        Ok(())
    }

    #[test]
    fn matched_long_force() -> Result<()> {
        let run = fixture()?;
        let gas = run.gas.synchronized();
        let dm = &run.points;
        let pm = ParticleMesh::gaussian_split(30, 1., SOFTENING)?
            .with_octree(0., cosmology::Multipole::Quadrupole)?;
        let g = gas.geometry();
        let masses: Vec<_> = gas.cells().iter().map(|c| c.conserved[0]).collect();
        let mut acceleration = pm
            .treepm_volume_long(g, NODE_LIMIT)?
            .forces(g, &masses, dm, 1.)?;
        // A reciprocal nonzero short field on top of the exact long force.
        for a in &mut acceleration.gas {
            a[0] += 0.25;
        }
        for a in &mut acceleration.particles {
            a[0] -= 0.25 * MG / MD;
        }
        let base = Force {
            value: VolumeTreePm {
                acceleration,
                gas_potential: vec![0.; N],
                particle_potential: vec![0.; N],
                deposited: 0.,
                particle_diagonal: 0.,
                short_gas: 0.,
                short_cross: 0.,
                short_points: 0.,
                evaluations: 0,
            },
            nodes: 0,
            entries: 0,
            u_gas: 0.,
            gas: [0.; 3],
            dm: [0.; 3],
            half_m_phi: 0.,
            a_max: 0.,
        };
        let held = Sites::new(gas, 0, true)?;
        let out = held.evaluate(&pm, gas, dm, &base)?;
        let (points, digest) = catalog(gas, dm, &held.current(gas)?)?;
        assert_eq!(out.digest, digest);
        assert_eq!(out.count, N * TETS * 4);
        assert!(out.payload_bytes > points.len() * size_of::<Point>());
        let field = pm.tree_long(&points, 1.)?;
        for (i, m) in masses.iter().enumerate() {
            let first = i * TETS * 4;
            for k in 0..3 {
                let net: f64 = (first..first + TETS * 4)
                    .map(|j| points[j].mass() * field[j][k])
                    .sum();
                let extra = if k == 0 { 0.25 } else { 0. };
                assert!((out.gas[i][k] - net / m - extra).abs() < 1e-13);
                assert!((out.dm[i][k] - field[out.count + i][k] + extra * MG / MD).abs() < 1e-13);
            }
        }
        let mut invalid = dm.clone();
        invalid.swap(0, 1);
        assert!(held.evaluate(&pm, gas, &invalid, &base).is_err());
        Ok(())
    }
}
