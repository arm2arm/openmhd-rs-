//! Test-only one-interval clock delay, independent of particle IDs.
use super::{
    BinRule, BlockStepReport, BlockStepSample, ComovingParticle, ComovingSystem, Error, ParticleId,
    Vec3,
};
use std::io::{BufWriter, Write};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

#[derive(Clone, Copy, PartialEq, Debug)]
enum Rule {
    Refresh,
    Inward,
    Outward,
}

struct Masks {
    inward: Vec<u8>,
    outward: Vec<u8>,
    pairs: Vec<(usize, usize, f64, f64)>,
}

fn bins(s: &ComovingSystem, end: f64, eta: f64, max: u8) -> Result<Vec<u8>> {
    let eps = s.mesh.comoving_softening().ok_or("missing softening")?;
    let rule = BinRule::new(s.background, s.scale_factor, end, eta, eps, max)?;
    Ok(s.force
        .iter()
        .map(|&g| rule.bin(g))
        .collect::<std::result::Result<_, Error>>()?)
}

fn distance2(a: Vec3, b: Vec3, length: f64) -> f64 {
    a.into_iter()
        .zip(b)
        .map(|(x, y)| {
            let d = x - y;
            let v = d - length * (d / length).round();
            v * v
        })
        .sum()
}

fn masks(
    s: &ComovingSystem,
    initial: &[ComovingParticle],
    old: &[u8],
    proposed: &[u8],
) -> Result<Masks> {
    let n = s.particles.len();
    if old.len() != n
        || proposed.len() != n
        || initial.len() != n
        || !initial
            .iter()
            .zip(&s.particles)
            .all(|(a, b)| a.id() == b.id())
    {
        return Err("unmatched clock input".into());
    }
    let eps = s.mesh.comoving_softening().ok_or("missing softening")?;
    let length = s.mesh.box_length();
    let mut inward = proposed.to_vec();
    let mut outward = proposed.to_vec();
    let mut pairs = Vec::new();
    for (enter, particles) in [(true, s.particles.as_slice()), (false, initial)] {
        let short = s
            .mesh
            .short_range(particles)?
            .ok_or("missing short force")?;
        for i in 0..n {
            if old[i] <= proposed[i] {
                continue;
            }
            // One visit per slowing pair, owned by a previously fastest endpoint.
            short.for_each_within(
                i,
                |j| {
                    (old[i] > old[j] || old[i] == old[j] && i < j)
                        && old[i] > proposed[j]
                        && distance2(particles[i].position(), particles[j].position(), length)
                            < eps * eps
                },
                |j, _, _| {
                    let r0 = distance2(initial[i].position(), initial[j].position(), length);
                    let r1 =
                        distance2(s.particles[i].position(), s.particles[j].position(), length);
                    if (r0 < eps * eps) == (r1 < eps * eps) {
                        return;
                    }
                    let out = if enter { &mut inward } else { &mut outward };
                    out[i] = old[i];
                    if old[i] == old[j] {
                        out[j] = old[j];
                    }
                    pairs.push((i.min(j), i.max(j), r0, r1));
                },
            );
        }
    }
    pairs.sort_unstable_by_key(|row| (row.0, row.1));
    Ok(Masks {
        inward,
        outward,
        pairs,
    })
}

pub struct Experiment {
    rule: Rule,
    first: Vec<u8>,
    original: Vec<ComovingParticle>,
}

impl Experiment {
    pub fn from_env() -> Result<Option<Self>> {
        let Some(mode) = std::env::var_os("C1_MIDPOINT") else {
            return Ok(None);
        };
        let rule = match mode.to_str() {
            Some("refresh" | "finer" | "finest") => Rule::Refresh,
            Some("inward") => Rule::Inward,
            Some("outward") => Rule::Outward,
            _ => return Err("unknown crossing rule".into()),
        };
        Ok(Some(Self {
            rule,
            first: vec![],
            original: vec![],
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
            self.original = system.particles.clone();
            self.first = new;
            return Ok(system.block_step_to_traced(end, eta, max, ids)?);
        }
        let candidates = masks(system, &self.original, &self.first, &new)?;
        let used = match self.rule {
            Rule::Refresh => &new,
            Rule::Inward => &candidates.inward,
            Rule::Outward => &candidates.outward,
        };
        let mut inventory = BufWriter::new(std::fs::File::create_new("bins.bin")?);
        for values in [
            &self.first,
            &new,
            &candidates.inward,
            &candidates.outward,
            used,
        ] {
            inventory.write_all(values)?;
        }
        inventory.flush()?;
        let mut file = BufWriter::new(std::fs::File::create_new("crossings.csv")?);
        writeln!(file, "id1,id2,r0sq,r1sq")?;
        let id = |i: usize| system.particles[i].id().entity().counter();
        for (i, j, a, b) in candidates.pairs {
            writeln!(file, "{},{},{a:.17e},{b:.17e}", id(i), id(j))?;
        }
        file.flush()?;
        Ok(system.step_with_schedule(end, eta, max, ids, used)?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{EntityId, FlatLambdaCdm, ParticleMesh};

    fn states(before: &[f64], after: &[f64]) -> (Vec<ComovingParticle>, ComovingSystem) {
        let bg = FlatLambdaCdm::new(1., 0.3, 1.).unwrap();
        let mesh = ParticleMesh::gaussian_split_tsc(32, 1., 0.01).unwrap();
        let make = |x: &[f64]| {
            x.iter()
                .enumerate()
                .map(|(i, &r)| {
                    ComovingParticle::from_canonical_momentum(
                        ParticleId::new(EntityId::new(1, 100 + 3 * i as u64)),
                        bg.mean_density_today() / x.len() as f64,
                        [r, 0.5, 0.5],
                        [0.; 3],
                    )
                    .unwrap()
                })
                .collect::<Vec<_>>()
        };
        (
            make(before),
            ComovingSystem::new(bg, mesh, 1., make(after)).unwrap(),
        )
    }

    #[test]
    fn opposite_crossings_include_the_periodic_seam() {
        let (p, s) = states(&[0.985, 0.002, 0.5, 0.505], &[0.998, 0.002, 0.5, 0.52]);
        let m = masks(&s, &p, &[0, 2, 2, 0], &[0, 1, 1, 0]).unwrap();
        assert_eq!(m.pairs.len(), 2);
        assert_eq!(m.inward, [0, 2, 1, 0]);
        assert_eq!(m.outward, [0, 1, 2, 0]);
    }

    #[test]
    fn tied_and_shared_fast_members_are_held_once() {
        let (p, s) = states(&[0.45, 0.5, 0.55], &[0.494, 0.5, 0.506]);
        let m = masks(&s, &p, &[3, 3, 1], &[2, 1, 2]).unwrap();
        assert_eq!(m.pairs.len(), 2);
        assert_eq!(m.inward, [3, 3, 2]);
        assert_eq!(m.outward, [2, 1, 2]);
    }

    #[test]
    fn a_crossing_alone_never_blocks_a_faster_proposal() {
        let (p, s) = states(&[0.45, 0.5, 0.501], &[0.494, 0.5, 0.501]);
        let m = masks(&s, &p, &[1, 2, 2], &[3, 1, 0]).unwrap();
        assert!(m.pairs.is_empty());
        assert_eq!(m.inward, [3, 1, 0]);
        assert_eq!(m.outward, m.inward);
        assert!(masks(&s, &p[1..], &[1, 2, 2], &[3, 1, 0]).is_err());
    }

    #[test]
    fn a_held_pair_still_kicks_reciprocally() {
        let (p, mut s) = states(&[0.98, 0.002], &[0.998, 0.002]);
        let m = masks(&s, &p, &[3, 0], &[2, 0]).unwrap();
        let ids = p.iter().map(|p| p.id()).collect::<Vec<_>>();
        let (report, rows) = s
            .step_with_schedule(1.0001, 0.1, 12, &ids, &m.inward)
            .unwrap();
        assert_eq!(report.particles_per_bin, [1, 0, 0, 1]);
        assert_ne!(rows[0].short_impulses[3][0], 0.);
        for axis in 0..3 {
            assert!(
                (rows[0].short_impulses[3][axis] + rows[1].short_impulses[3][axis]).abs() < 1e-14
            );
        }
    }
}
