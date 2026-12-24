//! Nonexpanding box with reciprocal, three-level volume-CIC gravity.
//! The block is the restart and adaptation boundary. Gravity schedules
//! are fixed by entity ID within it. Hydro has separate local clocks.
use super::*;
use crate::fixture;
use cosmology::VolumeKickBins;
use mhd_io::{Decoder, Encoder};

#[derive(Clone, Copy)]
struct Case {
    name: &'static str,
    refinement: usize,
    contact: bool,
    local: bool,
    boost: Vec3,
}

impl Case {
    fn new(name: &str, refinement: usize) -> Result<Self> {
        let name = match name {
            "prefix" => "prefix",
            "prefix-fine" => "prefix-fine",
            "prefix-held" => "prefix-held",
            "contact-held" => "contact-held",
            "adaptive-held" => "adaptive-held",
            "boost-held" => "boost-held",
            "contact" => "contact",
            "contact-fine" => "contact-fine",
            "adaptive" => "adaptive",
            "adaptive-fine" => "adaptive-fine",
            "boost" => "boost",
            "boost-fine" => "boost-fine",
            _ => return Err("unknown gravity clock experiment".into()),
        };
        if !matches!(refinement, 1 | 2 | 4) {
            return Err("expected 1, 2 or 4 gravity blocks per interval".into());
        }
        Ok(Self {
            name,
            refinement,
            contact: name.starts_with("contact"),
            local: !name.ends_with("-fine"),
            boost: if name.starts_with("boost") {
                [0.25, -0.125, 0.0625]
            } else {
                [0.; 3]
            },
        })
    }

    fn prefix(self) -> bool {
        self.name.starts_with("prefix")
    }

    fn width(self) -> f64 {
        // At fixed gas cadence stop the chain before any contact.
        let interval = if self.prefix() {
            H / 8.
        } else if self.contact {
            H
        } else {
            fixture::DT
        };
        interval / self.refinement as f64
    }

    fn count(self) -> usize {
        (if self.contact || self.prefix() { 2 } else { 4 }) * self.refinement
    }

    fn initial(self) -> Result<(AdaptiveSteps3, Vec<Particle>)> {
        let dt = if self.prefix() {
            H / 128.
        } else {
            self.width() / 4.
        };
        let gas = if self.contact || self.prefix() {
            let caps = (0..27)
                .map(|i| if i % 3 == 1 { dt / 2. } else { dt })
                .collect();
            let mut solver =
                trajectory::start("chain", "wave", [0.; 3])?.with_cell_step_caps(caps)?;
            if self.prefix() {
                solver.set_step_cap(dt)?;
            }
            AdaptiveSteps3::new(solver, 8, 17)?
        } else {
            fixture::setup_with_cap(4, "mixed", self.boost, dt)?
        };
        let mut dm = initial()?;
        for p in &mut dm {
            *p = Particle::from_canonical_momentum(p.id(), p.mass(), p.position(), self.boost)?;
        }
        Ok((gas, dm))
    }

    fn save(self, gas: &AdaptiveSteps3, dm: &[Particle], index: usize) -> Result<Vec<u8>> {
        let mut w = Encoder::new();
        w.bytes(b"volume-kicks-v1");
        w.string(self.name);
        w.usize(self.refinement);
        w.bytes(&checkpoint(gas, dm, None, index)?);
        Ok(mhd_io::seal(1, &w.finish()))
    }

    fn restore(self, bytes: &[u8], index: usize) -> Result<(AdaptiveSteps3, Vec<Particle>)> {
        let mut r = Decoder::new(mhd_io::unseal(bytes, 1)?);
        if r.bytes()? != b"volume-kicks-v1"
            || r.string()? != self.name
            || r.usize()? != self.refinement
        {
            return Err("wrong gravity clocks".into());
        }
        let (gas, dm, map) = joint::resume_at(r.bytes()?, index, index as f64 * self.width())?;
        r.finish()?;
        if map.is_some() || self.save(&gas, &dm, index)? != bytes {
            return Err("wrong gravity block restart".into());
        }
        Ok((gas, dm))
    }

    fn level(self, id: u64) -> u8 {
        if self.local { (id % 3) as u8 } else { 2 }
    }
}

fn potential(mesh: &ParticleMesh, s: &PeriodicMhd3, dm: &[Particle]) -> Result<f64> {
    let g = s.geometry();
    let e = mesh
        .volume_cic(g, volume::NODE_LIMIT)?
        .energy(g, &volume::masses(s), dm, 1.)?;
    Ok(e.deposited - e.particle_diagonal)
}

struct Block {
    case: Case,
    index: usize,
    reject_last: bool,
}

impl Block {
    fn run(
        &self,
        gas: &mut AdaptiveSteps3,
        dm: &mut Vec<Particle>,
        mesh: &ParticleMesh,
    ) -> Result<()> {
        let c = self.case;
        let index = self.index;
        let width = c.width();
        let geometry = gas.synchronized().geometry();
        let fluid: Vec<_> = geometry
            .cells()
            .iter()
            .map(|x| c.level(x.generator.id.entity().counter()))
            .collect();
        let dark: Vec<_> = dm
            .iter()
            .map(|p| c.level(p.id().entity().counter()))
            .collect();
        let bins = VolumeKickBins::new(geometry, &fluid, dm, &dark)?;
        if bins.depth() != 2 {
            return Err("gravity comparison needs four substeps".into());
        }
        for (kind, levels) in [("G", &fluid), ("D", &dark)] {
            print!("BINS {index} {kind}");
            for i in 0..=bins.depth() {
                print!(" {}", levels.iter().filter(|&&b| b == i).count());
            }
            println!();
        }
        let dt = width / f64::from(bins.intervals());
        let start = totals(gas.synchronized(), dm);
        let mut trial = dm.clone();
        let mut history = bins.held_kicks();
        let mut dark_work = 0.;
        let mut records = Vec::new();
        let contact = c.contact && index == (0.37548828125 * c.refinement as f64) as usize;
        let histories = RefCell::new(std::array::from_fn::<_, 3, _>(|_| Audit::default()));
        let mut reviews = 0;
        let mut energy = [0.; 2];
        let force = |s: &PeriodicMhd3, tick: u32| -> Result<Vec<Vec3>> {
            if tick as usize != records.len()
                || s.time() != width * index as f64 + f64::from(tick) * dt
            {
                return Err("unexpected gravity boundary".into());
            }
            let g = s.geometry();
            let mass = volume::masses(s);
            let v = mesh.volume_cic(g, volume::NODE_LIMIT)?;
            if tick == 0 || tick == bins.intervals() {
                let e = v.energy(g, &mass, &trial, 1.)?;
                energy[usize::from(tick > 0)] = e.deposited - e.particle_diagonal;
            }
            let k = if c.name.ends_with("-held") {
                history.evaluate(&v, g, &mass, &trial, 1., tick)?
            } else {
                v.block_kick(g, &mass, &trial, 1., &bins, tick)?
            };
            let field = k.weighted;
            let mut defect = [0.; 3];
            for (m, a) in mass
                .iter()
                .copied()
                .chain(trial.iter().map(Particle::mass))
                .zip(field.gas.iter().chain(&field.particles))
            {
                for j in 0..3 {
                    defect[j] += m * a[j];
                }
            }
            if defect.iter().any(|x| !x.is_finite() || x.abs() > 1e-10) {
                return Err("nonreciprocal weighted PM force".into());
            }
            // Before the last kick, the intermediate DM velocities are
            // private. Drift once, after the opening half of each interval.
            for (p, &a) in trial.iter_mut().zip(&field.particles) {
                for drift in [false, true] {
                    if (!drift && tick == 0) || (drift && tick == bins.intervals()) {
                        continue;
                    }
                    let (next, w) = joint::kick(*p, a, drift, dt)?;
                    *p = next;
                    dark_work += w;
                }
            }
            if !dark_work.is_finite() {
                return Err("nonfinite particle work".into());
            }
            if tick == bins.intervals() && self.reject_last {
                return Err("injected final gravity failure".into());
            }
            if contact
                && s.time() <= H * 0.37548828125
                && H * 0.37548828125 < s.time() + dt
                && tick < bins.intervals()
            {
                // Interior boundaries include the previous closing half.
                let prev = kicked(s, &field.gas, if tick == 0 { dt } else { 2. * dt });
                *histories.borrow_mut() = std::array::from_fn(|_| Audit::new(prev.clone()));
            }
            records.push((s.time(), k.solves, defect));
            Ok(field.gas)
        };
        let record = |level: u8, step: &EventStep3, s: &PeriodicMhd3| {
            if !contact {
                return Err("unplanned topology event".into());
            }
            histories.borrow_mut()[usize::from(level - 8)].observe(step, s, false, [0.; 3])
        };
        let review = |report: &EventRefinementReport3, _: &PeriodicMhd3| -> Result<()> {
            if !report.within_candidate_tolerance || reviews != 0 {
                return Err("event refinement failed".into());
            }
            for (a, b) in histories.borrow().iter().zip(&report.branches) {
                if a.intervals != b.intervals
                    || a.births == 0
                    || a.deaths == 0
                    || a.mixed == 0
                    || a.deferred_contacts == 0
                    || a.pending.iter().any(|r| *r != [0.; 5])
                {
                    return Err("incomplete block contact ledger".into());
                }
            }
            reviews += 1;
            Ok(())
        };
        let reports = gas.advance_kdk_block_resolving_events(
            width,
            bins.depth(),
            LIMITS,
            force,
            record,
            review,
        )?;
        *dm = trial;
        let mut work = 0.;
        let mut residual = 0.;
        let mut gcl = 0f64;
        let mut mixed = 0;
        let mut changes = 0;
        let mut hydro_ticks = 0;
        for r in &reports {
            work += r.opening.work + r.closing.work;
            residual += r.opening.work_residual + r.closing.work_residual;
            for step in &r.events {
                match step {
                    MovingAdvance3::Tick(t) => {
                        if c.prefix() {
                            let e = &t.event;
                            hydro_ticks += 1;
                            let step = index * (64 / c.refinement) + hydro_ticks;
                            let stage = (step - 1) % 4;
                            if e.time != step as f64 * (H / 512.)
                                || e.ticks == 0
                                || u64::from(e.tick) * 4 != u64::from(e.ticks) * (stage as u64 + 1)
                                || e.synchronized != (stage == 3)
                                || e.cells_per_bin[..2] != [18, 9]
                                || e.committed_cells != [0, 9, 0, 27][stage]
                                || e.rejected_trials != 0
                            {
                                return Err("changed pre-contact hydro schedule".into());
                            }
                            println!(
                                "HYDRO {index} {step} {:.17e} {} {} {} {} {}",
                                e.time,
                                e.tick,
                                e.ticks,
                                e.committed_cells,
                                e.committed_faces,
                                e.committed_mixed_faces
                            );
                        }
                        mixed += t.event.committed_mixed_faces;
                        gcl = gcl.max(t.max_gcl);
                    }
                    MovingAdvance3::Topology(event) => {
                        changes += 1;
                        for b in &event.branches {
                            gcl = gcl.max(b.max_gcl_residual);
                        }
                    }
                }
            }
        }
        let finish = totals(gas.synchronized(), dm);
        if c.prefix() && hydro_ticks != 64 / c.refinement
            || records.len() != 5
            || reports.len() != 4
            || changes != usize::from(contact)
            || reviews != changes
            || mixed == 0
            || !gas.is_synchronized()
            || gas.synchronized().time() != width * (index + 1) as f64
            || (0..4).any(|k| (finish[k] - start[k]).abs() > 1e-10)
            || (finish[4] - start[4] - work - dark_work).abs() > 1e-10
        {
            return Err("invalid gravity block or mechanical budget".into());
        }
        for (i, (time, solves, d)) in records.into_iter().enumerate() {
            println!(
                "FORCE {index} {i} {time:.17e} {solves} {:.17e} {:.17e} {:.17e}",
                d[0], d[1], d[2]
            );
        }
        if contact {
            for (l, a) in histories.into_inner().iter().enumerate() {
                println!(
                    "CONTACT {index} {} {} {} {} {} {} {:.17e}",
                    l + 8,
                    a.intervals,
                    a.births,
                    a.deaths,
                    a.mixed,
                    a.deferred_contacts,
                    a.max_error
                );
            }
        }
        println!(
            "WORK {index} {mixed} {gcl:.17e} {residual:.17e} {work:.17e} {dark_work:.17e} {:.17e} {:.17e}",
            energy[0], energy[1]
        );
        Ok(())
    }
}

fn report(index: usize, mesh: &ParticleMesh, gas: &AdaptiveSteps3, dm: &[Particle]) -> Result<()> {
    let s = gas.synchronized();
    println!("POTENTIAL {index} {:.17e}", potential(mesh, s, dm)?);
    live::endpoint(gas, dm, index)?;
    for (i, (c, u)) in s.geometry().cells().iter().zip(s.cells()).enumerate() {
        let id = c.generator.id.entity();
        print!("CELL {} {}", id.namespace(), id.counter());
        for v in c
            .generator
            .position
            .into_iter()
            .chain([c.volume])
            .chain(u.conserved)
            .chain(u.potential)
            .chain([u.phi])
            .chain(s.field()[i])
            .chain([s.primitives()[i].pressure])
        {
            print!(" {v:.17e}");
        }
        println!();
    }
    Ok(())
}

pub(crate) fn run_blocks(name: &str, refinement: usize) -> Result<()> {
    let case = Case::new(name, refinement)?;
    let (mut gas, mut dm) = case.initial()?;
    let mesh = ParticleMesh::new(8, 1.)?;
    let half = case.count() / 2;
    println!(
        "BLOCKS {name} {refinement} {} {:.17e}",
        case.count(),
        case.width()
    );
    let advance = |gas: &mut AdaptiveSteps3, dm: &mut Vec<Particle>, index: usize| -> Result<()> {
        if !case.contact && !case.prefix() && index.is_multiple_of(case.refinement) {
            let edits = fixture::edit(gas, index / case.refinement)?;
            if edits.len() != 1 {
                return Err("block comparison requires a single edit".into());
            }
            print!(
                "EDIT {index} {} {:.17e}",
                gas.synchronized().cells().len(),
                potential(&mesh, gas.synchronized(), dm)?
            );
            for v in totals(gas.synchronized(), dm) {
                print!(" {v:.17e}");
            }
            println!();
        }
        Block {
            case,
            index,
            reject_last: false,
        }
        .run(gas, dm, &mesh)?;
        report(index + 1, &mesh, gas, dm)
    };
    report(0, &mesh, &gas, &dm)?;
    for index in 0..half {
        advance(&mut gas, &mut dm, index)?;
    }
    let saved = case.save(&gas, &dm, half)?;
    let (mut restart, mut copy) = case.restore(&saved, half)?;
    for index in half..case.count() {
        advance(&mut gas, &mut dm, index)?;
    }
    println!("RESUME");
    for index in half..case.count() {
        advance(&mut restart, &mut copy, index)?;
    }
    let bytes = case.save(&gas, &dm, case.count())?;
    let complete = |s: &AdaptiveSteps3| {
        s.is_synchronized()
            && s.synchronized().time() == case.count() as f64 * case.width()
            && if case.prefix() {
                !s.is_finished()
            } else {
                s.is_finished()
            }
    };
    if !complete(&gas) || !complete(&restart) || case.save(&restart, &copy, case.count())? != bytes
    {
        return Err("gravity block restart mismatch".into());
    }
    for (label, data) in [("PARENT", saved), ("MATCH", bytes)] {
        println!(
            "{label} {}",
            mhd_io::digest(&[&data])
                .map(|b| format!("{b:02x}"))
                .join("")
        );
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn block_restart_binds_clock_and_keeps_both_species_on_rejection() -> Result<()> {
        check_rejection(Case::new("adaptive", 1)?)
    }

    #[test]
    fn held_block_discards_history_and_both_species_on_final_rejection() -> Result<()> {
        check_rejection(Case::new("prefix-held", 4)?)
    }

    fn check_rejection(case: Case) -> Result<()> {
        let (mut gas, mut dm) = case.initial()?;
        let mesh = ParticleMesh::new(8, 1.)?;
        let parent = case.save(&gas, &dm, 0)?;
        for other in [
            Case::new("prefix", 4)?,
            Case::new("prefix-fine", 4)?,
            Case::new("adaptive-fine", 1)?,
            Case::new("adaptive", 2)?,
            Case::new("contact", 1)?,
        ] {
            assert!(other.restore(&parent, 0).is_err());
        }
        let err = Block {
            case,
            index: 0,
            reject_last: true,
        }
        .run(&mut gas, &mut dm, &mesh)
        .unwrap_err();
        assert_eq!(err.to_string(), "injected final gravity failure");
        assert_eq!(case.save(&gas, &dm, 0)?, parent);
        Ok(())
    }
}
