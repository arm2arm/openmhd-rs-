//! Independent curl-range and screened-recovery check on frozen targets.
//! See benchmarks/m2/inclined-tube/recovery/PROTOCOL.md.
use super::*;
mod common;
use rustfft::{FftPlanner, num_complex::Complex64};

type Wave = [Complex64; 3];

struct Symbol {
    n: usize,
    gradient: Vec<Wave>,
    cutoff: f64,
    screen: f64,
}

fn transform(n: usize, data: &mut [Wave], inverse: bool) {
    let mut fft = FftPlanner::<f64>::new();
    for (width, stride) in [(n, 1), (n, n), (2 * n, n * n)] {
        let plan = if inverse {
            fft.plan_fft_inverse(width)
        } else {
            fft.plan_fft_forward(width)
        };
        let mut line = vec![Complex64::default(); width];
        let mut work = vec![Complex64::default(); plan.get_inplace_scratch_len()];
        for slab in data.chunks_exact_mut(width * stride) {
            for j in 0..stride {
                for k in 0..3 {
                    for (x, row) in line.iter_mut().zip(slab[j..].iter().step_by(stride)) {
                        *x = row[k];
                    }
                    plan.process_with_scratch(&mut line, &mut work);
                    for (x, row) in line.iter().zip(slab[j..].iter_mut().step_by(stride)) {
                        row[k] = *x;
                    }
                }
            }
        }
    }
}

fn forward(n: usize, field: &[Vec3]) -> Vec<Wave> {
    let mut wave: Vec<_> = field.iter().map(|b| b.map(Complex64::from)).collect();
    transform(n, &mut wave, false);
    wave
}

fn squared(g: Wave) -> f64 {
    g.iter().map(|x| x.norm_sqr()).sum()
}

fn transverse(x: Wave, g: Wave, size: f64) -> Wave {
    let inner: Complex64 = g.iter().zip(x).map(|(a, b)| a * b).sum();
    std::array::from_fn(|k| x[k] - g[k].conj() * (inner / size))
}

fn max_error(a: &[Vec3], b: &[Vec3]) -> f64 {
    a.iter()
        .zip(b)
        .map(|(&x, &y)| {
            let u = sub(x, y);
            dot(u, u).sqrt() / SCALE
        })
        .fold(0., f64::max)
}

fn digest(field: &[Vec3]) -> String {
    let mut h = Sha256::new();
    for x in field.iter().flatten() {
        h.update(x.to_le_bytes());
    }
    format!("{:x}", h.finalize())
}

struct Prediction {
    nonnull: Vec<Vec3>,
    range: Vec<Vec3>,
    first: Vec<Vec3>,
    second: Vec<Vec3>,
    raw_error: f64,
}

impl Symbol {
    fn new(sim: &PeriodicMhd3, n: usize) -> Result<Self> {
        let count = sim.cells().len();
        if count != 2 * n * n * n || sim.model.mean_field != [0.; 3] {
            return Err("unmatched fixed tube for frozen projection".into());
        }
        let mut gradient = vec![[0.; 3]; count];
        let mut diagonal = [0.; 3];
        for (k, d) in diagonal.iter_mut().enumerate() {
            let mut impulse = vec![[0.; 3]; count];
            impulse[0][k] = 1.;
            let response = sim.epoch.magnetic_field([0.; 3], impulse.into_iter())?;
            *d = response.iter().map(|&x| dot(x, x)).sum();
            // Curl of the x impulse is (0, g_z, -g_y), and cyclically.
            for (g, b) in gradient.iter_mut().zip(response) {
                g[(k + 2) % 3] = b[(k + 1) % 3];
            }
        }
        if diagonal[0] <= 0.
            || diagonal
                .iter()
                .any(|d| (d / diagonal[0] - 1.).abs() > 1e-12)
        {
            return Err("anisotropic impulse screen".into());
        }
        // Both normal and screen terms have the same uniform volume.
        let screen = diagonal[0] * (1. / count as f64).cbrt().powi(2);
        let gradient = forward(n, &gradient);
        let cutoff = 1e-24 * gradient.iter().copied().map(squared).fold(0., f64::max);
        Ok(Self {
            n,
            gradient,
            cutoff,
            screen,
        })
    }

    fn inverse(&self, mut data: Vec<Wave>) -> Result<Vec<Vec3>> {
        let scale = data.len() as f64;
        transform(self.n, &mut data, true);
        if data
            .iter()
            .flatten()
            .any(|x| !x.is_finite() || x.im.abs() / scale > 1e-10 * SCALE)
        {
            return Err("complex field in frozen projection".into());
        }
        Ok(data.into_iter().map(|b| b.map(|x| x.re / scale)).collect())
    }

    fn predict(&self, target: &[Vec3], raw: &[Vec3]) -> Result<Prediction> {
        let mut nonnull = forward(self.n, target);
        let mut range = nonnull.clone();
        let mut first = forward(self.n, raw);
        let mut second = first.clone();
        let mut check = first.clone();
        for (i, &g) in self.gradient.iter().enumerate() {
            let size = squared(g);
            if size <= self.cutoff {
                for data in [
                    &mut nonnull,
                    &mut range,
                    &mut first,
                    &mut second,
                    &mut check,
                ] {
                    data[i] = [Complex64::default(); 3];
                }
                continue;
            }
            range[i] = transverse(nonnull[i], g, size);
            check[i] = transverse(first[i], g, size);
            let r = self.screen / (self.screen + size);
            first[i] = std::array::from_fn(|k| range[i][k] + r * (check[i][k] - range[i][k]));
            second[i] = std::array::from_fn(|k| range[i][k] + r * (first[i][k] - range[i][k]));
        }
        Ok(Prediction {
            nonnull: self.inverse(nonnull)?,
            range: self.inverse(range)?,
            first: self.inverse(first)?,
            second: self.inverse(second)?,
            raw_error: max_error(raw, &self.inverse(check)?),
        })
    }
}

pub(super) struct Audit {
    symbol: Symbol,
    out: BufWriter<std::fs::File>,
}

impl Audit {
    pub(super) fn new(sim: &PeriodicMhd3, n: usize) -> Result<Self> {
        let symbol = Symbol::new(sim, n)?;
        let mut out = BufWriter::new(std::fs::File::create_new("recovery.txt")?);
        let null = symbol
            .gradient
            .iter()
            .filter(|&&g| squared(g) <= symbol.cutoff)
            .count();
        writeln!(
            out,
            "FROZEN_CURL_1 {n} {null} {:.17e} {:.17e}",
            symbol.cutoff, symbol.screen
        )?;
        Ok(Self { symbol, out })
    }

    pub(super) fn observe(
        &mut self,
        sim: &PeriodicMhd3,
        step: u32,
        stage: &Stage,
        accepted: &[Vec3],
    ) -> Result<()> {
        let (target, raw) = (&stage.target, &stage.raw_field);
        let spectral = self.symbol.predict(target, raw)?;
        let delta: Vec<_> = target.iter().zip(raw).map(|(&x, &y)| sub(x, y)).collect();
        let (parts, solve) = sim.epoch.screen.parts(&delta, 1., None)?;
        let apply = |increment: &[Vec3]| -> Result<Vec<Vec3>> {
            let change = sim.epoch.screen.direct(increment)?;
            Ok(raw.iter().zip(change).map(|(&x, y)| add(x, y)).collect())
        };
        let one = apply(&parts[0])?;
        let two = apply(&projection::sum_of(&parts))?;
        let errors = [
            spectral.raw_error,
            max_error(&one, &spectral.first),
            max_error(&two, &spectral.second),
            max_error(&two, accepted),
            max_error(&spectral.second, accepted),
        ];
        if errors.iter().any(|x| !(0. ..=1e-10).contains(x))
            || !(0. ..=1e-9).contains(&solve.true_residual)
        {
            return Err(format!(
                "frozen target mismatch {errors:?} residual {}",
                solve.true_residual
            )
            .into());
        }
        write!(
            self.out,
            "{step} {} {} {}",
            digest(target),
            digest(raw),
            digest(accepted)
        )?;
        for b in [
            target.as_slice(),
            raw,
            &spectral.nonnull,
            &spectral.range,
            &one,
            &two,
            accepted,
        ] {
            for v in metrics(b)? {
                write!(self.out, " {v:.17e}")?;
            }
        }
        for v in errors.into_iter().chain([solve.true_residual]) {
            write!(self.out, " {v:.17e}")?;
        }
        writeln!(self.out)?;
        self.out.flush()?;
        Ok(())
    }
}

#[test]
fn spectral_modes() -> Result<()> {
    let sim = tube(8)?;
    let op = Symbol::new(&sim, 8)?;
    let target: Vec<_> = (0..sim.cells().len())
        .map(|i| {
            let wave = SCALE * (std::f64::consts::TAU * (i % 8) as f64 / 8.).sin();
            [wave, wave, if i % 2 == 0 { SCALE } else { -SCALE }]
        })
        .collect();
    let zero = vec![[0.; 3]; target.len()];
    let b = op.predict(&target, &zero)?;
    let without_null: Vec<_> = target.iter().map(|x| [x[0], x[1], 0.]).collect();
    let transverse: Vec<_> = target.iter().map(|x| [0., x[1], 0.]).collect();
    assert!(max_error(&b.nonnull, &without_null) < 1e-11);
    assert!(max_error(&b.range, &transverse) < 1e-11);
    let (parts, _) = sim.epoch.screen.parts(&target, 1., None)?;
    assert!(max_error(&b.first, &sim.epoch.screen.direct(&parts[0])?) < 1e-10);
    assert!(
        max_error(
            &b.second,
            &sim.epoch.screen.direct(&projection::sum_of(&parts))?
        ) < 1e-10
    );
    Ok(())
}
