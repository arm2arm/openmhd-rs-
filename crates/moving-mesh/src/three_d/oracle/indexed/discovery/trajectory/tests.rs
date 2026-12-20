use super::super::tests::fixture;
use super::*;
use mhd_parallel::layout::LocalLayout;
use std::sync::{Barrier, Mutex};

// Lockstep collectives with a real idle participant. Make the inputs
// rank-local, and never reconstruct a missing message from the fixture.
struct Bus {
    fence: Barrier,
    slots: Mutex<Vec<Vec<Vec<u8>>>>,
}
struct Rank<'a> {
    id: usize,
    bus: &'a Bus,
    damage: bool,
}
impl Rank<'_> {
    fn trade(&self, out: Vec<Vec<u8>>) -> Vec<Vec<u8>> {
        self.bus.slots.lock().unwrap()[self.id] = out;
        self.bus.fence.wait();
        let data = self
            .bus
            .slots
            .lock()
            .unwrap()
            .iter()
            .map(|row| row[self.id].clone())
            .collect();
        self.bus.fence.wait();
        data
    }
}
impl Layout for Rank<'_> {
    fn rank(&self) -> usize {
        self.id
    }
    fn ranks(&self) -> NonZeroUsize {
        NonZeroUsize::new(3).unwrap()
    }
    fn agree(&self, data: &[u8]) -> Wire<()> {
        if self
            .trade(vec![data.to_vec(); 3])
            .iter()
            .any(|other| other != data)
        {
            return Err("inconsistent rank input".into());
        }
        Ok(())
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> Wire<Vec<Vec<u8>>>
    where
        F: Fn(usize) -> Wire<Vec<u8>> + Send + Sync,
    {
        assert_eq!(owners, [0, 1, 2]);
        Ok(self.trade(vec![compute(self.id)?; 3]))
    }
    fn peer_messages(&self, out: &[Vec<u8>]) -> Wire<Vec<Vec<u8>>> {
        let mut incoming = self.trade(out.to_vec());
        if self.id == 0 && self.damage {
            let last = incoming[1].last_mut().unwrap();
            *last ^= 1;
        }
        Ok(incoming)
    }
}

#[test]
fn patch_matches_complete_proofs_after_a_new_cut_and_rejects_bad_traffic() -> Wire<()> {
    let (domain, sites) = fixture(8);
    let frame = [8., -3., 0.];
    let mut v = vec![frame; sites.len()];
    v[4 + 8 * 4 + 64 * 4][0] += 0.125;
    v[7][1] += 0.0625;
    let speeds = sites.iter().zip(&v).map(|(s, &v)| (s.id, v)).collect();
    let dt = 1. / 128.;
    let reference = mesh(KineticPeriodicIndex3::new(domain, &sites, &speeds, dt))?;
    let bus = Bus {
        fence: Barrier::new(3),
        slots: Mutex::new(vec![Vec::new(); 3]),
    };
    for (single, damage) in [(0, false), (0, true), (511, false)] {
        let dir: Vec<_> = sites
            .iter()
            .enumerate()
            .map(|(i, g)| (g.id, usize::from(i != single)))
            .collect();
        let run = |id| {
            let rank = Rank {
                id,
                bus: &bus,
                damage,
            };
            let local: Vec<_> = sites
                .iter()
                .copied()
                .zip(v.iter().copied())
                .zip(&dir)
                .filter_map(|(row, owner)| (owner.1 == id).then_some(row))
                .collect();
            OwnedKineticIndex3::discover(domain, [11; 32], &dir, &local, frame, dt, &rank)
        };
        let mut indexes = std::thread::scope(|s| {
            let jobs: Vec<_> = (0..3).map(|r| s.spawn(move || run(r))).collect();
            jobs.into_iter()
                .map(|j| j.join().unwrap())
                .collect::<Vec<_>>()
        });
        if damage {
            assert!(indexes.iter().all(|i| i.is_err()));
            continue;
        }
        let idle = indexes.pop().unwrap()?;
        let other = indexes.pop().unwrap()?;
        let patch = indexes.pop().unwrap()?;
        assert_eq!(idle.retained(), 0);
        assert!(patch.retained() > 1 && patch.retained() < sites.len());
        let id = sites[single].id;
        assert!(other.certify_tight_path(id, 24000).is_err());
        assert!(idle.certify_tight_path(id, 24000).is_err());
        assert_eq!(
            mesh(patch.certify_tight_path(id, 24000))?,
            mesh(reference.certify_tight_path(id, 24000))?
        );
        assert!(patch.certify_tight_path(id, 0).is_err());
    }
    Ok(())
}

#[test]
fn nonfinite_velocity_wrong_frame_and_invalid_duration_fail_before_proofs() {
    let (domain, sites) = fixture(2);
    let dir: Vec<_> = sites.iter().map(|g| (g.id, 0)).collect();
    let layout = LocalLayout(NonZeroUsize::MIN);
    let mut local: Vec<_> = sites.iter().map(|&g| (g, [0.; 3])).collect();
    let build = |rows: &[(Generator3, Vec3)], frame, dt| {
        OwnedKineticIndex3::discover(domain, [19; 32], &dir, rows, frame, dt, &layout)
    };
    assert!(build(&local, [0.; 3], 0.).is_err());
    assert!(build(&local, [1.; 3], 0.01).is_err());
    local[1].1[1] = f64::NAN;
    assert!(build(&local, [0.; 3], 0.01).is_err());
}

#[test]
fn borrowed_directories_match_explicit_moving_proofs() -> Wire<()> {
    let (domain, sites) = fixture(2);
    let g = mesh(HalfSpaceOracle3::build(domain, &sites))?;
    let layout = LocalLayout(NonZeroUsize::MIN);
    let pairs: Vec<_> = sites.iter().map(|s| (s.id, 0)).collect();
    let mut local: Vec<_> = sites.iter().map(|&s| (s, [0.; 3])).collect();
    local[3].1[1] = -0.125;
    let frame = local[0].1;
    let dt = 1. / 128.;
    let key = [12; 32];
    let dense = OwnedKineticIndex3::discover(domain, key, &pairs, &local, frame, dt, &layout)?;
    let sparse =
        OwnedKineticIndex3::discover_on_mesh(&g, key, &[0; 8], &local, frame, dt, &layout)?;
    assert_eq!(sparse.retained(), dense.retained());
    for site in &sites {
        assert_eq!(
            mesh(sparse.certify_tight_path(site.id, 24000))?,
            mesh(dense.certify_tight_path(site.id, 24000))?
        );
    }
    assert!(
        OwnedKineticIndex3::discover_on_mesh(&g, key, &[0; 7], &local, frame, dt, &layout).is_err()
    );
    Ok(())
}
