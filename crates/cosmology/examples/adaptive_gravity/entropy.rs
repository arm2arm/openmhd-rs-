//! Passive entropy transport on the unedited, equal-clock volume-CIC fixture.
//! See benchmarks/m4/adaptation/volume/work/entropy/PROTOCOL.md.
use super::{Particle, ParticleMesh, PeriodicMhd3, Result, fixture, joint, volume};
use cosmology::{EntityId, Vec3};
use fixture::DT;
use mhd_vector_pot::moving3::{
    MeshMotion3, ledger::FaceEntropyLedger3, local_steps::MovingTransfers3,
};
use moving_mesh::three_d::{FaceKey3, LloydConfig3, operator_mesh::CellId};
use std::collections::{BTreeMap, BTreeSet};
use std::io::{BufWriter, Write};

const N: usize = 64;
const STEPS: usize = 4;
const MOTION: MeshMotion3 = MeshMotion3::Fluid(LloydConfig3 {
    iterations: 1,
    sound_speed_fraction: Some(0.1),
});

fn registered(case: &str) -> Result<Option<ParticleMesh>> {
    match case {
        "off" => Ok(None),
        "4" | "8" => Ok(Some(ParticleMesh::new(case.parse()?, 1.)?)),
        _ => Err("expected entropy off|4|8 threads".into()),
    }
}

fn field(mesh: Option<&ParticleMesh>, gas: &PeriodicMhd3, all: &[Particle]) -> Result<Vec<Vec3>> {
    if gas.cells().len() != N || all.len() != 2 * N {
        return Err("entropy fixture changed inventory".into());
    }
    match mesh {
        Some(mesh) => volume::accelerations(mesh, gas, all),
        None => Ok(vec![[0.; 3]; all.len()]),
    }
}

// Recompute each field on this trajectory, including the drifted particles
// and accepted gas volumes at the closing kick. Never reuse reference forces.
fn kick(
    mesh: Option<&ParticleMesh>,
    gas: &mut PeriodicMhd3,
    dm: &mut [Particle],
    opening: bool,
) -> Result<()> {
    let all = joint::catalog(gas, dm, None)?;
    let forces = field(mesh, gas, &all)?;
    if forces.len() != all.len() {
        return Err("incomplete entropy force".into());
    }
    let (a, b) = forces.split_at(N);
    for (p, &g) in dm.iter_mut().zip(b) {
        *p = joint::kick(*p, g, opening, DT)?.0;
    }
    gas.kick_synchronized_mhd(a, 0.5 * DT)
}

fn particle_witness(dm: &[Particle]) -> Result<Vec<u8>> {
    if dm.len() != N {
        return Err("incomplete live particle inventory".into());
    }
    let mut w = mhd_io::Encoder::new();
    w.usize(N);
    for (i, p) in dm.iter().enumerate() {
        let id = p.id().entity();
        if id != EntityId::new(98, i as u64) {
            return Err("changed particle owner order".into());
        }
        w.u64(id.namespace());
        w.u64(id.counter());
        w.float(p.mass());
        w.floats(&p.position());
        w.floats(&p.canonical_momentum());
    }
    Ok(w.finish())
}

fn digest(image: &[u8]) -> String {
    use std::fmt::Write;
    let mut text = String::with_capacity(64);
    for byte in mhd_io::digest(&[image]) {
        write!(text, "{byte:02x}").unwrap();
    }
    text
}

fn check_posts(book: &MovingTransfers3, exchanges: &BTreeMap<FaceKey3, [f64; 8]>) -> Result<()> {
    if book.is_empty() || !book.keys().eq(exchanges.keys()) {
        return Err("inconsistent entropy face inventory".into());
    }
    for (key, post) in book {
        if post.posts != 1 || post.conserved != exchanges[key][..5] {
            return Err(format!("different or repeated Heun transfer on {key:?}").into());
        }
    }
    Ok(())
}

struct Endpoint {
    time: f64,
    // Gas mass, volume and log K, outside both source impulses.
    cells: BTreeMap<CellId, [f64; 3]>,
    faces: BTreeSet<FaceKey3>,
}

impl Endpoint {
    fn new(gas: &PeriodicMhd3) -> Result<Self> {
        let geometry = gas.geometry();
        if gas.cells().len() != N || geometry.cells().len() != N || gas.primitives().len() != N {
            return Err("wrong number of gas owners".into());
        }
        let mut cells = BTreeMap::new();
        for (i, c) in geometry.cells().iter().enumerate() {
            let id = c.generator.id;
            let q = gas.primitives()[i];
            let specific = q.pressure.ln() - (5. / 3.) * q.density.ln();
            let mass = gas.cells()[i].conserved[0];
            if id.entity() != EntityId::new(40, i as u64)
                || ![mass, c.volume]
                    .into_iter()
                    .all(|v| v.is_finite() && v > 0.)
                || !specific.is_finite()
            {
                return Err("invalid entropy endpoint".into());
            }
            cells.insert(id, [mass, c.volume, specific]);
        }
        Ok(Self {
            time: gas.time(),
            cells,
            faces: geometry.faces().iter().map(|f| f.key).collect(),
        })
    }

    fn emit(
        &self,
        end: &Self,
        ledger: &FaceEntropyLedger3,
        exchanges: &BTreeMap<FaceKey3, [f64; 8]>,
        out: &mut impl Write,
    ) -> Result<()> {
        if !self.cells.keys().eq(ledger.cells.keys())
            || !end.cells.keys().eq(ledger.cells.keys())
            || self.faces != end.faces
            || !self.faces.iter().eq(ledger.faces.keys())
            || !self.faces.iter().eq(exchanges.keys())
        {
            return Err("changed support in equal-clock entropy step".into());
        }
        for (id, cell) in &ledger.cells {
            let i = id.entity().counter();
            let [m0, v0, before] = self.cells[id];
            let [m1, v1, after] = end.cells[id];
            let [s0, sp, s1] = cell.specific;
            let [up, mean] = cell.transported;
            let rhop = cell.predictor_density;
            if ![s0, sp, s1, up, mean, rhop].into_iter().all(f64::is_finite) || rhop <= 0. {
                return Err("invalid entropy cell".into());
            }
            writeln!(
                out,
                "CELL {i} {m0} {m1} {v0} {v1} {before} {s0} {sp} {s1} {after} {up} {mean} {rhop}"
            )?;
        }
        for (key, face) in &ledger.faces {
            let FaceKey3::Interior { lo, hi, hi_image } = key else {
                return Err("unexpected wall in entropy fixture".into());
            };
            if !self.cells.contains_key(lo) || !self.cells.contains_key(hi) || lo == hi {
                return Err("unexpected entropy face owners".into());
            }
            let (i, j) = (lo.entity().counter(), hi.entity().counter());
            let [x, y, z] = hi_image.0;
            let post = exchanges[key][0];
            let [old, predicted] = face.mass_rates;
            let dv = face.volume_correction;
            let ds = face.entropy_correction;
            let [up, mean] = face.transported;
            if ![post, old, predicted, dv, ds, up, mean]
                .into_iter()
                .all(f64::is_finite)
            {
                return Err("invalid entropy face".into());
            }
            writeln!(
                out,
                "FACE {i} {j} {x} {y} {z} {post} {old} {predicted} {dv} {ds} {up} {mean}"
            )?;
        }
        Ok(())
    }
}

pub(super) fn run(case: &str) -> Result<()> {
    let mesh = registered(case)?;
    let mut reference = fixture::setup(4, "equal", [0.; 3])?;
    let mut dm = joint::initial()?;
    // Prescribed forks the initial state without changing the existing rates.
    // Keep both trajectories live from here through the fourth closing kick.
    let mut replay = reference
        .synchronized()
        .motion_trial(MeshMotion3::Prescribed, DT)?;
    let mut live = dm.clone();
    let mut out = BufWriter::new(std::io::stdout().lock());
    writeln!(out, "FACE_ENTROPY_V1 {case} {DT} {STEPS} {N} {N}")?;
    for k in 1..=STEPS {
        let start = Endpoint::new(&replay)?;
        let mut book = MovingTransfers3::new();
        let (report, _) = joint::advance_using(
            &mut reference,
            &mut dm,
            &mut None,
            None,
            Some(&mut book),
            |gas, all| field(mesh.as_ref(), gas, all),
        )?;
        let [tick] = report.events.as_slice() else {
            return Err("expected one equal-clock Heun step".into());
        };
        let event = &tick.event;
        if !event.synchronized
            || !reference.is_synchronized()
            || event.time != k as f64 * DT
            || event.committed_cells != N
            || event.rejected_trials != 0
            || event.committed_mixed_faces != 0
            || event.committed_faces != book.len()
        {
            return Err("gravity window left the registered common clock".into());
        }

        kick(mesh.as_ref(), &mut replay, &mut live, true)?;
        let (step, ledger) = replay.step_with_face_entropy(MOTION, DT, 100_000)?;
        kick(mesh.as_ref(), &mut replay, &mut live, false)?;
        let end = Endpoint::new(&replay)?;
        let expected = reference
            .synchronized()
            .checkpoint_bytes(&particle_witness(&dm)?)?;
        let actual = replay.checkpoint_bytes(&particle_witness(&live)?)?;
        let (a, b) = (digest(&expected), digest(&actual));
        if expected != actual || end.time != event.time || start.time + DT != end.time {
            return Err(format!("entropy trajectory differs at step {k}: {a} versus {b}").into());
        }
        let exchanges = &step.corrector.exchanges;
        check_posts(&book, exchanges)?;
        writeln!(
            out,
            "STEP {k} {} {} {N} {} {a} {b}",
            start.time,
            end.time,
            book.len()
        )?;
        start.emit(&end, &ledger, exchanges, &mut out)?;
    }
    if !reference.is_finished() {
        return Err("incomplete entropy trajectory".into());
    }
    writeln!(out, "END {STEPS}")?;
    out.flush()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_vector_pot::moving3::local_steps::MovingTransfer3;
    use moving_mesh::three_d::Image3;

    #[test]
    fn registered_cases_only() -> Result<()> {
        assert!(registered("off")?.is_none());
        for side in [4, 8] {
            assert_eq!(
                registered(&side.to_string())?.unwrap().cells_per_axis(),
                side
            );
        }
        for case in ["", "0", "04", "16", "equal", "mixed"] {
            assert!(registered(case).is_err());
        }
        Ok(())
    }

    #[test]
    fn particle_witness_is_bit_sensitive() -> Result<()> {
        let mut dm = joint::initial()?;
        let original = particle_witness(&dm)?;
        let p = dm[0];
        let mut x = p.position();
        x[0] = x[0].next_up();
        dm[0] = Particle::from_canonical_momentum(p.id(), p.mass(), x, p.canonical_momentum())?;
        assert_ne!(particle_witness(&dm)?, original);
        dm[0] = Particle::from_canonical_momentum(p.id(), p.mass(), p.position(), [0., -0., 0.])?;
        assert_ne!(particle_witness(&dm)?, original);
        dm.swap(0, 1);
        assert!(particle_witness(&dm).is_err());
        assert!(particle_witness(&dm[1..]).is_err());
        Ok(())
    }

    #[test]
    fn only_single_matching_posts_are_accepted() -> Result<()> {
        let key = FaceKey3::Interior {
            lo: CellId::new(EntityId::new(40, 0)),
            hi: CellId::new(EntityId::new(40, 1)),
            hi_image: Image3([0, -1, 0]),
        };
        let post = MovingTransfer3 {
            posts: 1,
            conserved: [1.; 5],
            swept_volume: 0.,
        };
        let mut book = MovingTransfers3::from([(key, post)]);
        let mut rows = BTreeMap::from([(key, [1.; 8])]);
        check_posts(&book, &rows)?;
        book.get_mut(&key).unwrap().posts += 1;
        assert!(check_posts(&book, &rows).is_err());
        book.insert(key, post);
        rows.get_mut(&key).unwrap()[0] = 1_f64.next_up();
        assert!(check_posts(&book, &rows).is_err());
        rows.clear();
        assert!(check_posts(&book, &rows).is_err());
        Ok(())
    }
}
