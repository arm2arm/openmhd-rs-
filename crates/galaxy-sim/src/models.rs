//! Disk galaxies as initial conditions.
//!
//! A galaxy has a dark halo and a bulge with the density of Hernquist (1990,
//! ApJ 356, 359), an exponential disk of stars and one of gas. Positions are
//! drawn from the densities. Velocities are Gaussian with the dispersions of the
//! Jeans equations, as in Hernquist (1993, ApJS 86, 389). In the halo and bulge the
//! dispersion holds after speeds near the escape speed are left out. This is close
//! to an equilibrium, not an exact one.

use crate::{
    gas::{Conserved, Gas, GasError, Motion},
    system::{Body, GRAVITY, Kind},
    vector::{Vec3, add, cross, dot, norm, scale, shift, sub},
    voronoi::Domain,
};
use std::f64::consts::{PI, TAU};

mod graded;
mod layered;
pub use graded::{GradedError, assemble_graded};
pub use layered::layered_barred_disc;

/// Properties of one galaxy in kpc, km/s and 10^10 solar masses.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Galaxy {
    pub halo_mass: f64,
    pub halo_scale: f64,
    /// Radius at which the halo ends.
    pub halo_edge: f64,
    pub bulge_mass: f64,
    pub bulge_scale: f64,
    pub disk_mass: f64,
    /// Scale length of stars and gas.
    pub disk_scale: f64,
    /// Scale height of the stars: the density falls as `sech^2(z / height)`.
    pub disk_height: f64,
    pub gas_mass: f64,
    /// Metal fraction of the gas and the old stars.
    pub metals: f64,
    /// Radial over vertical velocity dispersion of the stars.
    pub stretch: f64,
    /// Speed of sound of the gas at the start (isothermal).
    pub gas_sound: f64,
}

impl Default for Galaxy {
    /// A galaxy somewhat like the Milky Way, with a fifth of its disk in gas.
    fn default() -> Self {
        Self {
            halo_mass: 100.0,
            halo_scale: 30.0,
            halo_edge: 200.0,
            bulge_mass: 1.0,
            bulge_scale: 0.6,
            disk_mass: 3.2,
            disk_scale: 3.0,
            disk_height: 0.3,
            gas_mass: 0.8,
            metals: 0.01,
            stretch: 2.0,
            gas_sound: 12.0,
        }
    }
}

impl Galaxy {
    /// A galaxy whose disk dominates inside two scale lengths, so that it forms a bar.
    ///
    /// The disk holds the part [`Galaxy::disk_share`] of the pull there. Fujii et al.
    /// (2018, MNRAS 477, 1451) find that the bar needs `0.146 exp(1.38 / share)` Gyr.
    pub fn barred() -> Self {
        Self {
            halo_mass: 50.0,
            bulge_mass: 0.4,
            disk_mass: 5.0,
            gas_mass: 0.5,
            ..Self::default()
        }
    }

    /// Part of the squared circular speed at 2.2 scale lengths that is due to the disk.
    pub fn disk_share(&self) -> f64 {
        let r = 2.2 * self.disk_scale;
        let rest = Self {
            disk_mass: 0.0,
            gas_mass: 0.0,
            ..*self
        };
        1.0 - rest.circular(r) / self.circular(r)
    }
}

/// Numbers of particles and cells of one galaxy.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Counts {
    pub halo: usize,
    pub bulge: usize,
    pub disk: usize,
    pub gas: usize,
}

/// Matter of one galaxy around the origin, with the disk in the xy plane.
#[derive(Clone, Debug, Default)]
pub struct Matter {
    pub bodies: Vec<Body>,
    /// Position, velocity, mass and thermal energy per mass of the gas.
    pub gas: Vec<(Vec3, Vec3, f64, f64)>,
    /// Places for nearly empty cells around the gas.
    pub around: Vec<Vec3>,
    /// Metal fraction of the gas.
    pub metals: f64,
}

struct Random(u64);

impl Random {
    fn next(&mut self) -> f64 {
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        ((z ^ (z >> 31)) >> 11) as f64 / (1_u64 << 53) as f64
    }

    /// A normal deviate.
    fn normal(&mut self) -> f64 {
        (-2.0 * (1.0 - self.next()).ln()).sqrt() * (TAU * self.next()).cos()
    }

    fn direction(&mut self) -> Vec3 {
        let (height, angle) = (2.0 * self.next() - 1.0, TAU * self.next());
        let flat = (1.0 - height * height).sqrt();
        [flat * angle.cos(), flat * angle.sin(), height]
    }
}

/// Modified Bessel functions `I_n(x) K_n(x)`, from their integrals.
fn bessel(order: i32, x: f64) -> f64 {
    let n = f64::from(order);
    let count = 64;
    let first: f64 = (0..=count)
        .map(|i| {
            let angle = PI * f64::from(i) / f64::from(count);
            let ends = if i == 0 || i == count { 0.5 } else { 1.0 };
            ends * (x * (angle.cos() - 1.0)).exp() * (n * angle).cos()
        })
        .sum::<f64>()
        / f64::from(count);
    let step = 0.02;
    let mut second = 0.0;
    for i in 0..2000 {
        let t = step * f64::from(i);
        let ends = if i == 0 { 0.5 } else { 1.0 };
        let part = (-x * (t.cosh() - 1.0)).exp() * (n * t).cosh();
        second += ends * part * step;
        if part < 1e-16 {
            break;
        }
    }
    first * second
}

/// Mass part inside `x` scale lengths of an exponential disk.
fn disk_part(x: f64) -> f64 {
    1.0 - (1.0 + x) * (-x).exp()
}

/// The radius in scale lengths that holds a part of an exponential disk.
fn disk_radius(part: f64) -> f64 {
    let (mut low, mut high) = (0.0, 60.0);
    for _ in 0..60 {
        let middle = 0.5 * (low + high);
        if disk_part(middle) < part {
            low = middle;
        } else {
            high = middle;
        }
    }
    0.5 * (low + high)
}

/// Width of a Gaussian that has the dispersion `spread` per axis after all speeds
/// above `most` are removed.
fn widened(spread: f64, most: f64) -> f64 {
    // Mean square per axis of a unit Gaussian without speeds above x.
    let left = |x: f64| {
        let (mut square, mut all) = (0.0, 0.0);
        for i in 0..200 {
            let v = x * (f64::from(i) + 0.5) / 200.0;
            let weight = v * v * (-0.5 * v * v).exp();
            square += weight * v * v / 3.0;
            all += weight;
        }
        square / all
    };
    let (mut low, mut high) = (spread, 3.0 * spread.max(most));
    for _ in 0..50 {
        let middle = 0.5 * (low + high);
        if middle * middle * left(most / middle) < spread * spread {
            low = middle;
        } else {
            high = middle;
        }
    }
    0.5 * (low + high)
}

fn hernquist_inside(mass: f64, size: f64, r: f64) -> f64 {
    mass * (r / (r + size)).powi(2)
}

impl Galaxy {
    /// Mass inside a sphere. The disk counts as if it were spherical.
    fn inside(&self, r: f64) -> f64 {
        hernquist_inside(self.halo_mass, self.halo_scale, r.min(self.halo_edge))
            + hernquist_inside(self.bulge_mass, self.bulge_scale, r)
            + (self.disk_mass + self.gas_mass) * disk_part(r / self.disk_scale)
    }

    /// Square of the circular speed in the plane of the disk.
    pub fn circular(&self, r: f64) -> f64 {
        let y = 0.5 * r / self.disk_scale;
        // Freeman (1970, ApJ 160, 811): a thin exponential disk.
        let disk = 2.0 * GRAVITY * (self.disk_mass + self.gas_mass) / self.disk_scale
            * y
            * y
            * (bessel(0, y) - bessel(1, y));
        let halo = hernquist_inside(self.halo_mass, self.halo_scale, r.min(self.halo_edge));
        let bulge = hernquist_inside(self.bulge_mass, self.bulge_scale, r);
        disk + GRAVITY * (halo + bulge) / r
    }

    /// Column density of the disk with the given mass.
    fn column(&self, mass: f64, r: f64) -> f64 {
        mass / (TAU * self.disk_scale.powi(2)) * (-r / self.disk_scale).exp()
    }

    /// Scale height of the gas in the gravity of the whole disk.
    fn gas_height(&self, r: f64) -> f64 {
        let column = self.column(self.disk_mass + self.gas_mass, r);
        (self.gas_sound.powi(2) / (PI * GRAVITY * column)).clamp(0.02, 3.0 * self.disk_height)
    }

    /// Draws all matter. The same seed gives the same galaxy.
    pub fn sample(&self, counts: Counts, seed: u64) -> Matter {
        let mut random = Random(seed);
        let mut matter = Matter {
            metals: self.metals,
            ..Matter::default()
        };
        let halo = (self.halo_mass, self.halo_scale, self.halo_edge);
        let bulge = (self.bulge_mass, self.bulge_scale, 40.0 * self.bulge_scale);
        for (kind, count, (mass, size, edge)) in [
            (Kind::Dark, counts.halo, halo),
            (Kind::Bulge, counts.bulge, bulge),
        ] {
            self.sphere(
                kind,
                count,
                mass,
                size,
                edge,
                &mut random,
                &mut matter.bodies,
            );
        }
        self.stars(counts.disk, &mut random, &mut matter.bodies);
        self.gas(counts.gas, &mut random, &mut matter);
        matter
    }

    #[allow(clippy::too_many_arguments)]
    fn sphere(
        &self,
        kind: Kind,
        count: usize,
        mass: f64,
        size: f64,
        edge: f64,
        random: &mut Random,
        bodies: &mut Vec<Body>,
    ) {
        if count == 0 || mass == 0.0 {
            return;
        }
        let part = hernquist_inside(1.0, size, edge);
        let each = part * mass / count as f64;
        // Table of the isotropic Jeans equation and the potential on radii r_i.
        let nodes = 400;
        let radius = |i: usize| edge * 10.0_f64.powf(5.0 * (i as f64 / nodes as f64 - 1.0));
        let density = |r: f64| 1.0 / (r * (r + size).powi(3));
        let pull = |r: f64| GRAVITY * self.inside(r) / (r * r);
        let mut pressure = vec![0.0; nodes + 1];
        let mut potential = vec![0.0; nodes + 1];
        potential[nodes] = -GRAVITY * self.inside(edge) / edge;
        for i in (0..nodes).rev() {
            let (a, b) = (radius(i), radius(i + 1));
            let middle = (a * b).sqrt();
            // Simpson's rule in ln r.
            let width = (b / a).ln() / 6.0;
            let rule =
                |f: &dyn Fn(f64) -> f64| width * (a * f(a) + 4.0 * middle * f(middle) + b * f(b));
            pressure[i] = pressure[i + 1] + rule(&|r| density(r) * pull(r));
            potential[i] = potential[i + 1] - rule(&pull);
        }
        let most = |i: usize| 0.95 * (-2.0 * potential[i]).sqrt();
        let widths: Vec<f64> = (0..=nodes)
            .map(|i| widened((pressure[i] / density(radius(i))).sqrt(), most(i)))
            .collect();
        let first = bodies.len();
        for k in 0..count {
            // One radius from each of `count` equal parts of the mass.
            let root = (part * (k as f64 + random.next()) / count as f64).sqrt();
            let r = (size * root / (1.0 - root)).max(radius(0));
            let place = nodes as f64 * (1.0 + (r / edge).log10() / 5.0);
            let slot = (place as usize).min(nodes - 1);
            let between = |table: &[f64]| {
                table[slot] + (place - slot as f64) * (table[slot + 1] - table[slot])
            };
            let spread = between(&widths);
            let most = 0.95 * (-2.0 * between(&potential)).sqrt();
            let velocity = loop {
                let v = [(); 3].map(|()| spread * random.normal());
                if norm(v) < most {
                    break v;
                }
            };
            bodies.push(Body {
                id: 0,
                kind,
                mass: each,
                position: scale(r, random.direction()),
                velocity,
                metals: if kind == Kind::Dark {
                    0.0
                } else {
                    each * self.metals
                },
                born: 0.0,
            });
        }
        rest(&mut bodies[first..]);
    }

    fn stars(&self, count: usize, random: &mut Random, bodies: &mut Vec<Body>) {
        let first = bodies.len();
        let each = self.disk_mass / count.max(1) as f64;
        for k in 0..count {
            let part = 0.999 * (k as f64 + random.next()) / count as f64;
            let r = (self.disk_scale * disk_radius(part)).max(1e-3);
            let angle = TAU * random.next();
            let height =
                self.disk_height * (2.0 * random.next() - 1.0).clamp(-0.999, 0.999).atanh();
            let (speed, spin) = (self.circular(r), 1e-3 * r);
            // Epicyclic over twice the angular frequency, squared.
            let growth = (self.circular(r + spin) - self.circular(r - spin)) / (2.0 * spin);
            let shape = (0.5 * (1.0 + 0.5 * r * growth / speed)).clamp(0.25, 1.0);
            let column = self.column(self.disk_mass + self.gas_mass, r);
            let across = PI * GRAVITY * column * self.disk_height;
            // Near the centre the dispersion must stay below the circular speed.
            let radial = (self.stretch.powi(2) * across).min(0.5 * speed);
            let drift = speed + radial * (1.0 - shape - 2.0 * r / self.disk_scale);
            let turning = drift.max(0.0).sqrt() + (shape * radial).sqrt() * random.normal();
            let outward = radial.sqrt() * random.normal();
            let (sin, cos) = angle.sin_cos();
            bodies.push(Body {
                id: 0,
                kind: Kind::Disk,
                mass: each,
                position: [r * cos, r * sin, height],
                velocity: [
                    outward * cos - turning * sin,
                    outward * sin + turning * cos,
                    across.min(radial).sqrt() * random.normal(),
                ],
                metals: each * self.metals,
                born: 0.0,
            });
        }
        rest(&mut bodies[first..]);
    }

    /// Cells of equal mass, spread evenly with irrational steps, and places for
    /// empty cells above, below and outside the gas.
    fn gas(&self, count: usize, random: &mut Random, matter: &mut Matter) {
        let each = self.gas_mass / count.max(1) as f64;
        let energy = self.gas_sound.powi(2) / (2.0 / 3.0);
        let (golden, other) = (0.618_033_988_749_894_9, 0.754_877_666_246_692_8);
        for k in 0..count {
            let i = k as f64;
            let r = self.disk_scale * disk_radius(0.995 * (i + 0.5) / count as f64);
            let angle = TAU * (i * golden).fract() + 1e-3 * random.next();
            let layer = (1.99 * ((i * other).fract() - 0.5)).atanh();
            let height = self.gas_height(r) * layer;
            let (sin, cos) = angle.sin_cos();
            // The pressure falls outwards and carries a part of the gas.
            let support = self.gas_sound.powi(2) * r / self.disk_scale;
            let speed = (self.circular(r) - support).max(0.0).sqrt();
            let velocity = [-speed * sin, speed * cos, 0.0];
            matter
                .gas
                .push(([r * cos, r * sin, height], velocity, each, energy));
        }
        let edge = self.disk_scale * disk_radius(0.995);
        for k in 0..count {
            let i = k as f64 + 0.5;
            let angle = TAU * (i * golden).fract();
            let (sin, cos) = angle.sin_cos();
            // Layers that hug the gas above and below.
            let r = edge * (i / count as f64).sqrt();
            let layer = 3.5 * 1.6_f64.powf(5.0 * (i * other).fract());
            let side = if k % 2 == 0 { 1.0 } else { -1.0 };
            matter
                .around
                .push([r * cos, r * sin, side * layer * self.gas_height(r)]);
            // A ball around the disk that thins out.
            if k % 4 == 0 {
                let r = edge * 8.0_f64.powf(random.next());
                let place = scale(r, random.direction());
                if (place[0].hypot(place[1])) > 1.05 * edge || place[2].abs() > 0.3 * edge {
                    matter.around.push(place);
                }
            }
        }
    }
}

/// Removes the mean position and velocity.
fn rest(bodies: &mut [Body]) {
    let mass: f64 = bodies.iter().map(|body| body.mass).sum();
    let (mut place, mut speed) = ([0.0; 3], [0.0; 3]);
    for body in &*bodies {
        place = shift(place, body.mass / mass, body.position);
        speed = shift(speed, body.mass / mass, body.velocity);
    }
    for body in bodies {
        body.position = sub(body.position, place);
        body.velocity = sub(body.velocity, speed);
    }
}

impl Matter {
    /// Tilts the disk by `tilt` about the direction `node` in its plane, then
    /// moves everything.
    pub fn placed(mut self, tilt: f64, node: f64, position: Vec3, velocity: Vec3) -> Self {
        let axis = [node.cos(), node.sin(), 0.0];
        let (sin, cos) = tilt.sin_cos();
        let turn = |x: Vec3| {
            let along = scale((1.0 - cos) * dot(axis, x), axis);
            add(add(scale(cos, x), scale(sin, cross(axis, x))), along)
        };
        for body in &mut self.bodies {
            body.position = add(position, turn(body.position));
            body.velocity = add(velocity, turn(body.velocity));
        }
        for cell in &mut self.gas {
            cell.0 = add(position, turn(cell.0));
            cell.1 = add(velocity, turn(cell.1));
        }
        for place in &mut self.around {
            *place = add(position, turn(*place));
        }
        self
    }
}

/// Positions and velocities of two bodies on a parabolic orbit in the xy plane,
/// `distance` apart and before their closest approach at `closest`.
pub fn parabola(masses: [f64; 2], distance: f64, closest: f64) -> [(Vec3, Vec3); 2] {
    let total = masses[0] + masses[1];
    let speed = (2.0 * GRAVITY * total / distance).sqrt();
    let across = (2.0 * GRAVITY * total * closest).sqrt() / distance;
    let inward = (speed * speed - across * across).sqrt();
    let (apart, moving) = ([distance, 0.0, 0.0], [-inward, across, 0.0]);
    let part = |k: usize| masses[1 - k] / total * if k == 0 { -1.0 } else { 1.0 };
    [0, 1].map(|k| (scale(part(k), apart), scale(part(k), moving)))
}

/// Puts galaxies into the middle of a closed box of the given width, filled with
/// thin hot gas of the given density and thermal energy per mass.
pub fn assemble(
    galaxies: Vec<Matter>,
    width: f64,
    thin: f64,
    heat: f64,
) -> Result<(Gas, Vec<Body>), GasError> {
    assemble_with(galaxies, width, thin, heat, |sites, around| {
        let middle = [0.5 * width; 3];
        sites.extend(around.into_iter().map(|place| add(middle, place)));
        let coarse = 14_u32;
        let mut random = Random(99);
        sites.extend((0..coarse.pow(3)).map(|i| {
            [i % coarse, i / coarse % coarse, i / coarse.pow(2)]
                .map(|k| width * (f64::from(k) + 0.3 + 0.4 * random.next()) / f64::from(coarse))
        }));
        Ok(())
    })
}

// Only the atmospheric sites vary. Keep disc and body ordering, box translation
// and the conversion from specific to conserved quantities in one place.
fn assemble_with<E: From<GasError>>(
    galaxies: Vec<Matter>,
    width: f64,
    thin: f64,
    heat: f64,
    atmosphere: impl FnOnce(&mut Vec<Vec3>, Vec<Vec3>) -> Result<(), E>,
) -> Result<(Gas, Vec<Body>), E> {
    let middle = [0.5 * width; 3];
    let domain = Domain::cube(width, false);
    let (mut bodies, mut sites, mut filled) = (Vec::new(), Vec::new(), Vec::new());
    let mut around = Vec::new();
    for galaxy in galaxies {
        bodies.extend(galaxy.bodies);
        for (place, velocity, mass, energy) in galaxy.gas {
            sites.push(add(middle, place));
            filled.push((velocity, mass, energy, galaxy.metals));
        }
        around.extend(galaxy.around);
    }
    for (id, body) in bodies.iter_mut().enumerate() {
        body.id = id as u64;
        body.position = add(middle, body.position);
    }
    atmosphere(&mut sites, around)?;
    if let Some(site) = sites.iter().position(|site| !domain.contains(*site)) {
        return Err(GasError::Mesh(crate::voronoi::MeshError::Outside(site)).into());
    }
    let empty = vec![Conserved::default(); sites.len()];
    let mut gas = Gas::restore(domain, 5.0 / 3.0, Motion::Flow, sites, empty)?;
    for (cell, q) in gas.cells.iter_mut().enumerate() {
        *q = if let Some(&(velocity, mass, energy, metals)) = filled.get(cell) {
            Conserved {
                mass,
                momentum: scale(mass, velocity),
                energy: mass * (energy + 0.5 * dot(velocity, velocity)),
                tracers: [metals * mass, 0.0, 0.0, 0.0],
            }
        } else {
            let mass = thin * gas.mesh.shapes[cell].volume;
            Conserved {
                mass,
                momentum: [0.0; 3],
                energy: mass * heat,
                tracers: [0.0; 4],
            }
        };
    }
    Ok((gas, bodies))
}
