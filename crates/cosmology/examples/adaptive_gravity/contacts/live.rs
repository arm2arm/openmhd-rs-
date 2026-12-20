//! Compare particle pairs on a changing contact, or compare reciprocal
//! gas–particle forces on a separate smooth wave with both self forces fixed.
use super::*;
use cosmology::Multipole;
use mhd_io::{Decoder, Encoder};
#[path = "../point.rs"]
mod point;

pub(super) struct Gravity {
    method: String,
    refinement: usize,
    tree: Option<ParticleMesh>,
    pub(super) flows: bool,
    pub(super) smooth: Option<smooth::Smooth>,
}

impl Gravity {
    fn new(method: &str, refinement: usize) -> Result<Self> {
        if !matches!(refinement, 1 | 2 | 4) {
            return Err("expected refinement 1, 2 or 4".into());
        }
        let tree = match method {
            "cic" | "direct" => None,
            "tsc32" | "tsc64" => {
                let n = if method == "tsc32" { 32 } else { 64 };
                Some(
                    ParticleMesh::gaussian_split_tsc(n, 1., point::EPS)?
                        .with_octree(0., Multipole::Quadrupole)?,
                )
            }
            _ => return Err("expected cic, direct, tsc32 or tsc64".into()),
        };
        Ok(Self {
            method: method.into(),
            refinement,
            tree,
            flows: false,
            smooth: None,
        })
    }

    pub(super) fn dt(&self) -> f64 {
        H / self.refinement as f64
    }

    pub(super) fn contact_index(&self) -> Option<usize> {
        // Selected generator crosses the chain fixture's plane at this phase of H.
        self.smooth
            .is_none()
            .then(|| ((0.375 + 1. / 2048.) * self.refinement as f64).floor() as usize)
    }

    fn pack(&self, bytes: &[u8]) -> Vec<u8> {
        let mut w = Encoder::new();
        w.bytes(b"volume8-live-dm-v1");
        w.string(&self.method);
        w.usize(self.refinement);
        w.bytes(bytes);
        mhd_io::seal(1, &w.finish())
    }

    fn unpack<'a>(&self, saved: &'a [u8]) -> Result<&'a [u8]> {
        let mut r = Decoder::new(mhd_io::unseal(saved, 1)?);
        if r.bytes()? != b"volume8-live-dm-v1"
            || r.string()? != self.method
            || r.usize()? != self.refinement
        {
            return Err("wrong live gravity method or timestep".into());
        }
        let state = r.bytes()?;
        r.finish()?;
        Ok(state)
    }

    fn tree_pairs(mesh: &ParticleMesh, dm: &[Particle]) -> Result<(f64, Vec<Vec3>)> {
        let short = mesh.tree_short(dm, 1.)?;
        if short.accepted_groups != 0 {
            return Err("unexpected tree approximation in point comparison".into());
        }
        Ok((
            mesh.mesh_energy(dm, 1.)?.pairs() + short.energy,
            mesh.forces(dm, 1.)?,
        ))
    }

    pub(super) fn evaluate(
        &self,
        mesh: &ParticleMesh,
        s: &PeriodicMhd3,
        dm: &[Particle],
        index: usize,
        call: usize,
    ) -> Result<Vec<Vec3>> {
        let g = s.geometry();
        let assignment = mesh.volume_cic(g, volume::NODE_LIMIT)?;
        let mass = volume::masses(s);
        let mut f = if let Some(rule) = self.smooth.and_then(|case| case.rule) {
            let mut field = assignment.face_cross_forces(g, &mass, dm, 1., rule)?;
            let gas_self = assignment.forces(g, &mass, &[], 1.)?;
            for (a, own) in field.gas.iter_mut().zip(gas_self.gas) {
                for k in 0..3 {
                    a[k] += own[k];
                }
            }
            field
        } else {
            assignment.forces(g, &mass, dm, 1.)?
        };
        let e = assignment.energy(g, &mass, dm, 1.)?;
        let mut total_u = e.deposited - e.particle_diagonal;
        let old_u = mesh.mesh_energy(dm, 1.)?.pairs();
        let old = mesh.forces(dm, 1.)?;
        if old.len() != dm.len() || f.particles.len() != dm.len() || f.gas.len() != mass.len() {
            return Err("incomplete joint force".into());
        }
        if self.smooth.is_some_and(|case| case.rule.is_some()) {
            for (a, own) in f.particles.iter_mut().zip(&old) {
                for k in 0..3 {
                    a[k] += own[k];
                }
            }
        }
        let (u, pair) = if self.method == "cic" || self.smooth.is_some() {
            // Do not perturb the original acceleration by a subtract/add round trip.
            (old_u, old)
        } else {
            let (new_u, new) = match &self.tree {
                Some(tree) => Self::tree_pairs(tree, dm)?,
                None => point::reference(dm)?,
            };
            if new.len() != dm.len() {
                return Err("incomplete pair force".into());
            }
            for (i, a) in f.particles.iter_mut().enumerate() {
                for (k, component) in a.iter_mut().enumerate() {
                    *component += new[i][k] - old[i][k];
                }
            }
            total_u += new_u - old_u;
            (new_u, new)
        };
        if !total_u.is_finite() || !u.is_finite() || pair.iter().flatten().any(|a| !a.is_finite()) {
            return Err("invalid live force or potential".into());
        }
        for k in 0..3 {
            let force: f64 = dm.iter().zip(&pair).map(|(p, a)| p.mass() * a[k]).sum();
            if !force.is_finite() || force.abs() > 1e-10 {
                return Err("nonreciprocal particle force".into());
            }
        }
        println!(
            "SAMPLE {index} {call} {:.17e} {u:.17e} {total_u:.17e}",
            s.time()
        );
        for (i, p) in dm.iter().enumerate() {
            print!("PART {i} {:.17e}", p.mass());
            for v in p
                .position()
                .into_iter()
                .chain(p.canonical_momentum())
                .chain(f.particles[i])
                .chain(pair[i])
            {
                print!(" {v:.17e}");
            }
            println!();
        }
        for (i, c) in s.cells().iter().enumerate() {
            print!("GAS {i}");
            for v in c
                .conserved
                .into_iter()
                .chain(f.gas[i])
                .chain([g.cells()[i].volume, s.primitives()[i].pressure])
            {
                print!(" {v:.17e}");
            }
            println!();
        }
        if self.smooth.is_some_and(smooth::Smooth::planes) {
            // With two affine windows the last velocity and endpoint also
            // identify the intermediate generator positions exactly in R.
            for (i, c) in g.cells().iter().enumerate() {
                let site = &c.generator;
                if site.winding != moving_mesh::three_d::Image3::ZERO {
                    return Err("unplanned wrap in smooth plane control".into());
                }
                print!("SITE {i}");
                for v in site
                    .position
                    .into_iter()
                    .chain(s.generator_velocities()[&site.id])
                {
                    print!(" {v:.17e}");
                }
                println!();
            }
        }
        f.gas.append(&mut f.particles);
        Ok(f.gas)
    }
}

pub(super) fn endpoint(gas: &AdaptiveSteps3, dm: &[Particle], index: usize) -> Result<()> {
    let s = gas.synchronized();
    let geometry = OperatorMesh3::from_validated(s.geometry())?;
    let fits = (0..s.cells().len())
        .map(|i| geometry.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&geometry, s.field(), &fits)?;
    print!("ENDPOINT {index} {:.17e}", s.time());
    for x in totals(s, dm) {
        print!(" {x:.17e}");
    }
    for values in [&div.cell_ls, &div.face_mean, &div.face_limited] {
        if values.iter().any(|x| !x.is_finite()) {
            return Err("invalid magnetic diagnostic".into());
        }
        print!(
            " {:.17e}",
            values.iter().map(|x| x.abs()).fold(0., f64::max)
        );
    }
    println!();
    for (i, p) in dm.iter().enumerate() {
        print!("STATE {i}");
        for v in p.position().into_iter().chain(p.canonical_momentum()) {
            print!(" {v:.17e}");
        }
        println!();
    }
    Ok(())
}

pub(crate) fn run_live(method: &str, refinement: usize, flows: bool) -> Result<()> {
    let inject = (method == "late" || (flows && method == "reject")) && refinement == 1;
    let mut law = Gravity::new(if inject { "direct" } else { method }, refinement)?;
    law.flows = flows;
    let dt = law.dt();
    let mesh = ParticleMesh::new(8, 1.)?;
    let caps = (0..27)
        .map(|i| if i % 3 == 1 { dt / 2. } else { dt })
        .collect();
    let solver = trajectory::start("chain", "wave", [0.; 3])?.with_cell_step_caps(caps)?;
    let mut gas = AdaptiveSteps3::new(solver, 8, 17)?;
    let mut dm = initial()?;
    println!("LIVE {method} {refinement} {dt:.17e}");
    if inject {
        let saved = checkpoint(&gas, &dm, None, 0)?;
        window(&mut gas, &mut dm, &mesh, method, 0, Some(&law))?;
        if saved != checkpoint(&gas, &dm, None, 0)? {
            return Err("failed live force leaked into the parent".into());
        }
        println!("UNCHANGED");
        return Ok(());
    }
    compare_restart(law, mesh, gas, dm)
}

pub(crate) fn run_smooth(method: &str, refinement: usize) -> Result<()> {
    if !matches!(refinement, 1 | 2) {
        return Err("expected smooth refinement 1 or 2".into());
    }
    let case = smooth::Smooth::parse(method)?;
    let law = Gravity {
        method: method.to_owned(),
        refinement,
        tree: None,
        flows: true,
        smooth: Some(case),
    };
    let (gas, dm) = case.initial(law.dt())?;
    println!("WAVE {method} {refinement} {:.17e}", law.dt());
    compare_restart(law, ParticleMesh::new(case.force_side, 1.)?, gas, dm)
}

fn compare_restart(
    law: Gravity,
    mesh: ParticleMesh,
    mut gas: AdaptiveSteps3,
    mut dm: Vec<Particle>,
) -> Result<()> {
    let refinement = law.refinement;
    endpoint(&gas, &dm, 0)?;
    for index in 0..refinement {
        window(&mut gas, &mut dm, &mesh, "live", index, Some(&law))?;
    }
    endpoint(&gas, &dm, refinement)?;
    let saved = law.pack(&checkpoint(&gas, &dm, None, refinement)?);
    let bytes = law.unpack(&saved)?;
    let (mut restart, mut copy, sources) = if let Some(case) = law.smooth {
        let state = joint::resume_with_count(bytes, refinement, H, case.dm_side.pow(3))?;
        if state.0.synchronized().cells().len() != case.gas_side.pow(3) {
            return Err("wrong smooth gas resolution".into());
        }
        state
    } else {
        joint::resume_at(bytes, refinement, H)?
    };
    if sources.is_some() {
        return Err("unexpected remap sites".into());
    }
    for index in refinement..2 * refinement {
        window(&mut gas, &mut dm, &mesh, "live", index, Some(&law))?;
    }
    endpoint(&gas, &dm, 2 * refinement)?;
    println!("RESUME");
    for index in refinement..2 * refinement {
        window(&mut restart, &mut copy, &mesh, "live", index, Some(&law))?;
    }
    let bytes = checkpoint(&gas, &dm, None, 2 * refinement)?;
    if !gas.is_finished()
        || !restart.is_finished()
        || bytes != checkpoint(&restart, &copy, None, 2 * refinement)?
    {
        return Err("live gravity restart differs".into());
    }
    println!(
        "MATCH {}",
        mhd_io::digest(&[&bytes])
            .map(|b| format!("{b:02x}"))
            .join("")
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn smooth_method_and_clock_are_bound_to_restart() -> Result<()> {
        let law = |method: &str, refinement| -> Result<Gravity> {
            Ok(Gravity {
                method: method.to_owned(),
                refinement,
                tree: None,
                flows: true,
                smooth: Some(smooth::Smooth::parse(method)?),
            })
        };
        let saved = law("fixed-linear", 1)?.pack(b"gas");
        assert_eq!(law("fixed-linear", 1)?.unpack(&saved)?, b"gas");
        for (m, n) in [
            ("drift-linear", 1),
            ("fixed-constant", 1),
            ("fixed-linear", 2),
        ] {
            assert!(law(m, n)?.unpack(&saved).is_err());
        }
        let fine = law("drift-linear-g8p16", 1)?.pack(b"fine");
        for m in [
            "drift-linear",
            "drift-linear-g4p16",
            "drift-linear-g8p8",
            "drift-linear-g8p16-sub2",
        ] {
            assert!(law(m, 1)?.unpack(&fine).is_err());
        }
        let dense = law("drift-linear-g8p16d16-sub2", 1)?.pack(b"dense");
        assert!(law("drift-linear-g8p16-sub2", 1)?.unpack(&dense).is_err());
        let planes = law("fluid-spectral-g8p16-sub2", 1)?.pack(b"fluid");
        assert!(
            law("drift-spectral-g8p16-sub2", 1)?
                .unpack(&planes)
                .is_err()
        );
        for m in [
            "fluid-spectral",
            "fluid-spectral-g8p16",
            "fluid-spectral-g8p8-sub1",
            "fluid-constant-g8p16-sub1",
            "fixed-spectral-g8p16-sub1",
            "drift-spectral-g4p16-sub1",
            "fluid-spectral-g8p16-sub2-sub1",
            "fluid-linear-g8p16-sub2",
            "fluid-constant-g4p8-sub2",
            "fixed-linear-g8p16d16",
            "fixed-linear-g4p16d16-sub2",
            "fixed-linear-g8p16d32-sub2",
            "fixed-constant-g8p4",
            "fixed-linear-g16p16",
            "fixed-linear-g8p8-x",
            "fixed-linear-sub2",
        ] {
            assert!(smooth::Smooth::parse(m).is_err());
        }
        let matched = law("fluid-spectral-g8p16-sub1", 2)?.pack(b"one window");
        for (case, level) in [
            ("cross-fluid-spectral-g8p16-sub1", 2),
            ("crossb-fluid-spectral-g8p16-sub1", 2),
            ("fluid-spectral-g8p16-sub2", 2),
            ("fluid-spectral-g8p16-sub1", 1),
            ("drift-spectral-g8p16-sub1", 2),
            ("fluid-spectral-g8p16d16-sub1", 2),
        ] {
            assert!(law(case, level)?.unpack(&matched).is_err());
        }
        assert!(run_smooth("fluid-spectral-g8p16-sub1", 1).is_err());
        assert!(run_smooth("fixed-unknown", 1).is_err());
        assert!(run_smooth("drift-spectral", 4).is_err());
        let crossed = law("cross-fluid-spectral-g8p16-sub1", 2)?.pack(b"crossed");
        assert!(
            law("crossb-fluid-spectral-g8p16-sub1", 2)?
                .unpack(&crossed)
                .is_err()
        );
        for invalid in [
            "cross-drift-spectral-g8p16-sub1",
            "cross-fluid-spectral-g4p8-sub2",
            "crossb-fluid-spectral-g8p8-sub2",
            "crossb-fixed-spectral-g8p16",
            "cross-advect-linear-g8p16-sub2",
            "cross-cross-fluid-spectral-g8p16-sub1",
        ] {
            assert!(smooth::Smooth::parse(invalid).is_err());
        }
        Ok(())
    }

    #[test]
    fn crossed_waves_move_three_planes_and_preserve_both_masses() -> Result<()> {
        let regular = "cross-fluid-spectral-g8p16-sub1";
        let case = smooth::Smooth::parse(regular)?;
        let dt = H / 2.;
        let (mut gas, mut dm) = case.initial(dt)?;
        let magnetic = smooth::Smooth::parse("crossb-fluid-spectral-g8p16-sub1")?;
        let (reference, particles) = magnetic.initial(dt)?;
        let a = gas.synchronized();
        let b = reference.synchronized();
        assert_eq!(a.cells().len(), 512);
        assert!((a.cells().iter().map(|q| q.conserved[0]).sum::<f64>() - 1.).abs() < 1e-12);
        assert!((dm.iter().map(|p| p.mass()).sum::<f64>() - 1.).abs() < 1e-12);
        for (u, v) in a.primitives().iter().zip(b.primitives()) {
            assert_eq!(u.density, v.density);
            assert_eq!(u.velocity, v.velocity);
            assert_eq!(u.magnetic, [0.; 3]);
            assert_eq!(v.magnetic, [0.25, 0., 0.]);
        }
        for (p, q) in dm.iter().zip(particles) {
            assert_eq!(p.mass(), q.mass());
            assert_eq!(p.position(), q.position());
        }
        let law = Gravity {
            method: regular.into(),
            refinement: 2,
            tree: None,
            flows: true,
            smooth: Some(case),
        };
        let mesh = ParticleMesh::new(case.force_side, 1.)?;
        window(&mut gas, &mut dm, &mesh, "live", 0, Some(&law))?;
        let state = gas.synchronized();
        assert_eq!(state.time(), dt);
        for k in 0..3 {
            let mut values = state.generator_velocities().values().map(|v| v[k]);
            let first = values.next().ok_or("missing generator")?;
            assert!(values.any(|x| (x - first).abs() > 0.01));
        }
        assert!((state.cells().iter().map(|q| q.conserved[0]).sum::<f64>() - 1.).abs() < 1e-12);
        assert!((dm.iter().map(|p| p.mass()).sum::<f64>() - 1.).abs() < 1e-12);
        Ok(())
    }

    #[test]
    fn two_mixed_gas_windows_with_live_refined_forces() -> Result<()> {
        let method = "drift-linear-g8p16-sub2";
        let case = smooth::Smooth::parse(method)?;
        let law = Gravity {
            method: method.into(),
            refinement: 1,
            tree: None,
            flows: true,
            smooth: Some(case),
        };
        let (mut gas, mut dm) = case.initial(H)?;
        let mesh = ParticleMesh::new(case.force_side, 1.)?;
        window(&mut gas, &mut dm, &mesh, "live", 0, Some(&law))?;
        assert_eq!(gas.synchronized().time(), H);
        Ok(())
    }

    #[test]
    fn one_mixed_window_matches_the_coarse_gas_caps_and_restarts() -> Result<()> {
        let single = smooth::Smooth::parse("fluid-spectral-g8p16-sub1")?;
        let double = smooth::Smooth::parse("fluid-spectral-g8p16-sub2")?;
        let (a, pa) = single.initial(H / 2.)?;
        let (b, pb) = double.initial(H)?;
        assert_eq!(checkpoint(&a, &pa, None, 0)?, checkpoint(&b, &pb, None, 0)?);
        run_smooth("fluid-spectral-g8p16-sub1", 2)
    }

    #[test]
    fn held_path_rejects_mismatched_clocks_and_restarts() -> Result<()> {
        let hold = "fluid-spectral-g8p16-hold2";
        for bad in [
            "fixed-spectral-g8p16-hold2",
            "advect-spectral-g8p8-sub2",
            "fluid-linear-g8p16-hold2",
            "fluid-spectral-g4p16-hold2",
            "advect-spectral-g8p16",
            "advect-spectral-g8p16-sub2-hold2",
        ] {
            assert!(smooth::Smooth::parse(bad).is_err());
        }
        assert!(run_smooth(hold, 1).is_err());
        assert!(run_smooth("advect-spectral-g8p16-sub2", 1).is_err());
        let mut law = Gravity::new("cic", 2)?;
        law.method = hold.into();
        let saved = law.pack(b"held");
        for wrong in [
            "fluid-spectral-g8p16-sub1",
            "fluid-spectral-g8p16-sub2",
            "advect-spectral-g8p16-hold2",
        ] {
            law.method = wrong.into();
            assert!(law.unpack(&saved).is_err());
        }
        run_smooth(hold, 2)
    }

    #[test]
    fn plane_advection_without_lloyd_still_uses_the_kicked_gas() -> Result<()> {
        let advect = smooth::Smooth::parse("advect-spectral-g8p16-hold2")?;
        let regular = smooth::Smooth::parse("fluid-spectral-g8p16-hold2")?;
        let (a, _) = advect.initial(H / 2.)?;
        let (b, _) = regular.initial(H / 2.)?;
        let speed = |s: &AdaptiveSteps3| {
            let state = s.synchronized();
            let cell = &state.geometry().cells()[0];
            (
                state.generator_velocities()[&cell.generator.id][0],
                state.primitives()[0].velocity[0],
            )
        };
        let trial = |mut gas: AdaptiveSteps3, case: smooth::Smooth, method: &str| -> Result<_> {
            let mut law = Gravity::new("cic", 2)?;
            law.smooth = Some(case);
            law.method = method.into();
            law.flows = true;
            let (_, mut dm) = case.initial(law.dt())?;
            let mesh = ParticleMesh::new(case.force_side, 1.)?;
            window(&mut gas, &mut dm, &mesh, "live", 0, Some(&law))?;
            Ok(speed(&gas).0)
        };
        let u = speed(&a).1;
        let v = trial(a, advect, "advect-spectral-g8p16-hold2")?;
        let corrected = trial(b, regular, "fluid-spectral-g8p16-hold2")?;
        assert!((v - u).abs() > 1e-8);
        assert!((v - corrected).abs() > 1e-5);
        Ok(())
    }

    #[test]
    fn kicked_wave_deforms_the_mesh_and_restarts() -> Result<()> {
        let method = "fluid-spectral-g8p16-sub2";
        let case = smooth::Smooth::parse(method)?;
        let law = Gravity {
            method: method.into(),
            refinement: 1,
            tree: None,
            flows: true,
            smooth: Some(case),
        };
        let (mut gas, mut dm) = case.initial(H)?;
        let mesh = ParticleMesh::new(case.force_side, 1.)?;
        window(&mut gas, &mut dm, &mesh, "live", 0, Some(&law))?;
        let state = gas.synchronized();
        let cells = state.geometry().cells();
        let volume = 1. / 512.;
        assert!(cells.iter().any(|c| c.volume > 1.0001 * volume));
        assert!(cells.iter().any(|c| c.volume < 0.9999 * volume));
        let speeds = state.generator_velocities();
        assert!(speeds.values().any(|w| w[0] > 0.13));
        assert!(speeds.values().any(|w| w[0] < 0.12));
        run_smooth("fluid-spectral-g4p8-sub2", 1)
    }

    #[test]
    fn denser_particle_lattice_leaves_the_gas_unchanged() -> Result<()> {
        let control = smooth::Smooth::parse("fixed-spectral-g8p8-sub2")?;
        let (gas, points) = control.initial(H)?;
        let mut first = None;
        for (method, force_side) in [
            ("fixed-spectral-g8p8d16-sub2", 8),
            ("fixed-spectral-g8p16d16-sub2", 16),
        ] {
            let case = smooth::Smooth::parse(method)?;
            assert_eq!(case.force_side, force_side);
            let (copy, dense) = case.initial(H)?;
            assert_eq!(dense.len(), 4096);
            assert!((dense.iter().map(Particle::mass).sum::<f64>() - 1.).abs() < 1e-12);
            let bytes = checkpoint(&copy, &dense, None, 0)?;
            assert_eq!(bytes, checkpoint(&gas, &dense, None, 0)?);
            assert!(joint::resume_with_count(&bytes, 0, 0., points.len()).is_err());
            let wrong = checkpoint(&copy, &points, None, 0)?;
            assert!(joint::resume_with_count(&wrong, 0, 0., dense.len()).is_err());
            if let Some(previous) = &first {
                assert_eq!(&bytes, previous);
            } else {
                first = Some(bytes);
            }
        }
        Ok(())
    }

    #[test]
    fn particle_refinement_runs_both_pm_resolutions_through_restart() -> Result<()> {
        run_smooth("fixed-spectral-g8p8d16-sub2", 1)?;
        run_smooth("drift-linear-g8p16d16-sub2", 1)
    }

    #[test]
    fn refined_grids_bind_particle_sample_and_restart() -> Result<()> {
        let case = smooth::Smooth::parse("fixed-spectral-g8p16")?;
        assert_eq!((case.gas_side, case.force_side, case.dm_side), (8, 16, 8));
        let (gas, dm) = case.initial(H)?;
        assert_eq!((gas.synchronized().cells().len(), dm.len()), (512, 512));
        let data = checkpoint(&gas, &dm, None, 0)?;
        assert!(joint::resume_at(&data, 0, 0.).is_err());
        let (copy, particles, _) = joint::resume_with_count(&data, 0, 0., 512)?;
        assert_eq!(checkpoint(&copy, &particles, None, 0)?, data);
        let other = smooth::Smooth::parse("drift-linear-g4p8")?;
        let (coarse, points) = other.initial(H)?;
        assert_eq!(coarse.synchronized().cells().len(), 64);
        assert_eq!(
            checkpoint(&coarse, &points, None, 0)?,
            checkpoint(&coarse, &dm, None, 0)?
        );
        Ok(())
    }

    #[test]
    fn restart_binds_method_and_clock() -> Result<()> {
        let law = Gravity::new("direct", 2)?;
        let mut data = law.pack(b"joint");
        assert_eq!(law.unpack(&data)?, b"joint");
        assert!(Gravity::new("cic", 2)?.unpack(&data).is_err());
        assert!(Gravity::new("direct", 4)?.unpack(&data).is_err());
        data[19] ^= 1;
        assert!(law.unpack(&data).is_err());
        assert!(Gravity::new("direct", 3).is_err());
        assert!(Gravity::new("unknown", 1).is_err());
        Ok(())
    }

    #[test]
    fn cic_control_preserves_every_original_force() -> Result<()> {
        let run = trajectory::start("chain", "wave", [0.; 3])?;
        let s = run.synchronized();
        let dm = initial()?;
        let mesh = ParticleMesh::new(8, 1.)?;
        let old = volume::accelerations(&mesh, s, &catalog(s, &dm, None)?)?;
        let actual = Gravity::new("cic", 1)?.evaluate(&mesh, s, &dm, 0, 0)?;
        assert_eq!(old, actual);
        Ok(())
    }

    #[test]
    fn reference_rejects_periodic_softened_pairs() -> Result<()> {
        let dm = initial()?;
        let a = Particle::from_canonical_momentum(dm[0].id(), 1., [0.999, 0., 0.], [0.; 3])?;
        let b = Particle::from_canonical_momentum(dm[1].id(), 1., [0.001, 0., 0.], [0.; 3])?;
        assert!(point::reference(&[a, b]).is_err());
        Ok(())
    }
}
