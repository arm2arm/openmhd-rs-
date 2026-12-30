//! Partition actual kick work on moving cosmological volumes.
//! All diagnostics are passive. Only the joint acceleration enters the kicks.
use super::*;
use cosmology::VolumeForces;
use measure::row;
use mhd_vector_pot::operators3::independent_divergences;

#[path = "short.rs"]
pub(super) mod short;

#[derive(Clone, Copy, PartialEq)]
enum Trace {
    None,
    Short,
    Balance,
}

#[derive(Clone, Copy, Debug)]
pub(super) struct Case {
    setup: Setup,
    nx: usize,
    nd: usize,
    tree: bool,
    gauge: bool,
    zero: bool,
}

impl Case {
    pub(super) fn parse(args: &[&str]) -> Result<Self> {
        let [
            law @ ("tree" | "long" | "dense"),
            seed @ ("guide" | "zero" | "uniform" | "gauge"),
            n @ ("3" | "6" | "12" | "24"),
            steps @ ("2" | "4"),
        ] = args
        else {
            return Err("expected power tree|long|dense uniform|zero|guide|gauge NX STEPS".into());
        };
        let setup = Setup::parse(&[
            "expanding",
            if *seed == "uniform" {
                "uniform"
            } else {
                "offset"
            },
            "30",
            steps,
        ])?;
        let nx = n.parse()?;
        let tree = *law == "tree";
        let zero = *seed == "zero";
        let gauge = *seed == "gauge";
        check(
            if tree {
                (nx <= 6 && *seed == "guide") || (nx == 3 && zero && setup.steps == 4)
            } else if *law == "dense" {
                *seed == "guide"
            } else {
                !zero && (setup.offset || nx == 3)
            },
            "unregistered power control",
        )?;
        Ok(Self {
            setup,
            nx,
            nd: if *law == "dense" { 15 } else { 3 },
            tree,
            gauge,
            zero,
        })
    }
    fn tag(self) -> String {
        format!(
            "volume-power-v1-{}-{}-{}-{}",
            self.nx, self.tree, self.gauge, self.zero
        )
    }
    fn checkpoint_tag(self) -> String {
        if self.nd == 3 {
            self.tag()
        } else {
            format!("{}-dm{}", self.tag(), self.nd)
        }
    }
    fn seed(self) -> Result<(PeriodicMhd3, Vec<Point>)> {
        let b = if self.zero { 0. } else { 0.5 * guide() };
        State::product_seed(
            self.setup,
            [0., b, 0.],
            self.nx,
            self.nd,
            if self.gauge { 5e-5 } else { 0. },
            if self.setup.offset { 0. } else { 1.25e-5 },
            false,
        )
    }
}
fn guide() -> f64 {
    0.25 * MG.sqrt()
}

struct Part {
    label: &'static str,
    gas: Vec<Vec3>,
    dm: Vec<Vec3>,
    u: f64,
}

struct Gravity {
    field: VolumeForces,
    parts: Vec<Part>,
    u: f64,
    phi: Vec<f64>,
}

// Subtract the independently recomputed short cross and joint long fields
// only on the same target catalogue, with the same geometry epoch.
fn remainder(all: &[Vec3], long: &[Vec3], cross: &[Vec3]) -> Vec<Vec3> {
    (0..all.len())
        .map(|i| from_fn(|k| all[i][k] - long[i][k] - cross[i][k]))
        .collect()
}

impl Gravity {
    fn evaluate(
        pm: &ParticleMesh,
        gas: &PeriodicMhd3,
        dm: &[Point],
        case: Case,
        trace: Option<&mut String>,
    ) -> Result<Self> {
        let g = gas.geometry();
        let m: Vec<_> = gas.cells().iter().map(|x| x.conserved[0]).collect();
        let map = pm.treepm_volume_long(g, NODE_LIMIT)?;
        let long = map.forces(g, &m, dm, 1.)?;
        let p = map.interactions(g, &m, dm, 1.)?;
        let mut parts = vec![
            Part {
                label: "lg",
                gas: p.from_gas.gas,
                dm: vec![[0.; 3]; dm.len()],
                u: p.gas_self,
            },
            Part {
                label: "lx",
                gas: p.from_particles.gas,
                dm: p.from_gas.particles,
                u: p.gas_particle,
            },
            Part {
                label: "ld",
                gas: vec![[0.; 3]; m.len()],
                dm: p.from_particles.particles,
                u: p.particle_pairs,
            },
        ];
        let (field, u, phi, particle_phi) = if case.tree {
            let f = map.treepm_reference(g, &m, dm, 1., 0, WORK_LIMIT)?;
            let x = if let Some(text) = trace {
                short::inspect(&map, gas, dm, case, &m, &f, text)?
            } else {
                map.short_cross(g, &m, dm, 1., 0, WORK_LIMIT)?
            };
            check(x.energy == f.short_cross, "short cross replay")?;
            parts.extend([
                Part {
                    label: "sg",
                    gas: remainder(&f.acceleration.gas, &long.gas, &x.acceleration.gas),
                    dm: vec![[0.; 3]; dm.len()],
                    u: f.short_gas,
                },
                Part {
                    label: "sd",
                    gas: vec![[0.; 3]; m.len()],
                    dm: remainder(
                        &f.acceleration.particles,
                        &long.particles,
                        &x.acceleration.particles,
                    ),
                    u: f.short_points,
                },
                Part {
                    label: "sx",
                    gas: x.acceleration.gas,
                    dm: x.acceleration.particles,
                    u: f.short_cross,
                },
            ]);
            let u = f.energy();
            (f.acceleration, u, f.gas_potential, f.particle_potential)
        } else {
            let e = map.energy(g, &m, dm, 1.)?;
            (
                long,
                e.deposited - e.particle_diagonal,
                e.gas_potential,
                e.particle_potential,
            )
        };
        let identity = 0.5
            * m.iter()
                .copied()
                .chain(dm.iter().map(Point::mass))
                .zip(phi.iter().chain(&particle_phi))
                .map(|(mass, v)| mass * v)
                .sum::<f64>();
        check(
            (u - identity).abs() <= 2e-11
                && (parts.iter().map(|x| x.u).sum::<f64>() - u).abs() <= 1e-11,
            "binding decomposition",
        )?;
        for (i, &v) in field.gas.iter().chain(&field.particles).enumerate() {
            let error = from_fn(|k| {
                v[k] - parts
                    .iter()
                    .map(|x| {
                        if i < m.len() {
                            x.gas[i][k]
                        } else {
                            x.dm[i - m.len()][k]
                        }
                    })
                    .sum::<f64>()
            });
            check(
                norm(error) <= 1e-11 && (case.setup.offset || norm(v) <= 1e-10),
                "force decomposition or uniform acceleration",
            )?;
        }
        let force = from_fn(|k| m.iter().zip(&field.gas).map(|(m, a)| m * a[k]).sum());
        let reaction = from_fn(|k| {
            dm.iter()
                .zip(&field.particles)
                .map(|(p, a)| p.mass() * a[k])
                .sum::<f64>()
                + force[k]
        });
        check(
            norm(reaction) <= 2e-11
                && (!case.setup.offset || gas.time() != 0. || norm(force) > 1e-10),
            "combined force",
        )?;
        Ok(Self {
            field,
            parts,
            u,
            phi,
        })
    }

    fn kick(
        &self,
        gas: &mut PeriodicMhd3,
        dm: &mut [Point],
        factor: f64,
        drift: f64,
        text: &mut String,
    ) -> Result<(f64, f64)> {
        let old = gas.cells().to_vec();
        let points = dm.to_vec();
        gas.kick_synchronized_mhd(&self.field.gas, factor)?;
        let (wd, err) = kick_points(dm, &self.field.particles, factor, drift)?;
        let mut wg = 0.;
        let mut error = err;
        let mut pg = Vec::<Vec3>::new();
        for (i, (a, b)) in old.iter().zip(gas.cells()).enumerate() {
            let momentum = from_fn(|k| 0.5 * (a.conserved[k + 1] + b.conserved[k + 1]));
            pg.push(momentum);
            let de = b.conserved[4] - a.conserved[4];
            wg += de;
            error += (de - factor * dot(momentum, self.field.gas[i])).abs();
        }
        check(error <= 1e-10, "mechanical kick work")?;
        let mut total = 0.;
        for part in &self.parts {
            let net = from_fn(|k| {
                old.iter()
                    .zip(&part.gas)
                    .map(|(s, g)| s.conserved[0] * g[k])
                    .sum::<f64>()
                    + dm.iter()
                        .zip(&part.dm)
                        .map(|(p, g)| p.mass() * g[k])
                        .sum::<f64>()
            });
            check(norm(net) <= 2e-11, "interaction recoil")?;
            let gas_work = factor
                * pg.iter()
                    .zip(&part.gas)
                    .map(|(&p, &a)| dot(p, a))
                    .sum::<f64>();
            let dm_work = factor
                * points
                    .iter()
                    .zip(dm.iter())
                    .zip(&part.dm)
                    .map(|((p, q), &g)| {
                        let v = from_fn(|k| {
                            0.5 * (p.canonical_momentum()[k] + q.canonical_momentum()[k])
                        });
                        p.mass() * dot(v, g)
                    })
                    .sum::<f64>();
            total += gas_work + dm_work;
            row(
                text,
                &format!("PART key={}", part.label),
                "u gas dm recoil",
                &[part.u, gas_work, dm_work, norm(net)],
            )?;
        }
        check((total - wg - wd).abs() <= 1e-14, "partitioned kick work")?;
        Ok((wg, wd))
    }
}

fn source(gas: &mut PeriodicMhd3, a: f64, b: f64) -> Result<f64> {
    let old = gas.cells().to_vec();
    let primitive = gas.primitives().to_vec();
    let work = gas.expand_synchronized_mhd(a, b)?;
    let mut expected = 0.;
    let scale = (b / a).sqrt();
    for (i, (x, y)) in old.iter().zip(gas.cells()).enumerate() {
        let q = primitive[i];
        let energy = 0.5 * gas.geometry().cells()[i].volume * dot(q.magnetic, q.magnetic);
        expected += (b - a) / a * energy;
        check(
            x.conserved[..4] == y.conserved[..4]
                && (gas.primitives()[i].pressure / q.pressure - 1.).abs() <= 1e-10
                && (y.phi - x.phi * scale.powi(3)).abs() <= 1e-12
                && (0..3).all(|k| {
                    (y.potential[k] - scale * x.potential[k]).abs() <= 1e-12
                        && (gas.field()[i][k] / b.sqrt() - q.magnetic[k] / a.sqrt()).abs()
                            <= 1e-10 * guide()
                }),
            "expansion state",
        )?;
    }
    check(
        (work - expected).abs() <= 1e-10 * expected.abs(),
        "expansion work",
    )?;
    Ok(work)
}

fn integrals(gas: &PeriodicMhd3, b: &[Vec3]) -> Vec<[f64; 8]> {
    gas.cells()
        .iter()
        .enumerate()
        .map(|(i, x)| {
            let mut v = [0.; 8];
            v[..5].copy_from_slice(&x.conserved);
            v[5..].copy_from_slice(&b[i].map(|u| u * gas.geometry().cells()[i].volume));
            v
        })
        .collect()
}

fn kinetic(dm: &[Point]) -> f64 {
    dm.iter()
        .map(|p| {
            let v = p.canonical_momentum();
            0.5 * p.mass() * dot(v, v)
        })
        .sum()
}

fn energy(gas: &PeriodicMhd3) -> f64 {
    gas.cells().iter().map(|c| c.conserved[4]).sum()
}

struct Run {
    case: Case,
    gas: PeriodicMhd3,
    points: Vec<Point>,
    step: usize,
}

impl Run {
    fn new(case: Case) -> Result<Self> {
        let (gas, points) = case.seed()?;
        Ok(Self {
            case,
            gas,
            points,
            step: 0,
        })
    }

    fn save(&self) -> Result<Vec<u8>> {
        self.gas.checkpoint_bytes(&State::metadata(
            &self.case.checkpoint_tag(),
            self.case.setup,
            self.step,
            &self.points,
        ))
    }

    fn restore(case: Case, bytes: &[u8]) -> Result<Self> {
        let (gas, data) = PeriodicMhd3::from_checkpoint(bytes)?;
        let (step, points) = State::read_inventory(
            &case.checkpoint_tag(),
            case.setup,
            gas.time(),
            &data,
            9 * case.nd,
        )?;
        let run = Self {
            case,
            gas,
            points,
            step,
        };
        check(run.save()? == bytes, "power checkpoint roundtrip")?;
        Ok(run)
    }

    fn observe(&self, text: &mut String) -> Result<()> {
        let case = self.case;
        let a = case.setup.a(self.step);
        let gas = &self.gas;
        let n = case.nx * 9;
        let mut p: Vec3 = [0.; 3];
        let mut flux: Vec3 = [0.; 3];
        let mut div: Vec3 = [0.; 3];
        let mut mode = 0.;
        let mut surface = 0.;
        let mut mg = 0.;
        let mut deformation = 0_f64;
        let mut phi_max = 0_f64;
        let mut md = 0.;
        let d = &independent_divergences(gas.geometry(), &[gas.field()])?[0];
        let b0 = if case.zero { 0. } else { 1. };
        check(
            gas.cells().len() == n && self.points.len() == 9 * case.nd,
            "species counts",
        )?;
        for (i, c) in gas.geometry().cells().iter().enumerate() {
            let q = gas.primitives()[i];
            let cell = gas.cells()[i];
            let v = c.volume;
            let x = c.generator.position[0] + c.centroid_offset[0];
            let width = (12. * c.central_second_moment()?[0][0] / v).sqrt();
            check(
                c.generator.id.entity() == EntityId::new(1, i as u64)
                    && c.incidences.len() == 6
                    && q.pressure > 0.
                    && q.density > 0.
                    && (width - 9. * v).abs() <= 1e-11,
                "gas geometry or material state",
            )?;
            mg += cell.conserved[0];
            let bc = gas.field()[i].map(|u| u / a.sqrt());
            let phi = cell.phi / a.powf(1.5);
            phi_max = phi_max.max(phi.abs());
            deformation = deformation.max((v * n as f64 - 1.).abs());
            for k in 0..3 {
                p[k] += cell.conserved[k + 1];
                flux[k] += v * bc[k] / guide();
                let value = [d.cell_ls[i], d.face_mean[i], d.face_limited[i]][k];
                check(value.is_finite(), "nonfinite divergence")?;
                div[k] = div[k].max(v.cbrt() * value.abs() / (a.sqrt() * guide()));
            }
            mode += measure::mode(x, width, v * (bc[1] / guide() - b0))[0];
            surface += (bc[1] / guide() * width * case.nx as f64 - b0).powi(2) / n as f64;
            if !case.setup.offset {
                check(
                    norm(q.velocity) <= 1e-10
                        && (q.density / MG - 1.).abs() <= 1e-10
                        && (q.pressure / PRESSURE - 1.).abs() <= 1e-10
                        && norm([bc[0], bc[1] - guide(), bc[2]]) <= 1e-10 * guide(),
                    "uniform solution",
                )?;
            }
            if self.step == case.setup.steps {
                let [vx, vy, vz] = q.velocity;
                row(
                    text,
                    &format!("CELL id={i}"),
                    "x width bx by bz vx vy vz phi",
                    &[x, width, bc[0], bc[1], bc[2], vx, vy, vz, phi],
                )?;
            }
        }
        for point in &self.points {
            md += point.mass();
            for (x, v) in p.iter_mut().zip(point.canonical_momentum()) {
                *x += v * point.mass();
            }
        }
        flux[1] -= b0;
        check(
            (mg / MG - 1.).abs() <= 1e-10
                && (md / MD - 1.).abs() <= 1e-10
                && norm(p) <= 1e-10
                && norm(flux) <= 1e-10,
            "mass, momentum or flux",
        )?;
        row(
            text,
            &format!("STATE i={}", self.step),
            "a eg kd mg md momentum flux deformation mode surface phi ls mean limited",
            &[
                a,
                energy(gas),
                kinetic(&self.points),
                mg,
                md,
                norm(p),
                norm(flux),
                deformation,
                mode,
                surface.sqrt(),
                phi_max,
                div[0],
                div[1],
                div[2],
            ],
        )
    }

    fn advance_record(&mut self, pm: &ParticleMesh, mode: Trace) -> Result<String> {
        let trace = mode != Trace::None;
        let mut text = String::new();
        let t = self.case.setup.interval(self.step)?;
        let mid = (t.a * t.b).sqrt();
        let gas = &mut self.gas;
        let dm = &mut self.points;
        let (eg, kd) = (energy(gas), kinetic(dm));
        let open = Gravity::evaluate(pm, gas, dm, self.case, trace.then_some(&mut text))?;
        let (g0, d0) = open.kick(gas, dm, t.k0, t.drift, &mut text)?;
        let w0 = source(gas, t.a, mid)?;
        let mut before = integrals(gas, gas.field());
        let report = gas.step_with_motion(MOTION, t.drift, 100_000)?;
        for s in [&report.predictor, &report.corrector] {
            check(
                s.max_gcl_residual <= 1e-12
                    && s.solve.true_residual <= 1e-9
                    && s.min_density > 0.
                    && s.min_pressure > 0.
                    && s.exchanges.len() == 3 * before.len(),
                "moving stage",
            )?;
        }
        let target = &report.corrector.target_field;
        let after = integrals(gas, target);
        let mismatch = target
            .iter()
            .zip(gas.field())
            .map(|(u, v)| norm(from_fn(|k| u[k] - v[k])))
            .fold(0., f64::max);
        let w1 = source(gas, mid, t.b)?;
        let close = Gravity::evaluate(pm, gas, dm, self.case, trace.then_some(&mut text))?;
        let (g1, d1) = close.kick(gas, dm, t.k1, 0., &mut text)?;
        let phi = |i: usize| 0.5 * (t.a * open.phi[i] + t.b * close.phi[i]);
        let mut face = 0.;
        let mut transported = 0.;
        for (key, f) in &report.corrector.exchanges {
            let FaceKey3::Interior { lo, hi, .. } = key else {
                return Err("nonperiodic exchange".into());
            };
            let (i, j) = (
                lo.entity().counter() as usize,
                hi.entity().counter() as usize,
            );
            if mode == Trace::Balance {
                row(&mut text, &format!("FACE lo={i} hi={j}"), "mass", &[f[0]])?;
            }
            for (k, v) in f.iter().enumerate() {
                before[i][k] -= v;
                before[j][k] += v;
            }
            face += f[0] * (phi(i) - phi(j));
            transported += f[0].abs();
        }
        let incidence = before
            .iter()
            .flatten()
            .zip(after.iter().flatten())
            .map(|(a, b)| (a - b).abs())
            .sum::<f64>();
        let deg = energy(gas) - eg;
        let dkd = kinetic(dm) - kd;
        let defect = deg + dkd - w0 - w1 + 0.5 * (t.a + t.b) * (close.u - open.u);
        self.step += 1;
        check(
            incidence <= 1e-11
                && (deg - w0 - w1 - g0 - g1).abs() <= 1e-10
                && (dkd - d0 - d1).abs() <= 1e-10
                && gas.time() == self.case.setup.time(self.step)?,
            "incidence, work or time",
        )?;
        row(
            &mut text,
            &format!("STEP i={}", self.step),
            "k0 drift k1 u0 u1 wg wd w0 w1 defect face transported incidence target gcl",
            &[
                t.k0,
                t.drift,
                t.k1,
                open.u,
                close.u,
                g0 + g1,
                d0 + d1,
                w0,
                w1,
                defect,
                face,
                transported,
                incidence,
                mismatch,
                report
                    .corrector
                    .max_gcl_residual
                    .max(report.predictor.max_gcl_residual),
            ],
        )?;
        self.observe(&mut text)?;
        Ok(text)
    }
}

fn trace_mode(case: Case, balance: bool) -> Result<Trace> {
    if balance {
        check(case.tree && case.nd == 3, "balance requires full TreePM")?;
        Ok(Trace::Balance)
    } else {
        Ok(Trace::None)
    }
}

pub(super) fn run(case: Case, balance: bool) -> Result<()> {
    let mode = trace_mode(case, balance)?;
    let start = Instant::now();
    let pm = ParticleMesh::gaussian_split(case.setup.pm, 1., SOFTENING)?;
    let mut run = Run::new(case)?;
    let mut initial = String::new();
    run.observe(&mut initial)?;
    if case.nd != 3 {
        println!(
            "LOAD nx={} count={} mass={:.17e}",
            case.nd,
            run.points.len(),
            run.points[0].mass()
        );
    }
    println!(
        "CASE tag={} steps={} offset={}",
        case.tag(),
        case.setup.steps,
        case.setup.offset
    );
    print!("{initial}");
    let mut checkpoint = None;
    let mut tail = Vec::new();
    for i in 1..=case.setup.steps {
        let text = run.advance_record(&pm, mode)?;
        print!("{text}");
        if case.setup.steps == 4 && i == 2 {
            checkpoint = Some(run.save()?);
        }
        if i > 2 {
            tail.push(text);
        }
    }
    let bytes = run.save()?;
    if let Some(mid) = checkpoint {
        let mut copy = Run::restore(case, &mid)?;
        for text in tail {
            check(
                copy.advance_record(&pm, mode)? == text,
                "different resumed trajectory",
            )?;
        }
        check(copy.save()? == bytes, "different final checkpoint")?;
        println!("RESTART middle={} final={}", digest(&mid), digest(&bytes));
    }
    println!(
        "END final={} rss={} seconds={:.6}",
        digest(&bytes),
        peak_kib()?,
        start.elapsed().as_secs_f64()
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn balance_scope() -> Result<()> {
        for law in ["tree", "long", "dense"] {
            let case = Case::parse(&[law, "guide", "6", "4"])?;
            assert!(trace_mode(case, false)? == Trace::None);
            assert_eq!(trace_mode(case, true).is_ok(), law == "tree");
        }
        let zero = Case::parse(&["tree", "zero", "3", "4"])?;
        assert!(trace_mode(zero, true)? == Trace::Balance);
        Ok(())
    }

    #[test]
    fn particle_inventory() -> Result<()> {
        let dense = Case::parse(&["dense", "guide", "3", "4"])?;
        let base = Case::parse(&["long", "guide", "3", "4"])?;
        let run = Run::new(dense)?;
        let original = Run::new(base)?;
        assert_eq!(run.points.len(), 135);
        assert_eq!(
            run.gas.checkpoint_bytes(b"")?,
            original.gas.checkpoint_bytes(b"")?
        );
        for (i, p) in original.points.iter().enumerate() {
            assert_eq!(p.position(), run.points[i * 5].position());
            assert!((p.mass() - 5. * run.points[i * 5].mass()).abs() < 1e-17);
        }
        let bytes = run.save()?;
        assert!(Run::restore(base, &bytes).is_err());
        assert_eq!(Run::restore(dense, &bytes)?.points, run.points);
        assert!(Case::parse(&["dense", "gauge", "12", "4"]).is_err());
        Ok(())
    }

    #[test]
    fn power_seed_identity() -> Result<()> {
        let case = Case::parse(&["tree", "guide", "3", "4"])?;
        let run = Run::new(case)?;
        let (gas, dm) = State::seed(case.setup, [0., 0.125 * MG.sqrt(), 0.])?;
        assert_eq!(gas.checkpoint_bytes(b"")?, run.gas.checkpoint_bytes(b"")?);
        assert_eq!(dm, run.points);
        let saved = run.save()?;
        for other in [
            ["long", "guide", "3", "4"],
            ["tree", "guide", "6", "4"],
            ["tree", "zero", "3", "4"],
        ] {
            assert!(Run::restore(Case::parse(&other)?, &saved).is_err());
        }
        assert!(Case::parse(&["tree", "guide", "12", "4"]).is_err());
        Ok(())
    }

    #[test]
    fn longitudinal_source() -> Result<()> {
        let case = Case::parse(&["long", "gauge", "6", "2"])?;
        let mut r = Run::new(case)?;
        let before = energy(&r.gas);
        let work = source(&mut r.gas, 0.25, 1.)?;
        assert!((energy(&r.gas) - before - work).abs() < 1e-14);
        assert!(r.gas.cells().iter().any(|c| c.potential[0].abs() > 1e-5));
        for &b in r.gas.field() {
            assert!(norm([b[0], b[1] - guide(), b[2]]) < 1e-14);
        }
        Ok(())
    }
}
