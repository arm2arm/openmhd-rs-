//! Frame-zero quadrature for one isolated, centred barred galaxy.
//! The cubature weights belong to the initial sample. Voronoi volumes are
//! measured separately, after the atmosphere has been added.

use super::{Galaxy, GradedError, Matter, TAU, Vec3, disk_part, disk_radius};

const KEEP: f64 = 0.995;
const JOIN: f64 = 9.4;
const DX: f64 = 0.1;
const DZ: f64 = 0.005;
const FINE: usize = 28;
const BUFFER: f64 = FINE as f64 * DZ;
const RINGS: i32 = 28;
const STRETCH: f64 = 1.1;
const MAX_SITES: usize = 3_000_000;

type Site = (Vec3, Vec3, f64, f64);

/// Replace only the gas tuples of a freshly sampled, unplaced
/// [Galaxy::barred] disc, preserving its original bodies, metals and loose
/// sites. Use [super::assemble_graded] afterwards, which ignores loose sites.
///
/// Positions are in kpc. The inner columns have a 100 pc square footprint
/// and 5 pc layers through 140 pc on each side. The function checks the
/// equal initial masses, heat and composition, not the identity or seed of
/// the supplied collisionless sample. No mesh or magnetic field is built.
pub fn layered_barred_disc(matter: &mut Matter) -> Result<(), GradedError> {
    let galaxy = Galaxy::barred();
    let heat = galaxy.gas_sound.powi(2) / (2.0 / 3.0);
    if matter.gas.is_empty() || matter.metals != galaxy.metals {
        return Err(GradedError::InvalidInput("expected initial barred disc"));
    }
    let mass = galaxy.gas_mass / matter.gas.len() as f64;
    if matter
        .gas
        .iter()
        .any(|&(p, v, m, u)| m != mass || u != heat || !p.into_iter().chain(v).all(f64::is_finite))
    {
        return Err(GradedError::InvalidInput("expected initial barred gas"));
    }
    let plan = columns(&galaxy);
    let gas = sample(&plan, &galaxy, heat, MAX_SITES)?;
    matter.gas = gas;
    Ok(())
}

// Store just the first quadrant. Each column represents four xy positions.
struct Column {
    xy: [f64; 2],
    radius: f64,
    mass: f64,
    height: f64,
    top: f64,
    step: f64,
    uniform: usize,
    cap: f64,
}

impl Column {
    fn new(galaxy: &Galaxy, xy: [f64; 2], radius: f64, mass: f64, step: f64, cap: f64) -> Self {
        let height = galaxy.gas_height(radius);
        Self {
            xy,
            radius,
            mass,
            height,
            top: (height * KEEP.atanh()).max(BUFFER),
            step,
            uniform: if radius <= JOIN {
                FINE
            } else {
                (BUFFER / step).ceil() as usize
            },
            cap,
        }
    }

    /// Keep a nominal centre only if inside the cut. The last retained
    /// centre takes the whole remaining integral, even for a fractional bin.
    fn slabs(&self) -> impl Iterator<Item = (f64, f64, f64)> + '_ {
        let (mut k, mut lo, mut width) = (0, 0.0, self.step);
        std::iter::from_fn(move || {
            if lo >= self.top {
                return None;
            }
            let (z, edge) = if k < self.uniform {
                ((k as f64 + 0.5) * width, (k + 1) as f64 * width)
            } else {
                (lo + 0.5 * width, lo + width)
            };
            k += 1;
            if k >= self.uniform {
                width = (1.25 * width).min(self.cap);
            }
            let hi = if edge + 0.5 * width >= self.top {
                self.top
            } else {
                edge
            };
            let slab = (z, lo, hi);
            lo = hi;
            Some(slab)
        })
    }

    fn half_mass(&self, lo: f64, hi: f64) -> f64 {
        // Tail probability avoids subtracting two tanh values close to one.
        let tail = |z: f64| 1.0 / (1.0 + (2.0 * z / self.height).exp());
        self.mass * (tail(lo) - tail(hi)) / (self.top / self.height).tanh()
    }
}

fn columns(galaxy: &Galaxy) -> Vec<Column> {
    let mut plan = Vec::new();
    let enclosed = |r: f64| galaxy.gas_mass * disk_part(r / galaxy.disk_scale) / KEEP;
    let mut sum = 0.0;
    for i in 0..94 {
        let x = (f64::from(i) + 0.5) * DX;
        for j in 0..94 {
            let y = (f64::from(j) + 0.5) * DX;
            let r = x.hypot(y);
            if r <= JOIN {
                let weight = DX * DX * galaxy.column(galaxy.gas_mass, r);
                sum += weight;
                plan.push(Column::new(galaxy, [x, y], r, weight, DZ, DX));
            }
        }
    }
    // Normalize the midpoint rule to the analytic mass inside the join.
    let factor = enclosed(JOIN) / (4.0 * sum);
    for column in &mut plan {
        column.mass *= factor;
    }

    // Outside the join use exact annular masses and nearly square sectors.
    // The last annular edge is the original radial quantile.
    let edge = galaxy.disk_scale * disk_radius(KEEP);
    let span = (edge - JOIN) / (STRETCH.powi(RINGS) - 1.0);
    let mut lo = JOIN;
    for k in 1..=RINGS {
        let hi = if k == RINGS {
            edge
        } else {
            JOIN + span * (STRETCH.powi(k) - 1.0)
        };
        let r = 0.5 * (lo + hi);
        let width = hi - lo;
        let octant = (TAU * r / (8.0 * width)).round() as usize;
        let count = (8 * octant) as f64;
        let mass = (enclosed(hi) - enclosed(lo)) / count;
        let step = (DZ * 1.35_f64.powi(k)).min(0.6 * width);
        for j in 0..octant {
            let theta = TAU * (j as f64 + 0.5) / count;
            let (sin, cos) = theta.sin_cos();
            for xy in [[r * cos, r * sin], [r * sin, r * cos]] {
                plan.push(Column::new(galaxy, xy, r, mass, step, width));
            }
        }
        lo = hi;
    }
    plan
}

fn sample(
    plan: &[Column],
    galaxy: &Galaxy,
    heat: f64,
    limit: usize,
) -> Result<Vec<Site>, GradedError> {
    // Count before allocating millions of tuples or evaluating circular speeds.
    let mut count = 0;
    for column in plan {
        let layers = column.slabs().count();
        if layers == 0 || layers > (limit - count) / 8 {
            return Err(GradedError::Limit("layered gas sites", limit));
        }
        count += 8 * layers;
    }
    let mut gas = Vec::new();
    gas.try_reserve_exact(count)
        .map_err(|_| GradedError::InvalidInput("cannot allocate layered gas"))?;
    for column in plan {
        let [x, y] = column.xy;
        let r = column.radius;
        let pressure = galaxy.gas_sound.powi(2) * r / galaxy.disk_scale;
        let omega = (galaxy.circular(r) - pressure).max(0.0).sqrt() / r;
        if !(omega.is_finite() && omega > 0.0) {
            return Err(GradedError::InvalidInput("invalid circular speed"));
        }
        for (z, lo, hi) in column.slabs() {
            let m = column.half_mass(lo, hi);
            if !(lo < z && z < hi && m > 0.0 && m.is_finite()) {
                return Err(GradedError::InvalidInput("invalid layered mass or height"));
            }
            // Adjacent antipodes cancel momentum exactly, including in the tails.
            for z in [z, -z] {
                for y in [y, -y] {
                    let (vx, vy) = (-omega * y, omega * x);
                    gas.push(([x, y, z], [vx, vy, 0.0], m, heat));
                    gas.push(([-x, -y, -z], [-vx, -vy, 0.0], m, heat));
                }
            }
        }
    }
    Ok(gas)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn inner() -> Column {
        Column::new(&Galaxy::barred(), [0.3, 0.4], 0.5, 0.125, DZ, DX)
    }

    #[test]
    fn inner_buffer_has_twenty_eight_positive_slabs() {
        let column = inner();
        assert_eq!(column.height, 0.02);
        assert_eq!(column.top, 0.14);
        let mut total = 0.0;
        assert_eq!(column.slabs().count(), 28);
        for (k, (z, lo, hi)) in column.slabs().enumerate() {
            assert_eq!(z, (k as f64 + 0.5) * 0.005);
            assert_eq!(lo, k as f64 * 0.005);
            assert_eq!(hi, (k + 1) as f64 * 0.005);
            let m = column.half_mass(lo, hi);
            assert!(m > 0.0);
            total += 2.0 * m;
        }
        assert!((total - column.mass).abs() < 1e-15);
    }

    #[test]
    fn fractional_edge_does_not_create_a_sliver() {
        let mut column = inner();
        for (top, count) in [(0.141, 28), (0.144, 29), (0.149, 29), (0.151, 30)] {
            column.top = top;
            let bins: Vec<_> = column.slabs().collect();
            assert_eq!(bins.len(), count);
            assert_eq!(bins.last().unwrap().2, top);
            assert!(bins.iter().all(|&(z, lo, hi)| lo < z && z < hi));
            assert!(bins.windows(2).all(|pair| pair[0].2 == pair[1].1));
        }
    }

    #[test]
    fn exact_cost_or_rejection_before_sampling() {
        let plan = [inner()];
        let galaxy = Galaxy::barred();
        assert_eq!(
            sample(&plan, &galaxy, 216.0, 223),
            Err(GradedError::Limit("layered gas sites", 223))
        );
        let gas = sample(&plan, &galaxy, 216.0, 224).unwrap();
        assert_eq!(gas.len(), 224);
        for pair in gas.as_chunks::<2>().0 {
            let (p, v, m, u) = pair[0];
            assert_eq!(pair[1], (p.map(|x| -x), v.map(|x| -x), m, u));
            assert!(p[0] * v[1] > p[1] * v[0]);
        }
    }
}
