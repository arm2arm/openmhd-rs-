//! Isolated, coplanar disks and live spherical halos. Units kpc, Myr, Msun.
//! See benchmarks/galaxy/isolated-merger for the physical scope and checks.
#[path = "merger/initial.rs"]
mod initial;
#[path = "merger/voronoi.rs"]
mod voronoi;
use cosmology::{ComovingParticle, EntityId, ParticleId, Vec3, isolated_share_with_lanes};
use mhd_core::dot;
use mhd_parallel::RankTeam;
use mpi::{Threading, collective::SystemOperation, topology::SimpleCommunicator, traits::*};
use std::{
    f64::consts::{PI, TAU},
    fs::File,
    io::{BufWriter, Write},
    num::NonZeroUsize,
    time::Instant,
};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
const N: usize = 10_000;
const KM: f64 = 0.001022712165045695;
const G: f64 = 4.30091727003628e-6 * KM * KM;
const CS: f64 = 22. * KM;
const EPS: f64 = 1.1;

#[derive(Clone, Copy)]
struct Body {
    x: Vec3,
    v: Vec3,
    mass: f64,
}
fn shift(a: Vec3, h: f64, b: Vec3) -> Vec3 {
    std::array::from_fn(|k| a[k] + h * b[k])
}
fn norm(x: Vec3) -> f64 {
    dot(x, x).sqrt()
}
/// Only the original 2 Myr encounter with this mass ordering is supported.
/// The Slurm script also verifies the file against the archived outer hash.
fn restore(b: &mut [Body], bytes: &[u8]) -> Result<(usize, f64)> {
    let len = 16 + (27 + 4 * N * 6 + 2 * N) * 8;
    if b.len() != 4 * N
        || bytes.len() != len + 32
        || mhd_io::digest(&[&bytes[..len]]) != bytes[len..]
    {
        return Err("invalid encounter snapshot length or checksum".into());
    }
    let mut r = mhd_io::Decoder::new(&bytes[..len]);
    let step = r.usize()?;
    if step == 0 || r.usize()? != 2 {
        return Err("wrong encounter layout".into());
    }
    let data = r.floats::<27>()?;
    if data[0] != step as f64 * 2. || data.iter().any(|v| !v.is_finite()) {
        return Err("wrong encounter time".into());
    }
    for p in b {
        p.x = r.floats()?;
        p.v = r.floats()?;
        if p.x.iter().chain(&p.v).any(|x| !x.is_finite()) {
            return Err("invalid snapshot state".into());
        }
    }
    for _ in 0..2 * N {
        if !(1e-12..=PI * 1.5 * 1.5 + 1e-8).contains(&r.float()?) {
            return Err("invalid gas area".into());
        }
    }
    r.finish()?;
    Ok((step, data[9]))
}

#[test]
fn rejects_partial_or_corrupt_continuation() {
    let mut b = initial::bodies(2);
    let mut bytes = vec![0; 16 + (27 + 4 * N * 6 + 2 * N) * 8 + 32];
    assert!(restore(&mut b, &bytes).is_err());
    bytes.pop();
    assert!(restore(&mut b, &bytes).is_err());
}

struct Gravity {
    field: Vec<Vec3>,
    energy: f64,
    relative: f64,
    exact: u64,
    grouped: u64,
}
struct Run<'a> {
    world: &'a SimpleCommunicator,
    team: RankTeam,
    ng: usize,
    theta: f64,
}

impl Run<'_> {
    fn force(&self, b: &[Body]) -> Result<Gravity> {
        let particles = b
            .iter()
            .enumerate()
            .map(|(i, p)| {
                ComovingParticle::from_canonical_momentum(
                    ParticleId::new(EntityId::new(73, i as u64)),
                    p.mass,
                    p.x,
                    p.v,
                )
            })
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let rank = self.world.rank() as usize;
        let size = NonZeroUsize::new(self.world.size() as usize).unwrap();
        let theta = self.theta;
        let short = self.team.install(|| {
            isolated_share_with_lanes(
                &particles,
                G,
                EPS,
                theta,
                rank,
                size,
                NonZeroUsize::new(48).unwrap(),
            )
        })?;
        let mut f = vec![[0.; 3]; b.len()];
        self.world.all_reduce_into(
            short.acceleration.as_flattened(),
            f.as_flattened_mut(),
            SystemOperation::sum(),
        );
        let mut energy = 0.;
        self.world
            .all_reduce_into(&short.energy, &mut energy, SystemOperation::sum());
        let mut counts = [0u64; 3];
        let counts_local = [
            short.exact_pairs,
            short.accepted_groups,
            short.covered_pairs,
        ];
        self.world
            .all_reduce_into(&counts_local[..], &mut counts[..], SystemOperation::sum());
        if counts[2] != (b.len() * (b.len() - 1) / 2) as u64 {
            return Err("missing or duplicate pairs".into());
        }
        let mut net = [0.; 3];
        let mut sum = 0.;
        for (p, &a) in b.iter().zip(&f) {
            net = shift(net, p.mass, a);
            sum += p.mass * norm(a);
        }
        let relative = norm(net) / sum;
        if !relative.is_finite() || relative >= 1e-10 {
            return Err("invalid gravity residual".into());
        }
        for a in &mut f[..self.ng * N] {
            a[2] = 0.;
        }
        Ok(Gravity {
            field: f,
            energy,
            relative,
            exact: counts[0],
            grouped: counts[1],
        })
    }

    fn audit(&self, b: &[Body], a: &Gravity) -> Result<f64> {
        let world = self.world;
        // Exact full-source sums on a stratified sample of both components.
        let rows: Vec<_> = self.team.install(|| {
            mhd_parallel::map(256, |k| {
                let i = k * b.len() / 256;
                let r = b[i].x;
                let mut reference = [0.; 3];
                for (j, p) in b.iter().enumerate() {
                    if j == i {
                        continue;
                    }
                    let delta = shift(p.x, -1., r);
                    let d = norm(delta);
                    let h = 2.8 * EPS;
                    let x = d / h;
                    let enclosed = if x >= 1. {
                        1.
                    } else if x < 0.5 {
                        (32. / 3. - 192. / 5. * x * x + 32. * x.powi(3)) * x.powi(3)
                    } else {
                        (64. / 3. - 48. * x + 192. / 5. * x * x - 32. / 3. * x.powi(3)) * x.powi(3)
                            - 1. / 15.
                    };
                    if d > 0. {
                        reference = shift(reference, G * p.mass * enclosed / d.powi(3), delta);
                    }
                }
                (i, reference)
            })
        });
        let (mut num, mut den) = (0., 0.);
        for (i, mut reference) in rows {
            if i < self.ng * N {
                reference[2] = 0.;
            }
            num += norm(shift(reference, -1., a.field[i])).powi(2);
            den += dot(reference, reference);
        }
        let e = (num / den).sqrt();
        if world.rank() == 0 {
            println!("AUDIT {e:.12e}");
        }
        if !e.is_finite() || e >= 0.03 {
            return Err("sampled force error".into());
        }
        Ok(e)
    }

    fn frame(
        &self,
        step: usize,
        b: &[Body],
        gravity: &Gravity,
        time: f64,
        work: f64,
    ) -> Result<(f64, f64)> {
        let gas = &b[..self.ng * N];
        let cells = self.team.install(|| voronoi::mesh(gas));
        let mut core = [[0.; 3]; 4];
        let mut radius = [0.; 4];
        for (j, chunk) in b.as_chunks::<N>().0.iter().enumerate() {
            let mut ids: Vec<usize> = (0..N).collect();
            let mut center;
            loop {
                center = ids
                    .iter()
                    .fold([0.; 3], |q, &i| shift(q, 1. / ids.len() as f64, chunk[i].x));
                if ids.len() <= 256 {
                    break;
                }
                let d = |&i: &usize| {
                    dot(
                        shift(chunk[i].x, -1., center),
                        shift(chunk[i].x, -1., center),
                    )
                };
                let n = ids.len() / 2;
                ids.select_nth_unstable_by(n, |i, j| d(i).total_cmp(&d(j)));
                ids.truncate(n);
            }
            core[j] = center;
            let mut r: Vec<_> = chunk
                .iter()
                .map(|p| norm(shift(p.x, -1., center)))
                .collect();
            radius[j] = *r.select_nth_unstable_by(N / 2, |x, y| x.total_cmp(y)).1;
        }
        let gs = norm(shift(core[0], -1., core[1]));
        let ds = norm(shift(core[2], -1., core[3]));
        let kinetic = b.iter().map(|p| 0.5 * p.mass * dot(p.v, p.v)).sum::<f64>();
        let v_max = b.iter().map(|p| norm(p.v)).fold(0., f64::max);
        let mut momentum = [0.; 3];
        let mut angular = 0.;
        for p in b {
            momentum = shift(momentum, p.mass, p.v);
            angular += p.mass * (p.x[0] * p.v[1] - p.x[1] * p.v[0]);
        }
        let drift = momentum[0].hypot(momentum[1])
            / (self.ng as f64 * (initial::DISK + initial::HALO) * KM);
        let min_area = cells.iter().map(|c| c.area).fold(f64::INFINITY, f64::min);
        let vals = [
            time,
            gs,
            ds,
            kinetic,
            gravity.energy,
            angular,
            drift,
            v_max / KM,
            min_area,
            work,
            gravity.relative,
        ];
        if vals.iter().any(|x| !x.is_finite()) || drift > 1e-5 || v_max > 2. || min_area < 1e-12 {
            return Err(format!("invalid state {vals:?}").into());
        }
        let mut out = mhd_io::Encoder::new();
        out.usize(step);
        out.usize(self.ng);
        out.floats(&vals);
        out.floats(&radius);
        for x in core {
            out.floats(&x);
        }
        for p in b {
            out.floats(&p.x);
            out.floats(&p.v);
        }
        for c in &cells {
            out.float(c.area);
        }
        let data = out.finish();
        let hash = mhd_io::digest(&[&data]);
        let mut all = vec![0u8; 32 * self.world.size() as usize];
        self.world.all_gather_into(&hash[..], &mut all[..]);
        if all.as_chunks::<32>().0.iter().any(|s| *s != hash) {
            return Err("ranks disagree".into());
        }
        if self.world.rank() == 0 {
            let mut file = BufWriter::new(File::create_new(format!("frame-{step:06}.bin"))?);
            file.write_all(&data)?;
            file.write_all(&hash)?;
            file.flush()?;
            println!("FRAME {step} {vals:?} {radius:?} {core:?}");
        }
        Ok((gs, ds))
    }

    fn evolve(
        &self,
        limit: usize,
        delta: f64,
        interval: usize,
        follow: Option<&str>,
    ) -> Result<()> {
        let start = Instant::now();
        let mut b = initial::bodies(self.ng);
        let (first, mut loss) = if let Some(path) = follow {
            if self.ng != 2
                || delta != 2.
                || interval != 10
                || self.theta != 0.4
                || self.world.size() != 2
            {
                return Err("unsupported encounter continuation".into());
            }
            let saved = restore(&mut b, &std::fs::read(path)?)?;
            if saved.0 >= limit || saved.0 % interval != 0 {
                return Err("invalid continuation interval".into());
            }
            saved
        } else {
            (0, 0.)
        };
        let mut gravity = self.force(&b)?;
        self.audit(&b, &gravity)?;
        if first == 0 {
            initial::spin(&mut b, &gravity.field, self.ng);
        }
        let n = self.ng * N;
        self.frame(first, &b, &gravity, first as f64 * delta, loss)?;
        let mut gravity_sec = 0.;
        let mut hydro_sec = 0.;
        let mut compact = 0.;
        let mut count = 0;
        for step in first + 1..=limit {
            for (p, &a) in b.iter_mut().zip(&gravity.field) {
                p.v = shift(p.v, 0.5 * delta, a);
            }
            let tick = Instant::now();
            let (gas, dm) = b.split_at_mut(n);
            for p in dm {
                p.x = shift(p.x, delta, p.v);
            }
            // Drift-kick-drift substeps for the two-dimensional gas.
            let dt = delta / 2.;
            for _ in 0..2 {
                for p in gas.iter_mut() {
                    p.x = shift(p.x, 0.5 * dt, p.v);
                }
                let cells = self.team.install(|| voronoi::mesh(gas));
                loss += voronoi::kick(gas, &cells, dt);
                for p in gas.iter_mut() {
                    p.x = shift(p.x, 0.5 * dt, p.v);
                }
            }
            hydro_sec += tick.elapsed().as_secs_f64();
            let tick = Instant::now();
            gravity = self.force(&b)?;
            gravity_sec += tick.elapsed().as_secs_f64();
            for (p, &a) in b.iter_mut().zip(&gravity.field) {
                p.v = shift(p.v, 0.5 * delta, a);
            }
            count = step;
            if step % interval == 0 || step == limit {
                let time = delta * step as f64;
                let (gs, ds) = self.frame(step, &b, &gravity, time, loss)?;
                if self.world.rank() == 0 {
                    println!(
                        "COST {step} {:.4} {:.4} {:.4} {} {}",
                        start.elapsed().as_secs_f64(),
                        gravity_sec,
                        hydro_sec,
                        gravity.exact,
                        gravity.grouped
                    );
                }
                if self.ng == 2 && gs < 5. && ds < 10. && step % interval == 0 {
                    compact += interval as f64 * delta;
                } else {
                    compact = 0.;
                }
                if first == 0 && compact >= 750. + interval as f64 * delta {
                    break;
                }
            }
        }
        self.audit(&b, &gravity)?;
        if self.world.rank() == 0 {
            println!("END {count} {compact} {:.3}", start.elapsed().as_secs_f64());
        }
        Ok(())
    }
}

fn run(world: &SimpleCommunicator) -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (args, follow) = match args.as_slice() {
        [args @ .., opt, path] if opt == "--follow-remnant" => (args, Some(path.as_str())),
        _ => (args.as_slice(), None),
    };
    let [workers, ng, limit, dt, output, theta] = args else {
        return Err("THREADS GALAXIES STEPS DT_MYR EVERY THETA".into());
    };
    let (ng, dt, output, limit) = (ng.parse()?, dt.parse()?, output.parse()?, limit.parse()?);
    if !(matches!(ng, 1 | 2) && 0. < dt && dt <= 2.) || output == 0 || limit == 0 {
        return Err("unsupported encounter".into());
    }
    let team = RankTeam::new(workers.parse()?)?;
    let sim = Run {
        world,
        team,
        ng,
        theta: theta.parse()?,
    };
    sim.evolve(limit, dt, output, follow)
}

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    if let Err(e) = run(&world) {
        eprintln!("merger error {e}");
        world.abort(1);
    }
}
