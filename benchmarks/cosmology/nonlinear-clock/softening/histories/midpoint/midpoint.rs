//! Test overlay for a single C1 midpoint. No change to production binaries.
use super::{BinRule, BlockStepReport, BlockStepSample, ComovingSystem, Error, ParticleId, Vec3};
use std::io::{BufWriter, Write};

const TARGET: u64 = 246757;
type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

#[derive(Clone, Copy, PartialEq, Debug)]
enum Mode {
    Refresh,
    Hold,
    Only,
    Except,
}

fn schedule(mode: Mode, old: &[u8], new: &[u8], focus: Option<usize>) -> Result<Vec<u8>> {
    if old.len() != new.len() || focus.is_some_and(|i| i >= old.len()) {
        return Err("invalid clock inventory".into());
    }
    if matches!(mode, Mode::Only | Mode::Except) && !focus.is_some_and(|i| old[i] != new[i]) {
        return Err("missing changed clock".into());
    }
    Ok((0..old.len())
        .map(|i| {
            let update = match mode {
                Mode::Refresh => true,
                Mode::Hold => false,
                Mode::Only => Some(i) == focus,
                Mode::Except => Some(i) != focus,
            };
            if update { new[i] } else { old[i] }
        })
        .collect())
}

fn bins(s: &ComovingSystem, end: f64, eta: f64, max: u8) -> Result<Vec<u8>> {
    let eps = s.mesh.comoving_softening().ok_or("missing softening")?;
    let rule = BinRule::new(s.background, s.scale_factor, end, eta, eps, max)?;
    Ok(s.force
        .iter()
        .map(|&g| rule.bin(g))
        .collect::<std::result::Result<_, Error>>()?)
}

struct Candidate {
    index: usize,
    id: u64,
    separation: Vec3,
    force: Vec3,
}

fn norm([x, y, z]: Vec3) -> f64 {
    x.hypot(y).hypot(z)
}

fn candidates(s: &ComovingSystem, target: usize, old: &[u8], new: &[u8]) -> Result<Vec<Candidate>> {
    let short = s
        .mesh
        .short_range(&s.particles)?
        .ok_or("missing short force")?;
    let mut list = Vec::new();
    let gravity = s.background.gravitational_constant();
    short.for_each_within(
        target,
        |i| old[target].max(old[i]) != new[target].max(new[i]),
        |i, displacement, radial| {
            let particle = s.particles[i];
            let factor = gravity * particle.mass() * radial;
            list.push(Candidate {
                index: i,
                id: particle.id().entity().counter(),
                separation: displacement,
                force: displacement.map(|x| x * factor),
            });
        },
    );
    list.sort_by(|x, y| {
        norm(y.force)
            .total_cmp(&norm(x.force))
            .then(x.id.cmp(&y.id))
    });
    Ok(list)
}

pub struct Experiment {
    mode: Mode,
    first: Vec<u8>,
}

impl Experiment {
    pub fn from_env() -> Result<Option<Self>> {
        let Some(mode) = std::env::var_os("C1_MIDPOINT") else {
            return Ok(None);
        };
        let mode = match mode.to_str() {
            Some("refresh" | "joint" | "finer" | "finest") => Mode::Refresh,
            Some("hold") => Mode::Hold,
            Some("only") => Mode::Only,
            Some("except") => Mode::Except,
            _ => return Err("unknown midpoint case".into()),
        };
        Ok(Some(Self {
            mode,
            first: vec![],
        }))
    }

    pub fn step(
        &mut self,
        system: &mut ComovingSystem,
        end: f64,
        eta: f64,
        max: u8,
        ids: &[ParticleId],
    ) -> Result<(BlockStepReport, Vec<BlockStepSample>)> {
        let new = bins(system, end, eta, max)?;
        if self.first.is_empty() {
            self.first = new;
            return Ok(system.block_step_to_traced(end, eta, max, ids)?);
        }
        let target = system
            .particles
            .iter()
            .position(|p| p.id().entity().counter() == TARGET)
            .ok_or("target missing")?;
        if eta == 0.00125 && (self.first[target] != 2 || new[target] != 2) {
            return Err("unexpected target clock".into());
        }
        let neighbours = candidates(system, target, &self.first, &new)?;
        let focus = neighbours.first().map(|p| p.index);
        let used = schedule(self.mode, &self.first, &new, focus)?;
        let mut inventory = BufWriter::new(std::fs::File::create_new("bins.bin")?);
        inventory.write_all(&self.first)?;
        inventory.write_all(&new)?;
        inventory.write_all(&used)?;
        inventory.flush()?;
        let mut table = BufWriter::new(std::fs::File::create_new("neighbours.csv")?);
        writeln!(table, "id,dx,dy,dz,gx,gy,gz,old,new,used")?;
        for p in neighbours {
            write!(table, "{}", p.id)?;
            for v in p.separation.into_iter().chain(p.force) {
                write!(table, ",{v:.17e}")?;
            }
            writeln!(
                table,
                ",{},{},{}",
                self.first[p.index], new[p.index], used[p.index]
            )?;
        }
        table.flush()?;
        Ok(system.step_with_schedule(end, eta, max, ids, &used)?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{ComovingParticle, EntityId, FlatLambdaCdm, ParticleMesh};

    fn system() -> ComovingSystem {
        let bg = FlatLambdaCdm::new(1., 0.3, 1.).unwrap();
        let mesh = ParticleMesh::gaussian_split_tsc(32, 1., 0.01).unwrap();
        let particles =
            [(99, 0.5), (7, 0.125), (8, 0.875), (11, 0.0625), (25, 0.)].map(|(i, x)| {
                ComovingParticle::from_canonical_momentum(
                    ParticleId::new(EntityId::new(1, i)),
                    bg.mean_density_today() / 5.,
                    [x, 0.5, 0.5],
                    [0.; 3],
                )
                .unwrap()
            });
        ComovingSystem::new(bg, mesh, 1., particles.to_vec()).unwrap()
    }

    #[test]
    fn ranking_uses_pair_clock_periodicity_and_id() {
        let s = system();
        // Internal order is 7, 8, 11, 25, 99. The nearer 11 switches bins,
        // but remains slower than 25. Particle 99 is outside the cutoff.
        let old = [3, 3, 1, 2, 4];
        let mut new = [2, 2, 0, 2, 3];
        let rows = candidates(&s, 3, &old, &new).unwrap();
        assert_eq!(rows.iter().map(|v| v.id).collect::<Vec<_>>(), [7, 8]);
        assert_eq!(rows[0].force[0], -rows[1].force[0]);
        assert!(rows[0].force[0] > 0.);
        new[2] = 3;
        let closer = candidates(&s, 3, &old, &new).unwrap();
        assert_eq!(closer[0].id, 11);
        assert!(norm(closer[0].force) > norm(closer[1].force));
    }

    #[test]
    fn only_and_except_are_complementary() {
        let a = [0, 1, 3, 3];
        let b = [1, 1, 2, 0];
        let pick = |mode| schedule(mode, &a, &b, Some(2)).unwrap();
        assert_eq!(pick(Mode::Refresh), b);
        assert_eq!(pick(Mode::Hold), a);
        assert_eq!(pick(Mode::Only), [0, 1, 2, 3]);
        assert_eq!(pick(Mode::Except), [1, 1, 3, 0]);
        for invalid in [None, Some(1), Some(4)] {
            assert!(schedule(Mode::Only, &a, &b, invalid).is_err());
        }
    }

    #[test]
    fn replay_keeps_unmodified_states_and_steps() {
        let (mut original, mut replay) = (system(), system());
        let ids = [original.particles[0].id(), original.particles[3].id()];
        for a in [1.001, 1.002] {
            let proposal = bins(&replay, a, 0.0001, 12).unwrap();
            let first = original.block_step_to_traced(a, 0.0001, 12, &ids).unwrap();
            let second = replay
                .step_with_schedule(a, 0.0001, 12, &ids, &proposal)
                .unwrap();
            assert_eq!(first, second);
            assert_eq!(original.particles, replay.particles);
            assert_eq!(original.force, replay.force);
        }
        let previous = replay.particles.clone();
        assert!(
            replay
                .step_with_schedule(1.003, 0.0001, 12, &ids, &[0; 2])
                .is_err()
        );
        assert!(
            replay
                .step_with_schedule(1.003, 0.0001, 12, &ids, &[13; 5])
                .is_err()
        );
        assert_eq!(previous, replay.particles);
    }

    #[test]
    fn a_single_faster_clock_keeps_reciprocal_kicks() {
        let mut s = system();
        let ids = s.particles.iter().map(|p| p.id()).collect::<Vec<_>>();
        let bins = schedule(Mode::Only, &[0; 5], &[3, 2, 1, 0, 1], Some(0)).unwrap();
        let (report, rows) = s.step_with_schedule(1.001, 0.01, 12, &ids, &bins).unwrap();
        assert_eq!(report.particles_per_bin, [4, 0, 0, 1]);
        assert!(norm(rows[3].short_impulses[3]) > 0.);
        for b in 0..4 {
            for axis in 0..3 {
                let residual = rows
                    .iter()
                    .map(|r| r.start.mass() * r.short_impulses[b][axis])
                    .sum::<f64>();
                assert!(residual.abs() < 1e-16);
            }
        }
    }
}
