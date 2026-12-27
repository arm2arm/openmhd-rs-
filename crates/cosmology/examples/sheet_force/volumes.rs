//! Periodic potential of a transverse layer. The self term of a finite
//! gas layer is part of its binding energy when its mass can change.
use super::{Catalogue, Layer, PI, Result, moment, read_record};
use std::io::Write;

impl Layer {
    /// Third primitive of the projected CDF minus homogeneous background.
    /// Its derivative is the odd, seam-continuous second primitive.
    pub(super) fn third(&self, x: f64) -> f64 {
        let x = (x - x.round()).abs();
        let r = self.radius;
        let t = x / r;
        let u = t.min(1.);
        let tail = moment(1., -1) - moment(u, -1);
        let b = t.powi(3) * moment(u, 0) / 12. - t * t * moment(u, 1) / 8. + t * moment(u, 2) / 12.
            - moment(u, 3) / 48.
            + t.powi(4) * tail / 48.;
        r.powi(3) * b - x.powi(4) / 24. - 0.5 * self.mean_primitive * x * x
    }

    /// The zero-mean potential has derivative minus the acceleration.
    /// Each finite source or target adds one uniform cell average.
    fn potential(&self, d: f64, averages: usize) -> f64 {
        let h = self.width;
        let value = match averages {
            0 => self.primitives(d)[1] - self.mean_primitive,
            1 => (self.primitives(d + h / 2.)[2] - self.primitives(d - h / 2.)[2]) / h,
            2 => (self.third(d + h) - 2. * self.third(d) + self.third(d - h)) / (h * h),
            _ => unreachable!(),
        };
        4. * PI * value
    }

    pub(super) fn sample(&self, c: &Catalogue, x: f64, averaged: bool) -> f64 {
        c.mass
            .iter()
            .enumerate()
            .map(|(j, &m)| {
                m * self.potential(x - c.x[j], usize::from(j < c.n) + usize::from(averaged))
            })
            .sum()
    }
}

pub(super) fn write(text: &str) -> Result<()> {
    if text.trim().is_empty() {
        return Err("no volume samples".into());
    }
    let mut out = std::io::BufWriter::new(std::io::stdout().lock());
    for line in text.lines() {
        let c = read_record(line)?;
        let layer = Layer::new(c.eps, c.n);
        let g = layer.evaluate(&c.x, &c.mass, true);
        for (i, &force) in g.iter().enumerate() {
            let potential = layer.sample(&c, c.x[i], i < c.n);
            write!(out, "{force:.17e} {potential:.17e} ")?;
            if i < c.n {
                let right = layer.sample(&c, c.x[i] + layer.width / 2., false);
                write!(out, "{right:.17e} ")?;
            }
        }
        writeln!(out)?;
    }
    out.flush()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exact_potential_matches_direct_averaging_and_differentiates_to_force() {
        for eps in [1. / 8., 1. / 16., 1. / 32.] {
            for n in [8, 16, 32] {
                let layer = Layer::new(eps, n);
                for k in 0..=2 {
                    for d in [0., 0.015, 0.044, 0.083, 0.11, 0.35, 0.495, 0.5, 0.51, 0.875] {
                        let value = layer.potential(d, k);
                        assert!((value - layer.potential(-d, k)).abs() < 1e-11);
                        assert!((value - layer.potential(d + 1., k)).abs() < 1e-10);
                        let delta = 1e-5;
                        let slope = (layer.potential(d + delta, k) - layer.potential(d - delta, k))
                            / (2. * delta);
                        assert!(
                            (slope + layer.force(d, k)).abs() < 3e-6,
                            "n={n} eps={eps} offset={d} averages={k} slope={slope}"
                        );
                        if k > 0 {
                            let samples = 1024;
                            let direct = (0..samples)
                                .map(|j| {
                                    layer.potential(
                                        d + layer.width * ((j as f64 + 0.5) / samples as f64 - 0.5),
                                        k - 1,
                                    )
                                })
                                .sum::<f64>()
                                / samples as f64;
                            assert!((value - direct).abs() < 3e-6);
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn force_is_the_difference_across_a_cell_and_work_is_the_mass_derivative() {
        // Deliberately break reflection symmetry with unequal masses and offsets.
        for n in [8, 16, 32] {
            let h = 1. / n as f64;
            let layer = Layer::new(1. / 16., n);
            let mut c = Catalogue {
                n,
                eps: 1. / 16.,
                mass: (0..2 * n)
                    .map(|j| (j + 1) as f64 / (2 * n * n) as f64)
                    .collect(),
                x: (0..2 * n)
                    .map(|j| {
                        if j < n {
                            (j as f64 + 0.5) * h
                        } else {
                            (j as f64 - 0.14) * h - 1.
                        }
                    })
                    .collect(),
            };
            let g = layer.evaluate(&c.x, &c.mass, true);
            assert!(g.iter().zip(&c.mass).map(|(v, m)| v * m).sum::<f64>().abs() < 1e-11);
            for (i, &x) in c.x.iter().take(n).enumerate() {
                let left = layer.sample(&c, x - h / 2., false);
                let right = layer.sample(&c, x + h / 2., false);
                assert!(((left - right) / h - g[i]).abs() < 1e-10);
            }
            let energy = |c: &Catalogue| {
                0.5 * c
                    .mass
                    .iter()
                    .zip(&c.x)
                    .enumerate()
                    .map(|(i, (&m, &x))| m * layer.sample(c, x, i < n))
                    .sum::<f64>()
            };
            let difference = layer.sample(&c, c.x[n - 1], true) - layer.sample(&c, c.x[0], true);
            let delta = 1e-5;
            c.mass[0] -= delta;
            c.mass[n - 1] += delta;
            let upper = energy(&c);
            c.mass[0] += 2. * delta;
            c.mass[n - 1] -= 2. * delta;
            assert!(((upper - energy(&c)) / (2. * delta) - difference).abs() < 1e-9);
        }
    }
}
