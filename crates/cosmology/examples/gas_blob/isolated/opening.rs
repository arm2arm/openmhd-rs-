//! Perturb the opening kick only. Every probe reads the same pre-kick state.
use super::*;

pub(super) fn seams(n: usize) -> impl Iterator<Item = (usize, usize, usize)> {
    [1, n, n * n]
        .into_iter()
        .enumerate()
        .flat_map(move |(k, stride)| {
            (0..n.pow(3))
                .filter(move |i| i / stride % n == 0)
                .map(move |i| (i, i + stride * (n - 1), k))
        })
}

// Equal and opposite changes directed along the pair separation.
pub(super) fn adjust(n: usize, mass: &[f64], g: &mut [Vec3], t: f64) -> f64 {
    let mut residual = 0.;
    for (i, j, k) in seams(n) {
        let (a, b) = (g[i][k], g[j][k]);
        let change = 0.5 * t * (mass[i] * a - mass[j] * b);
        g[i][k] -= change / mass[i];
        g[j][k] += change / mass[j];
        residual += (mass[i] * (g[i][k] - a) + mass[j] * (g[j][k] - b)).abs();
    }
    residual
}

#[derive(Default)]
struct Transport {
    l1: [f64; 3],
    release: [f64; 3],
    count: [usize; 3],
}

impl Transport {
    fn record(
        &mut self,
        n: usize,
        key: FaceKey3,
        delta: f64,
        chi: &[f64],
    ) -> Result<(usize, usize)> {
        let FaceKey3::Interior { lo, hi, hi_image } = key else {
            return Err("unexpected wall".into());
        };
        let i = lo.entity().counter() as usize;
        let j = hi.entity().counter() as usize;
        if i >= j || j >= chi.len() {
            return Err("invalid face".into());
        }
        let stride = j - i;
        let group = if hi_image != Image3([0; 3]) {
            0
        } else if [1, n, n * n].contains(&stride) {
            let at = i / stride % n;
            if at == 0 || at == n - 2 { 1 } else { 2 }
        } else {
            return Err("non-axial interior face".into());
        };
        self.l1[group] += delta.abs();
        self.release[group] += delta * (chi[i] - chi[j]);
        self.count[group] += 1;
        Ok((i, j))
    }
}

fn probe(
    opts: &Options<'_>,
    image: &[u8],
    j: usize,
    t: f64,
    raw: Option<&Accepted>,
    out: &mut impl Write,
) -> Result<Accepted> {
    let (mut gas, metadata) = PeriodicMhd3::from_checkpoint(image)?;
    let grid = opts.grid;
    let n = grid.side;
    if !metadata.is_empty()
        || gas.cells().len() != n.pow(3)
        || gas.time() != (j - 1) as f64 * grid.dt()
    {
        return Err("wrong parent".into());
    }
    let mut budget = Budget::new(&gas, opts.seed, grid);
    budget.observe_endpoint(&gas)?;
    let mut old = field(&gas, false)?;
    let mut mass: Vec<_> = gas.cells().iter().map(|x| x.conserved[0]).collect();
    let err = if t == 0. {
        0.
    } else {
        grid.dt() / 2. * adjust(n, &mass, &mut old.acceleration, t)
    };
    let trial = advance(&mut gas, &mut budget, &old, Rule::Kinetic, false, 0.5)?;
    let base = raw.unwrap_or(&trial);
    let chi: Vec<_> = trial
        .field
        .potential
        .iter()
        .zip(&base.field.potential)
        .map(|(p, q)| 0.5 * (p + q))
        .collect();
    let mut transport = Transport::default();
    for (&key, flux) in &trial.report.corrector.exchanges {
        let f = base
            .report
            .corrector
            .exchanges
            .get(&key)
            .ok_or("missing face")?;
        let (i, k) = transport.record(n, key, flux[0] - f[0], &chi)?;
        mass[i] -= flux[0];
        mass[k] += flux[0];
    }
    if transport.count != [3 * n * n, 6 * n * n, 3 * n * n * (n - 3)] {
        return Err("wrong transport inventory".into());
    }
    let mass_err = gas
        .cells()
        .iter()
        .zip(mass)
        .map(|(x, m)| (x.conserved[0] - m).abs())
        .fold(0., f64::max);
    let w = trial.work.face.iter().sum::<f64>();
    write!(out, "R {j} {t}")?;
    for v in [
        trial.work.opening.iter().sum::<f64>(),
        trial.work.closing.iter().sum::<f64>(),
        w,
        budget.min_pressure,
        budget.min_density,
        err,
        mass_err,
        (w + trial.field.energy - old.energy).abs(),
    ]
    .into_iter()
    .chain(transport.l1)
    .chain(transport.release)
    {
        write!(out, " {v}")?;
    }
    writeln!(out)?;
    for (a, b, k) in seams(n) {
        let x = gas.cells()[a].conserved;
        let y = gas.cells()[b].conserved;
        let g = &trial.field.acceleration;
        let u = grid.dt() / 4. * (x[0] * g[a][k] - y[0] * g[b][k]);
        writeln!(out, "P {} {} {} {} {u}", x[0], x[k + 1], y[0], y[k + 1])?;
    }
    Ok(trial)
}

pub(crate) fn run(args: &[String], save: bool) -> Result<()> {
    let [seed, spin, n] = args else {
        return Err("expected SEED SPIN N".into());
    };
    let opts = options(Rule::Face, seed, spin, n, "record.faces", "work.txt")?;
    if save {
        return evolve_inner(opts, &format!("face {seed} {spin}"), None, true);
    }
    let mut out = BufWriter::new(std::io::stdout().lock());
    for j in 1..=opts.grid.steps {
        let image = std::fs::read(format!("parent-{j}.bin"))?;
        let raw = probe(&opts, &image, j, 0., None, &mut out)?;
        for t in [0.5, 1.] {
            probe(&opts, &image, j, t, Some(&raw), &mut out)?;
        }
    }
    out.flush()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reciprocal_opening() {
        let mut g = vec![[2., 4., 8.]; 64];
        let mut m = vec![1.; 64];
        m[0] = 2.;
        g[3][0] = -6.;
        assert_eq!(seams(4).count(), 48);
        assert_eq!(adjust(4, &m, &mut g, 0.5), 0.);
        assert_eq!(g[0], [0.75, 3.5, 7.]);
        assert_eq!(g[3], [-3.5, 4., 8.]);
        assert_eq!(g[21], [2., 4., 8.]);
    }

    #[test]
    fn signed_transport() -> Result<()> {
        let mut audit = Transport::default();
        for (i, j, wrap, f) in [
            (0, 3, -1, 0.25),
            (0, 1, 0, -0.5),
            (2, 3, 0, 1.),
            (1, 2, 0, -1.),
        ] {
            let key = FaceKey3::Interior {
                lo: CellId::new(EntityId::new(1, i)),
                hi: CellId::new(EntityId::new(1, j)),
                hi_image: Image3([wrap, 0, 0]),
            };
            audit.record(4, key, f, &[-3., -4., -5., -1.])?;
        }
        assert_eq!(audit.l1, [0.25, 1.5, 1.]);
        assert_eq!(audit.release, [-0.5, -4.5, -1.]);
        Ok(())
    }
}
