//! Reciprocal short interaction of a uniform polyhedron and a point.
//! Integrate the shifted potential over the boundary for force. For
//! energy the radial flux has a nonzero tail even outside the cutoff.
use super::{
    ComovingParticle, Error, ValidatedGeometry3, Vec3, VolumeCic, VolumeForces, allocate,
    integrate, positive,
};
use crate::{split::tree::ShortPotential, wrap};
use mhd_core::{cross, dot};
use std::array::from_fn;

/// Only gas–particle terms. Potentials are mass derivatives at fixed
/// geometry. Each species' mass-weighted potential sum equals the energy.
#[derive(Debug, PartialEq)]
pub struct ShortCross {
    pub acceleration: VolumeForces,
    pub gas_potential: Vec<f64>,
    pub particle_potential: Vec<f64>,
    pub energy: f64,
    /// Total edge and radial Gauss nodes, including volume primitives.
    pub evaluations: usize,
}

fn sub(a: Vec3, b: Vec3) -> Vec3 {
    from_fn(|k| a[k] - b[k])
}

struct Rule {
    profile: ShortPotential,
    panels: usize,
    limit: usize,
    used: usize,
}

type Integral = Result<[f64; 2], Error>;

impl Rule {
    fn gauss(
        &mut self,
        lo: f64,
        hi: f64,
        mut eval: impl FnMut(&mut Self, f64) -> Integral,
    ) -> Integral {
        const NODES: [(f64, f64); 4] = [
            (0.183_434_642_495_649_8, 0.362_683_783_378_362),
            (0.525_532_409_916_329, 0.313_706_645_877_887_3),
            (0.796_666_477_413_626_7, 0.222_381_034_453_374_5),
            (0.960_289_856_497_536_3, 0.101_228_536_290_376_3),
        ];
        if self.panels > (self.limit - self.used) / 8 {
            return Err(Error::Allocation);
        }
        self.used += 8 * self.panels;
        let width = (hi - lo) / self.panels as f64;
        let mut sum = [0.; 2];
        for i in 0..self.panels {
            let center = lo + (i as f64 + 0.5) * width;
            for (x, w) in NODES {
                for t in [center - 0.5 * width * x, center + 0.5 * width * x] {
                    let values = eval(self, t)?;
                    for (s, v) in sum.iter_mut().zip(values) {
                        *s += 0.5 * width * w * v;
                    }
                }
            }
        }
        Ok(sum)
    }

    // Integrate s K(s) against (1-t,t) in t ∈ [0,1], s = d + t Δ.
    // Normalize before integrating so nearly normal rays never require
    // subtracting two almost equal values of an antiderivative.
    fn radial(&mut self, d: f64, gap: f64) -> Integral {
        if d >= self.profile.cutoff {
            return Ok([0.; 2]);
        }
        if gap == 0. {
            return Ok([0.5 * d * self.profile.value(d); 2]);
        }
        let mut sums = [0.; 2];
        let mut lo = 0.;
        for r in self.profile.knots {
            let hi = ((r - d) / gap).min(1.);
            if hi > lo {
                let v = self.gauss(lo, hi, |rule, t| {
                    let s = d + gap * t;
                    let k = s * rule.profile.value(s);
                    Ok([(1. - t) * k, t * k])
                })?;
                sums[0] += v[0];
                sums[1] += v[1];
                lo = hi;
            }
            if r >= self.profile.cutoff || hi == 1. {
                break;
            }
        }
        Ok(sums)
    }

    // Face triangle from the normal projection of the source to an edge.
    // Integrate in the ray direction first, including its linear Jacobian.
    // h is the signed plane distance and m = ∫₀^|h| s² K(s) ds.
    fn ray(&mut self, h: f64, m: f64, q: Vec3) -> Integral {
        let d = h.abs();
        let square = dot(q, q);
        let r = d.hypot(square.sqrt());
        if r == 0. {
            return Ok([0.5 * self.profile.value(0.), 0.]);
        }
        let gap = square / (r + d);
        let [a, b] = self.radial(d, gap)?;
        let force = (a + b) / (r + d);
        let energy = (h.signum() * m / r + h * (gap / r) * a) / (r + d);
        Ok([force, energy])
    }

    fn edge(&mut self, a: Vec3, b: Vec3, n: Vec3, h: f64, m: f64) -> Integral {
        let signed = dot(n, cross(a, b));
        if signed == 0. {
            return Ok([0.; 2]);
        }
        let e = sub(b, a);
        let length = positive(dot(e, e).sqrt(), "short edge length")?;
        let closest = -dot(a, e) / (length * length);
        let at = |t: f64| -> Vec3 { from_fn(|k| a[k] + t * e[k]) };
        let norm = |v: Vec3| dot(v, v).sqrt();
        let distance = norm(at(closest));
        // The closest point and the intersections with the radial knots
        // partition an edge into intervals monotone in distance.
        let mut cuts = [0.; 3 + 2 * 8];
        cuts[1] = 1.;
        cuts[2] = closest.clamp(0., 1.);
        for (pair, knot) in cuts[3..]
            .as_chunks_mut::<2>()
            .0
            .iter_mut()
            .zip(self.profile.knots)
        {
            let d = ((knot - distance).max(0.) * (knot + distance)).sqrt() / length;
            pair[0] = (closest - d).clamp(0., 1.);
            pair[1] = (closest + d).clamp(0., 1.);
        }
        cuts.sort_unstable_by(f64::total_cmp);
        let mut sum = [0.; 2];
        for interval in cuts.windows(2) {
            let (mut t, mut end) = (interval[0], interval[1]);
            if end <= closest {
                std::mem::swap(&mut t, &mut end);
            }
            while t != end {
                let step = 0.5 * norm(at(t)).max(self.profile.knots[0]) / length;
                let next = if (end - t).abs() <= step {
                    end
                } else {
                    t + step.copysign(end - t)
                };
                if !next.is_finite() || next == t {
                    return Err(Error::Nonrepresentable("short edge panel"));
                }
                let v = self.gauss(t.min(next), t.max(next), |rule, x| {
                    let p = at(x);
                    rule.ray(h, m, from_fn(|k| p[k] - h * n[k]))
                })?;
                sum[0] += v[0];
                sum[1] += v[1];
                t = next;
            }
        }
        Ok(sum.map(|v| signed * v))
    }

    // Coordinates and oriented polygons are in the generator's chart.
    fn image(&mut self, g: &ValidatedGeometry3, i: usize, p: Vec3) -> Result<(Vec3, f64), Error> {
        let mut force = [0.; 3];
        let mut potential = 0.;
        for face in integrate::faces(g, i)? {
            let n = face.outward_normal();
            let h = dot(n, sub(face.centroid_offset(), p));
            if h <= -self.profile.cutoff {
                return Ok(([0.; 3], 0.));
            }
            let d = h.abs().min(self.profile.cutoff);
            let m = d * d * self.radial(0., d)?[1];
            let mut a = sub(
                face.vertices()
                    .last()
                    .ok_or(Error::Invalid("empty gas face"))?,
                p,
            );
            for v in face.vertices() {
                let b = sub(v, p);
                let [f, u] = self.edge(a, b, n, h, m)?;
                potential += u;
                for k in 0..3 {
                    force[k] -= f * n[k];
                }
                a = b;
            }
        }
        Ok((force, potential))
    }
}

impl VolumeCic<'_> {
    /// Short gas–point interaction for the matched Gaussian split. Replace
    /// only the cross terms of the direct reference. Neither gas self nor
    /// point pairs enter here. Each refinement bisects all quadrature panels.
    /// The budget bounds both quadrature nodes and the combined input count.
    pub fn short_cross(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
        refinement: u32,
        max_evaluations: usize,
    ) -> Result<ShortCross, Error> {
        self.validate(geometry, masses)?;
        positive(gravity, "short gravity")?;
        let split = self
            .mesh
            .split
            .as_ref()
            .ok_or(Error::Invalid("expected a Gaussian long map"))?;
        let gas = masses.len();
        let dark = particles.len();
        gas.checked_add(dark)
            .filter(|&n| n <= max_evaluations)
            .ok_or(Error::Allocation)?;
        let mut ids = Vec::new();
        ids.try_reserve_exact(dark).map_err(|_| Error::Allocation)?;
        ids.extend(particles.iter().map(ComovingParticle::id));
        ids.sort_unstable();
        for pair in ids.windows(2) {
            if pair[0] == pair[1] {
                return Err(Error::DuplicateParticle(pair[0]));
            }
        }
        let mut rule = Rule {
            profile: split.short_potential(),
            panels: 1usize.checked_shl(refinement).ok_or(Error::Allocation)?,
            limit: max_evaluations,
            used: 0,
        };
        let mut out = ShortCross {
            acceleration: VolumeForces {
                gas: allocate(gas, [0.; 3])?,
                particles: allocate(dark, [0.; 3])?,
            },
            gas_potential: allocate(gas, 0.)?,
            particle_potential: allocate(dark, 0.)?,
            energy: 0.,
            evaluations: 0,
        };
        let length = self.mesh.box_length;
        for (i, &mass) in masses.iter().enumerate() {
            let cell = &geometry.cells()[i];
            let mut low = [f64::INFINITY; 3];
            let mut high = [f64::NEG_INFINITY; 3];
            for face in integrate::faces(geometry, i)? {
                for v in face.vertices() {
                    for k in 0..3 {
                        low[k] = low[k].min(v[k]);
                        high[k] = high[k].max(v[k]);
                    }
                }
            }
            for (j, p) in particles.iter().enumerate() {
                // A Voronoi cell is bounded by the generator's own periodic
                // bisectors. Since the cutoff is below L/2 only the nearest
                // image and its immediate neighbours can reach the cell.
                let origin = sub(
                    p.position().map(|x| wrap(x, length)),
                    cell.generator.position,
                )
                .map(|x| x - length * (x / length).round());
                let mut force = [0.; 3];
                let mut value = 0.;
                for code in 0..27 {
                    let x =
                        from_fn(|k| origin[k] + length * ((code / [1, 3, 9][k] % 3) as f64 - 1.));
                    let delta: Vec3 = from_fn(|k| x[k] - x[k].clamp(low[k], high[k]));
                    if dot(delta, delta) >= rule.profile.cutoff.powi(2) {
                        continue;
                    }
                    let (f, u) = rule.image(geometry, i, x)?;
                    value += u;
                    for k in 0..3 {
                        force[k] += f[k];
                    }
                }
                let potential = gravity * (value / cell.volume);
                out.gas_potential[i] += p.mass() * potential;
                out.particle_potential[j] += mass * potential;
                out.energy += mass * (p.mass() * potential);
                for (k, v) in force.into_iter().enumerate() {
                    let pair = mass * (p.mass() * (gravity * (v / cell.volume)));
                    out.acceleration.gas[i][k] += pair;
                    out.acceleration.particles[j][k] -= pair;
                }
            }
        }
        for (f, mass) in out
            .acceleration
            .gas
            .iter_mut()
            .chain(&mut out.acceleration.particles)
            .zip(
                masses
                    .iter()
                    .copied()
                    .chain(particles.iter().map(ComovingParticle::mass)),
            )
        {
            for x in f {
                *x /= mass;
                if !x.is_finite() {
                    return Err(Error::Nonrepresentable("short cross acceleration"));
                }
            }
        }
        if !out.energy.is_finite()
            || !out
                .gas_potential
                .iter()
                .chain(&out.particle_potential)
                .all(|x| x.is_finite())
        {
            return Err(Error::Nonrepresentable("short cross potential"));
        }
        out.evaluations = rule.used;
        Ok(out)
    }
}
