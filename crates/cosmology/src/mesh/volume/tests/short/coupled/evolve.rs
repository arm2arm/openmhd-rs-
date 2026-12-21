//! Actual coupled gas and particle drift with two gravity levels.
use super::*;
use crate::{TreePmKicks, VolumeKickBins};
use mhd_io::{Decoder, Encoder};
use mhd_vector_pot::operators3::independent_divergence;
use moving_mesh::three_d::{fit::FitOrder3, operator_mesh::OperatorMesh3};
const WIDTH: f64 = 1. / 1024.;
const VELOCITY: Vec3 = [0.125, -0.0625, 0.03125];

struct Run {
    gas: AdaptiveSteps3,
    points: Vec<ComovingParticle>,
}

impl Run {
    fn new(side: usize) -> Result<Self> {
        let (domain, sites) = fixture(side, 0., [0.; 3]);
        let velocity = sites.iter().map(|g| (g.id, VELOCITY)).collect();
        let eos = IdealGas::new(5. / 3.)?;
        let model = Model3 {
            eos,
            mean_field: MEAN,
            reference_velocity: [0.; 3],
            field_scale: 1.,
        };
        let gas = PeriodicMhd3::new(domain, &sites, velocity, model, |c| {
            let gas = Primitive {
                velocity: [0.; 3],
                density: 1.,
                pressure: 1.,
                magnetic: MEAN,
            };
            Ok(CellState3 {
                conserved: eos.conservative(gas)?.map(|x| x * c.volume),
                potential: [0.; 3],
                phi: 0.,
            })
        })?;
        let caps = (0..sites.len())
            .map(|i| if i % 2 == 0 { WIDTH / 2. } else { WIDTH / 4. })
            .collect();
        let steps = MovingSteps3::new(
            gas,
            MeshMotion3::Prescribed,
            2. * WIDTH,
            WIDTH / 2.,
            100_000,
        )?
        .with_cell_step_caps(caps)?;
        Ok(Self {
            gas: AdaptiveSteps3::new(steps, 42, 0)?,
            points: particles()?,
        })
    }

    fn save(&self) -> Result<Vec<u8>> {
        let mut w = Encoder::new();
        w.bytes(b"treepm-volume-kick-test-v1");
        w.usize(self.points.len());
        for p in &self.points {
            w.u64(p.id().entity().namespace());
            w.u64(p.id().entity().counter());
            w.float(p.mass());
            w.floats(&p.position());
            w.floats(&p.canonical_momentum());
        }
        self.gas.checkpoint_bytes(&w.finish())
    }

    fn open(bytes: &[u8]) -> Result<Self> {
        let (gas, meta) = AdaptiveSteps3::from_checkpoint(bytes)?;
        let mut r = Decoder::new(&meta);
        assert_eq!(r.bytes()?, b"treepm-volume-kick-test-v1");
        assert_eq!(r.usize()?, 3);
        let mut points = Vec::new();
        for p in particles()? {
            let id = ParticleId::new(EntityId::new(r.u64()?, r.u64()?));
            let mass = r.float()?;
            assert_eq!((id, mass), (p.id(), p.mass()));
            points.push(ComovingParticle::from_canonical_momentum(
                id,
                mass,
                r.floats()?,
                r.floats()?,
            )?);
        }
        r.finish()?;
        let run = Self { gas, points };
        assert_eq!(run.save()?, bytes);
        Ok(run)
    }

    fn totals(&self) -> [f64; 6] {
        let mut row = [0.; 6];
        for c in self.gas.synchronized().cells() {
            for (s, x) in row.iter_mut().zip(c.conserved) {
                *s += x;
            }
        }
        for p in &self.points {
            let q = p.canonical_momentum();
            for (k, v) in q.iter().enumerate() {
                row[k + 1] += p.mass() * v;
            }
            row[5] += 0.5 * p.mass() * mhd_core::dot(q, q);
        }
        row
    }
}

fn diagnostics(s: &PeriodicMhd3) -> Result<[f64; 5]> {
    let g = s.geometry();
    let max_a = max_abs(s.cells().iter().flat_map(|c| c.potential));
    let max_b = max_abs(s.field().iter().flatten().copied());
    eprintln!(
        "TREEPM_FIELD {} {:.17e} {max_a:.17e} {max_b:.17e}",
        g.cells().len(),
        s.time()
    );
    let ops = OperatorMesh3::from_validated(g)?;
    let fits = (0..g.cells().len())
        .map(|i| ops.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&ops, s.field(), &fits)?;
    let mut mean = [0.; 3];
    let mut pressure = f64::INFINITY;
    for (q, c) in s.primitives().iter().zip(g.cells()) {
        assert!(q.density > 0. && q.pressure > 0.);
        pressure = pressure.min(q.pressure);
        for (x, b) in mean.iter_mut().zip(q.magnetic) {
            *x += c.volume * b / 8.;
        }
    }
    let error = difference(&mean, &MEAN);
    let row = [
        pressure,
        error,
        max_abs(div.cell_ls),
        max_abs(div.face_mean),
        max_abs(div.face_limited),
    ];
    assert!(error < 1e-9 && row.iter().all(|v| v.is_finite()));
    Ok(row)
}

fn drift(points: &mut [ComovingParticle], field: &[Vec3], tick: u32, dt: f64) -> Result<f64> {
    let mut work = 0.;
    assert_eq!(points.len(), field.len());
    for (p, a) in points.iter_mut().zip(field) {
        let mut x = p.position();
        let mut q = p.canonical_momentum();
        for open in [false, true] {
            if (!open && tick == 0) || (open && tick == 2) {
                continue;
            }
            for k in 0..3 {
                let dv = 0.5 * dt * a[k];
                let v = q[k];
                q[k] += dv;
                work += 0.5 * p.mass() * dv * (q[k] + v);
                if open {
                    x[k] = crate::wrap(x[k] + dt * q[k], 2.);
                }
            }
        }
        *p = ComovingParticle::from_canonical_momentum(p.id(), p.mass(), x, q)?;
    }
    Ok(work)
}

#[derive(Debug, PartialEq)]
struct Block {
    cells: usize,
    mixed_faces: usize,
    solves: usize,
    short_work: usize,
    max_net: f64,
    gcl: f64,
    work: [f64; 2],
    work_error: [f64; 2],
    binding: [f64; 2],
    total_change: f64,
    diagnostics: [f64; 5],
}
impl Run {
    fn advance(&mut self, pm: &ParticleMesh, fine: bool, reject: bool) -> Result<Block> {
        let before = self.totals();
        let start = self.gas.synchronized();
        let site = start.geometry().cells()[0].generator;
        let time = start.time();
        let level = |id: u64| if fine { 1 } else { (id % 2) as u8 };
        let gas_levels: Vec<_> = start
            .geometry()
            .cells()
            .iter()
            .map(|c| level(c.generator.id.entity().counter()))
            .collect();
        let point_levels: Vec<_> = self
            .points
            .iter()
            .map(|p| level(p.id().entity().counter()))
            .collect();
        let bins = VolumeKickBins::new(start.geometry(), &gas_levels, &self.points, &point_levels)?;
        assert_eq!(bins.intervals(), 2);
        let mut kicks = TreePmKicks::new(pm, &bins, G, 0, NODES, WORK)?;
        let mut trial = self.points.clone();
        let mut binding = [0.; 2];
        let mut next = 0;
        let mut solves = 0;
        let mut short_work = 0;
        let mut max_net = 0_f64;
        let mut work = [0.; 2];
        let reports = self
            .gas
            .advance_kdk_block(WIDTH, bins.depth(), |state, tick| {
                assert_eq!(tick, next);
                next += 1;
                assert_eq!(state.time(), time + f64::from(tick) * WIDTH / 2.);
                let m = masses(state);
                let k = kicks.evaluate(state.geometry(), &m, &trial, tick)?;
                solves += k.long_solves;
                short_work += k.short_evaluations;
                if tick == 1 {
                    assert!(k.binding.is_none());
                } else {
                    binding[(tick / 2) as usize] = k.binding.ok_or("missing endpoint energy")?;
                }
                let mut net = [0.; 3];
                let field = k.weighted;
                for (mass, a) in m
                    .into_iter()
                    .chain(trial.iter().map(ComovingParticle::mass))
                    .zip(field.gas.iter().chain(&field.particles))
                {
                    for (s, x) in net.iter_mut().zip(a) {
                        *s += mass * x;
                    }
                }
                max_net = max_net.max(max_abs(net));
                assert!(max_net < 2e-11);
                work[1] += drift(&mut trial, &field.particles, tick, WIDTH / 2.)?;
                if reject && tick == 2 {
                    return Err("injected final TreePM failure".into());
                }
                Ok(field.gas)
            })?;
        assert_eq!((next, reports.len()), (3, 2));
        assert!(self.points.iter().zip(&trial).all(|(p, q)| p.id() == q.id()
            && p.mass() == q.mass()
            && p.position() != q.position()));
        self.points = trial;
        let end = self.gas.synchronized();
        let moved = end.geometry().cells()[0].generator;
        assert_eq!(moved.id, site.id);
        for (k, v) in VELOCITY.iter().enumerate() {
            let dx = moved.position[k] - site.position[k] - v * WIDTH;
            assert!((dx - 2. * (dx / 2.).round()).abs() < 1e-12);
        }
        let mut gcl = 0_f64;
        let mut mixed_faces = 0;
        for r in reports {
            work[0] += r.opening.work + r.closing.work;
            assert!(r.opening.work_residual + r.closing.work_residual < 1e-10);
            for t in r.events {
                mixed_faces += t.event.committed_mixed_faces;
                gcl = gcl.max(t.max_gcl);
                assert!(t.event.min_pressure > 0. && t.event.min_density > 0.);
            }
        }
        assert!(gcl < 1e-12 && mixed_faces > 0);
        let after = self.totals();
        assert!(difference(&before[..4], &after[..4]) < 1e-10);
        let work_error = from_fn(|i| after[4 + i] - before[4 + i] - work[i]);
        assert!(work_error.iter().all(|v| v.abs() < 1e-10));
        assert!(work.iter().all(|v| v.is_finite() && *v != 0.));
        let total_change = after[4] - before[4] + after[5] - before[5] + binding[1] - binding[0];
        let block = Block {
            cells: end.cells().len(),
            mixed_faces,
            solves,
            short_work,
            max_net,
            gcl,
            work,
            work_error,
            binding,
            total_change,
            diagnostics: diagnostics(end)?,
        };
        eprintln!("TREEPM_BLOCK {fine} {block:?}");
        Ok(block)
    }

    fn edit(&mut self, pm: &ParticleMesh, insert: bool, old: f64) -> Result<(Generator3, f64)> {
        let before = self.totals();
        let initial_count = self.gas.synchronized().cells().len() - usize::from(!insert);
        let unit = 8. / initial_count as f64;
        let (low, high, kind) = if insert {
            (0., 0.95 * unit, CellAction3::Split)
        } else {
            (0.7 * unit, f64::INFINITY, CellAction3::Merge)
        };
        let checkpoint = self.save()?;
        let result = self.gas.adapt_mass_coupled(low, high, 1, |a, b| {
            assert_eq!(a.time(), b.time());
            let g = b.geometry();
            let field = pm.treepm_volume_long(g, NODES)?.treepm_reference(
                g,
                &masses(b),
                &self.points,
                G,
                0,
                WORK,
            )?;
            Ok(field.energy())
        });
        if result.is_err() {
            assert_eq!(self.save()?, checkpoint);
        }
        let (changes, prepared) = result?;
        let new = prepared.ok_or("missing companion on edit")?;
        assert_eq!(changes.len(), 1);
        assert_eq!(changes[0].action, kind);
        let delta = difference(&before, &self.totals());
        assert!(delta < 1e-10);
        let d = diagnostics(self.gas.synchronized())?;
        eprintln!("TREEPM_EDIT {kind:?} {delta:.17e} {:.17e} {d:?}", new - old);
        Ok((changes[0].site, new))
    }
}
/// The two faces between opposite samples cancel on a 2³ lattice. Before
/// the solver rejected this curl, the block passed and left |A| near 1.5e8,
/// which the first split exposed. TREEPM_KICKS.md records that failure.
#[test]
fn two_site_block_rejects_the_unresolved_curl() -> Result<()> {
    for fine in [false, true] {
        let mut run = Run::new(2)?;
        let old = run.save()?;
        let error = run.advance(&mesh(), fine, false).unwrap_err();
        assert!(error.to_string().contains("unresolved curl"), "{error}");
        assert_eq!(old, run.save()?);
    }
    Ok(())
}

#[test]
#[ignore = "independent three-site periodic volume TreePM trajectory"]
fn odd_rollback() -> Result<()> {
    check_rollback(3)
}

fn check_rollback(side: usize) -> Result<()> {
    let mut run = Run::new(side)?;
    let old = run.save()?;
    let e = run.advance(&mesh(), false, true).unwrap_err();
    assert_eq!(e.to_string(), "injected final TreePM failure");
    assert_eq!(old, run.save()?);
    Ok(())
}

#[test]
#[ignore = "independent three-site periodic volume TreePM trajectory"]
fn odd_matched_first_block() -> Result<()> {
    check_matched_first_block(3)
}

fn check_matched_first_block(side: usize) -> Result<()> {
    let pm = mesh();
    let mut mixed = Run::new(side)?;
    let mut fine = Run::open(&mixed.save()?)?;
    let a = mixed.advance(&pm, false, false)?;
    let b = fine.advance(&pm, true, false)?;
    assert_eq!(a.binding[0], b.binding[0]);
    assert_eq!((a.solves, b.solves), (6, 3));
    let gas = max_abs(
        mixed
            .gas
            .synchronized()
            .cells()
            .iter()
            .zip(fine.gas.synchronized().cells())
            .map(|(x, y)| difference(&x.conserved, &y.conserved)),
    );
    let position = max_abs(
        mixed
            .points
            .iter()
            .zip(&fine.points)
            .map(|(x, y)| difference(&x.position(), &y.position())),
    );
    let momentum = max_abs(
        mixed
            .points
            .iter()
            .zip(&fine.points)
            .map(|(x, y)| difference(&x.canonical_momentum(), &y.canonical_momentum())),
    );
    eprintln!("TREEPM_COMPARE {gas:.17e} {position:.17e} {momentum:.17e}");
    Ok(())
}

#[test]
#[ignore = "independent three-site periodic volume TreePM trajectory"]
fn odd_split_restart_merge() -> Result<()> {
    check_split_restart_merge(3)
}

fn check_split_restart_merge(side: usize) -> Result<()> {
    let pm = mesh();
    let mut run = Run::new(side)?;
    let first = run.advance(&pm, false, false)?;
    let count = side.pow(3);
    assert_eq!(first.cells, count);
    let (site, split) = run.edit(&pm, true, first.binding[1])?;
    let saved = run.save()?;
    let mut copy = Run::open(&saved)?;
    let finish = |r: &mut Run| -> Result<_> {
        let second = r.advance(&pm, false, false)?;
        assert_eq!(second.cells, count + 1);
        assert_eq!(second.binding[0], split);
        let (retired, binding) = r.edit(&pm, false, second.binding[1])?;
        assert_eq!(retired.id, site.id);
        assert_eq!(r.gas.synchronized().cells().len(), count);
        assert!(r.gas.is_finished() && r.gas.is_synchronized());
        assert_eq!(r.gas.synchronized().time(), 2. * WIDTH);
        Ok((second, binding, r.save()?))
    };
    let a = finish(&mut run)?;
    let b = finish(&mut copy)?;
    assert_eq!((&a.0, a.1), (&b.0, b.1));
    assert!(a.2 == b.2);
    eprintln!("TREEPM_RESTART {} {}", saved.len(), a.2.len());
    Ok(())
}
