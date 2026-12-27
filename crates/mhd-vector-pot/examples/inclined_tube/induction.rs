//! Read-only S14 and S21 budgets for one stage on the fixed N=16 lattice.
//! The old field is the accepted start of the step for *both* reports.
use super::{N, Result, SCALE, Vec3, Write, dot};
use mhd_vector_pot::moving3::StageReport3;
use moving_mesh::three_d::{FaceKey3, operator_mesh::CellId};
use sha2::{Digest, Sha256};

const COUNT: usize = 2 * N.pow(3) as usize;
const V: f64 = 1. / N.pow(3) as f64;

#[derive(Default, Clone, Copy)]
struct Sum(f64, f64);

impl Sum {
    fn add(&mut self, value: f64) {
        let term = value - self.1;
        let next = self.0 + term;
        self.1 = (next - self.0) - term;
        self.0 = next;
    }
}

fn owner(id: CellId) -> Result<usize> {
    let i = usize::try_from(id.entity().counter())?;
    if id.entity().namespace() != 609 || i >= COUNT {
        return Err("unregistered tube owner".into());
    }
    Ok(i)
}

fn endpoints(key: FaceKey3) -> Result<(usize, usize)> {
    let FaceKey3::Interior { lo, hi, hi_image } = key else {
        return Err("wall in a periodic tube".into());
    };
    let (a, b) = (owner(lo)?, owner(hi)?);
    let n = i64::from(N);
    let position = |i: i64| [i % n, (i / n) % n, i / (n * n)];
    let x = position(a as i64);
    let y = position(b as i64);
    let period = [n, n, 2 * n];
    if a >= b
        || hi_image.0.iter().any(|i| !(-1..=1).contains(i))
        || (0..3)
            .map(|k| (y[k] + period[k] * hi_image.0[k] - x[k]).abs())
            .sum::<i64>()
            != 1
    {
        return Err("misoriented or non-neighbour tube face".into());
    }
    Ok((a, b))
}

fn exchange(
    old: &[Vec3],
    target: &[Vec3],
    delta: &mut [Vec3],
    a: usize,
    b: usize,
    flux: Vec3,
) -> f64 {
    for (k, f) in flux.into_iter().enumerate() {
        delta[a][k] -= f;
        delta[b][k] += f;
    }
    let jump =
        std::array::from_fn(|k| 0.5 * ((target[b][k] + old[b][k]) - (target[a][k] + old[a][k])));
    dot(flux, jump)
}

fn axial([x, _, z]: Vec3) -> f64 {
    (2. * z - x) / 5_f64.sqrt()
}

fn words(hash: &mut Sha256, values: &[f64]) {
    for x in values {
        hash.update(x.to_le_bytes());
    }
}

pub(super) fn write(
    out: &mut impl Write,
    step: usize,
    stage: usize,
    old: &[Vec3],
    closed: &[Vec3],
    report: &StageReport3,
) -> Result<()> {
    let target = &report.target_field;
    let transfers = &report.magnetic_transfers;
    if [old.len(), closed.len(), target.len(), transfers.len()] != [COUNT; 4]
        || report.exchanges.len() != 3 * COUNT
    {
        return Err("incomplete fixed induction stage".into());
    }
    let mut delta = vec![[0.; 3]; COUNT];
    let mut face = Sum::default();
    let mut absolute = Sum::default();
    let mut faces = Sha256::new();
    for (&key, row) in &report.exchanges {
        let (a, b) = endpoints(key)?;
        let flux = [row[5], row[6], row[7]];
        let work = exchange(old, target, &mut delta, a, b, flux);
        face.add(work);
        absolute.add(work.abs());
        // The ordered pair uniquely determines the image on this lattice.
        faces.update((a as u64).to_le_bytes());
        faces.update((b as u64).to_le_bytes());
        words(&mut faces, &flux);
    }
    let mut hashes: [Sha256; 4] = std::array::from_fn(|_| Sha256::new());
    let mut sums = [Sum::default(); 11];
    let mut max_field = 0_f64;
    let mut max_energy = 0_f64;
    for i in 0..COUNT {
        let (o, t, c) = (old[i], target[i], closed[i]);
        let s = transfers[i];
        if o.iter()
            .chain(&t)
            .chain(&c)
            .chain(&s)
            .chain(&delta[i])
            .any(|x| !x.is_finite())
        {
            return Err("nonfinite induction ledger".into());
        }
        for (h, values) in hashes.iter_mut().zip([&o[..], &t[..], &c[..], &s[..2]]) {
            words(h, values);
        }
        for k in 0..3 {
            max_field = max_field.max(((o[k] + delta[i][k] / V) - t[k]).abs() / SCALE);
        }
        let energy = |x| 0.5 * V * dot(x, x);
        let gap: Vec3 = std::array::from_fn(|k| c[k] - t[k]);
        let residual = energy(c) - energy(o) - s.iter().sum::<f64>();
        max_energy = max_energy.max(residual.abs() / (0.5 * V * SCALE * SCALE));
        let terms = [
            energy(o),
            energy(t),
            energy(c),
            s[0],
            s[1],
            s[2],
            V * dot(t, gap),
            energy(gap),
            axial(gap).powi(2),
            axial(t).abs(),
            axial(c).abs(),
        ];
        for (acc, term) in sums.iter_mut().zip(terms) {
            acc.add(term);
        }
    }
    let [
        eo,
        et,
        ec,
        geometry,
        raw,
        screen,
        cross,
        square,
        axis,
        at,
        ac,
    ] = sums.map(|s| s.0);
    let count = COUNT as f64;
    let values = [
        eo,
        et,
        ec,
        geometry,
        raw,
        screen,
        face.0,
        absolute.0,
        cross,
        square,
        (2. * square / (V * count)).sqrt(),
        (axis / count).sqrt(),
        at / count,
        ac / count,
        max_field,
        max_energy,
    ];
    if values.iter().any(|v| !v.is_finite()) {
        return Err("invalid stage totals".into());
    }
    write!(out, "T {step} {stage} {COUNT} {}", report.exchanges.len())?;
    for value in values {
        write!(out, " {value:.17e}")?;
    }
    for hash in hashes.into_iter().chain([faces]) {
        write!(out, " {:x}", hash.finalize())?;
    }
    writeln!(out)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::three_d::Image3;

    #[test]
    fn periodic_incidence() -> Result<()> {
        let id = |i: u64| -> Result<CellId> {
            Ok(CellId::new(format!("{:016x}{i:016x}", 609_u64).parse()?))
        };
        let face = |i, j, image| -> Result<FaceKey3> {
            Ok(FaceKey3::Interior {
                lo: id(i)?,
                hi: id(j)?,
                hi_image: Image3(image),
            })
        };
        assert_eq!(endpoints(face(0, 1, [0; 3])?)?, (0, 1));
        assert_eq!(endpoints(face(0, 15, [-1, 0, 0])?)?, (0, 15));
        assert_eq!(endpoints(face(0, 7936, [0, 0, -1])?)?, (0, 7936));
        for key in [
            face(0, 15, [0; 3])?,
            face(1, 0, [0; 3])?,
            face(15, 16, [0; 3])?,
            face(0, 8192, [0; 3])?,
        ] {
            assert!(endpoints(key).is_err());
        }
        Ok(())
    }

    #[test]
    fn signed_face_work() {
        let old = [[1., 2., 3.], [4., -1., 2.]];
        let target = [[0.5, 2.25, 2.], [4.5, -1.25, 3.]];
        let flux = [0.5 * V, -0.25 * V, V];
        let mut delta = [[0.; 3]; 2];
        let work = exchange(&old, &target, &mut delta, 0, 1, flux);
        assert_eq!(delta, [flux.map(|x| -x), flux]);
        let energy = |v: [Vec3; 2]| 0.5 * V * (dot(v[0], v[0]) + dot(v[1], v[1]));
        assert_eq!(work, energy(target) - energy(old));
        assert_eq!(axial([2., -7., 1.]), 0.);
    }

    #[test]
    fn paired_first_predictor() -> Result<()> {
        let mut records = Vec::new();
        for name in ["drift", "screened"] {
            let case = crate::faces::Case::parse(name, "64")?;
            let mut sim = crate::initialize(N, "fixed", case.methods)?;
            let old = sim.field().to_vec();
            let (report, predictor) = sim.step_with_predictor(1. / 1024.)?;
            let mut out = Vec::new();
            write(&mut out, 1, 0, &old, &predictor.field, &report.predictor)?;
            records.push(
                String::from_utf8(out)?
                    .split_whitespace()
                    .map(str::to_owned)
                    .collect::<Vec<_>>(),
            );
            assert!(
                write(
                    &mut Vec::new(),
                    1,
                    1,
                    &old[1..],
                    sim.field(),
                    &report.corrector
                )
                .is_err()
            );
        }
        let [a, b] = records.as_slice() else {
            unreachable!()
        };
        assert_eq!(a.len(), 26);
        for i in [21, 22, 24, 25] {
            assert_eq!(a[i], b[i]);
        }
        assert_ne!(a[23], b[23]);
        Ok(())
    }
}
