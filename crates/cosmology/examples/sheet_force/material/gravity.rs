//! The pair potential is translationally invariant. Integrate the same
//! projected spline over each source and target interval, including self.
//! For a moving top hat of fixed mass, varying its left or right edge
//! changes both its integration range and its density. The two derivatives
//! are the loads on the linear basis functions, not half the mean force.
use super::{Model, PI, Pair, Result, next, width};

#[derive(Clone, Copy, Default)]
pub(super) struct Load {
    pub left: f64,
    pub right: f64,
    pub dm: f64,
}

impl Load {
    pub(super) fn gas(mass: f64, h: f64, left: f64, mean: f64, right: f64) -> Self {
        Self {
            left: mass * (left - mean) / h,
            right: mass * (mean - right) / h,
            dm: 0.,
        }
    }
}

pub(super) fn assemble(loads: &[Load], i: usize) -> Pair {
    let n = loads.len();
    Pair {
        gas: loads[(i + n - 1) % n].right + loads[i].left,
        dm: loads[i].dm,
    }
}

pub(super) struct Field {
    pub binding: f64,
    pub net: f64,
    pub edge: Vec<f64>,
    pub phi: Vec<Pair>,
    pub loads: Vec<Load>,
}

impl Model {
    pub(super) fn field(&self, x: &[Pair]) -> Result<Field> {
        self.mode.validate(x)?;
        let n = x.len();
        let k = &self.layer;
        let mut edge = vec![0.; n];
        let mut primitive = vec![0.; n];
        let mut phi = vec![Pair::default(); n];
        let mut loads = vec![Load::default(); n];
        for (i, target) in x.iter().enumerate() {
            for (j, m) in self.mass.iter().enumerate() {
                let l = x[j].gas;
                let r = x[next(j, n)].gas;
                let rho = m.gas / width(x, j).gas;
                // The right endpoint of the last cell can be evaluated
                // directly at x[0] because all kernels below are periodic.
                let a = target.gas - l;
                let b = target.gas - r;
                let p = k.primitives(target.gas - x[j].dm);
                edge[i] += rho * (k.primitives(a)[2] - k.primitives(b)[2])
                    + m.dm * (p[1] - k.mean_primitive);
                primitive[i] += rho * (k.third(a) - k.third(b)) + m.dm * p[2];
                let lo = k.primitives(target.dm - l);
                let hi = k.primitives(target.dm - r);
                let point = k.primitives(target.dm - x[j].dm);
                phi[i].dm += rho * (lo[2] - hi[2]) + m.dm * (point[1] - k.mean_primitive);
                loads[i].dm -= rho * (lo[1] - hi[1]) + m.dm * point[0];
            }
            edge[i] *= 4. * PI;
            primitive[i] *= 4. * PI;
            phi[i].dm *= 4. * PI;
            loads[i].dm *= 4. * PI * self.mass[i].dm;
        }
        let mut binding = 0.;
        let mut net = 0.;
        for (i, m) in self.mass.iter().enumerate() {
            let r = next(i, n);
            let h = width(x, i).gas;
            phi[i].gas = (primitive[r] - primitive[i]) / h;
            let f = Load::gas(m.gas, h, edge[i], phi[i].gas, edge[r]);
            loads[i].left = f.left;
            loads[i].right = f.right;
            binding += 0.5 * (m.gas * phi[i].gas + m.dm * phi[i].dm);
            net += f.left + f.right + loads[i].dm;
        }
        if !binding.is_finite() || !net.is_finite() || net.abs() > 1e-10 {
            return Err("invalid material binding or force balance".into());
        }
        Ok(Field {
            binding,
            net,
            edge,
            phi,
            loads,
        })
    }

    /// Gauss–Legendre on the straight segment of the joint configuration.
    /// Use the same intermediate coordinates for every source and target.
    pub(super) fn average(
        &self,
        start: &[Pair],
        end: &[Pair],
        rule: &[(f64, f64)],
    ) -> Result<Vec<Load>> {
        let mut loads = vec![Load::default(); start.len()];
        for &(node, weight) in rule {
            for s in [0.5 * (1. - node), 0.5 * (1. + node)] {
                let x: Vec<_> = start
                    .iter()
                    .zip(end)
                    .map(|(&a, &b)| a.add_scaled(s, b.add_scaled(-1., a)))
                    .collect();
                for (sum, f) in loads.iter_mut().zip(self.field(&x)?.loads) {
                    sum.left += 0.5 * weight * f.left;
                    sum.right += 0.5 * weight * f.right;
                    sum.dm += 0.5 * weight * f.dm;
                }
            }
        }
        Ok(loads)
    }
}
