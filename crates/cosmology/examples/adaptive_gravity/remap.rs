//! Matched retained-site and balanced volume controls on each law's own path.
//! See benchmarks/m4/adaptation/volume/remap/PLAN.md.
//! The transport and moving-frame controls are in volume/transport/PLAN.md.
#[path = "remap/transport.rs"]
mod transport;
use super::{Particle, ParticleMesh, PeriodicMhd3, Result, Sources, fixture, joint, volume};
use cosmology::{CicBalance, CicOrigin, RemapReport, VolumeCic};
use mhd_vector_pot::moving3::local_steps::AdaptiveSteps3;
use std::borrow::Cow;
use std::io::{BufWriter, Write};
use volume::{NODE_LIMIT, masses};

const NO_FIT: RemapReport = RemapReport {
    iterations: 0,
    residual: 0.,
};

fn pack(
    mesh: &ParticleMesh,
    mode: &str,
    balance: Option<&CicBalance<'_>>,
    state: &[u8],
) -> Vec<u8> {
    let mut w = mhd_io::Encoder::new();
    w.bytes(b"remap-cic");
    w.usize(mesh.cells_per_axis());
    w.float(mesh.box_length());
    w.string(if mode == "resume" { "mixed" } else { mode });
    w.boolean(balance.is_some());
    if let Some(b) = balance {
        w.usize(b.factors().len());
        for &x in b.factors() {
            w.float(x);
        }
    }
    w.bytes(state);
    mhd_io::seal(1, &w.finish())
}

fn unpack<'a, 'b>(
    mesh: &'a ParticleMesh,
    balanced: bool,
    data: &'b [u8],
) -> Result<(Option<CicBalance<'a>>, &'b [u8])> {
    let mut r = mhd_io::Decoder::new(mhd_io::unseal(data, 1)?);
    if r.bytes()? != b"remap-cic"
        || r.usize()? != mesh.cells_per_axis()
        || r.float()? != mesh.box_length()
        || r.string()? != "mixed"
        || r.boolean()? != balanced
    {
        return Err("wrong gravity control on restart".into());
    }
    let balance = if balanced {
        let n = r.count(8)?;
        if n != mesh.cells_per_axis().pow(3) || n > NODE_LIMIT {
            return Err("wrong PM factor count".into());
        }
        let b = (0..n)
            .map(|_| r.float())
            .collect::<std::result::Result<Vec<_>, _>>()?;
        Some(CicBalance::from_factors(mesh, b)?)
    } else {
        None
    };
    let state = r.bytes()?;
    r.finish()?;
    Ok((balance, state))
}

#[test]
fn restored_factors_require_the_same_mesh_and_mode() -> Result<()> {
    let mesh = ParticleMesh::new(4, 1.)?;
    let mut b = vec![1.; 64];
    b[9] = 0.4375;
    let weights = CicBalance::from_factors(&mesh, b)?;
    let mut data = pack(&mesh, "mixed", Some(&weights), b"checkpoint");
    let (a, bytes) = unpack(&mesh, true, &data)?;
    assert_eq!(a.unwrap().factors(), weights.factors());
    assert_eq!(bytes, b"checkpoint");
    assert!(unpack(&mesh, false, &data).is_err());
    assert!(unpack(&ParticleMesh::new(5, 1.)?, true, &data).is_err());
    assert!(unpack(&ParticleMesh::new(4, 2.)?, true, &data).is_err());
    assert!(unpack(&mesh, true, &pack(&mesh, "off", Some(&weights), b"")).is_err());
    data[109] ^= 1;
    assert!(unpack(&mesh, true, &data).is_err());
    Ok(())
}

struct Model<'a> {
    mesh: &'a ParticleMesh,
    sites: Option<Sources>,
    balance: Option<CicBalance<'a>>,
    origin: Option<CicOrigin>,
}

fn assignment<'a, 'b>(
    gas: &PeriodicMhd3,
    balance: &'b CicBalance<'a>,
    origin: Option<&CicOrigin>,
) -> Result<(Cow<'b, CicBalance<'a>>, VolumeCic<'a>)> {
    let g = gas.geometry();
    if let Some(o) = origin {
        let (current, assignment) = balance.transported(o, g, &masses(gas), NODE_LIMIT)?;
        Ok((Cow::Owned(current), assignment))
    } else {
        Ok((Cow::Borrowed(balance), balance.assignment(g, NODE_LIMIT)?))
    }
}

impl Model<'_> {
    fn edit(&mut self, gas: &mut AdaptiveSteps3, window: usize) -> Result<RemapReport> {
        // Keep the entire parent, including its allocator, until both transfers succeed.
        let (mut trial, _) = AdaptiveSteps3::from_checkpoint(&gas.checkpoint_bytes(&[])?)?;
        let mut sites = self.sites.clone();
        joint::edit(&mut trial, &mut sites, window)?;
        let mut report = NO_FIT;
        if let Some(b) = &self.balance {
            let prev = gas.synchronized();
            let (current, weights) = assignment(prev, b, self.origin.as_ref())?;
            let target = weights.gas_nodes(prev.geometry(), &masses(prev))?;
            let next = trial.synchronized();
            let (new, fit) =
                current.remap(next.geometry(), &masses(next), &target, NODE_LIMIT, 2048)?;
            if self.origin.is_some() {
                self.origin = Some(CicOrigin::new(next.geometry())?);
            }
            self.balance = Some(new);
            report = fit;
        }
        self.sites = sites;
        *gas = trial;
        Ok(report)
    }

    fn snapshot(
        &self,
        out: &mut impl Write,
        label: &str,
        gas: &PeriodicMhd3,
        dm: &[Particle],
        report: RemapReport,
    ) -> Result<()> {
        // Record the unbiased volume reference on the actual state, then
        // the field used by this model. Off runs still measure both fields.
        volume::snapshot(out, label, self.mesh, gas, dm)?;
        let (mut forces, particles, energy, diagonal) = match (&self.balance, &self.sites) {
            (Some(b), None) => {
                let (b, v) = assignment(gas, b, self.origin.as_ref())?;
                let m = masses(gas);
                let a = v.forces(gas.geometry(), &m, dm, 1.)?;
                let e = v.energy(gas.geometry(), &m, dm, 1.)?;
                write!(out, "FACTORS")?;
                for x in b.factors() {
                    write!(out, " {x}")?;
                }
                writeln!(out)?;
                (a.gas, a.particles, e.deposited, e.particle_diagonal)
            }
            (None, Some(s)) => {
                let all = joint::catalog(gas, dm, Some(s))?;
                let sites = all.len() - dm.len();
                let mut a = self.mesh.forces(&all, 1.)?;
                let dark = a.split_off(sites);
                let e = self.mesh.mesh_energy(&all, 1.)?;
                for p in &all[..sites] {
                    let [x, y, z] = p.position();
                    writeln!(out, "SITE {} {x} {y} {z}", p.mass())?;
                }
                (
                    s.gather(gas, &a)?,
                    dark,
                    e.deposited,
                    self.mesh.mesh_energy(dm, 1.)?.diagonal,
                )
            }
            _ => return Err("inconsistent remap state".into()),
        };
        forces.extend(particles);
        writeln!(
            out,
            "MODEL {energy} {diagonal} {} {}",
            report.iterations, report.residual
        )?;
        for [x, y, z] in forces {
            writeln!(out, "FORCE {x} {y} {z}")?;
        }
        Ok(())
    }
}

pub(super) fn run(mode: &str, side: usize, law: &str) -> Result<()> {
    let boosted = matches!(mode, "plus" | "minus") && side == 8 && law != "sites";
    if !(boosted
        || matches!(
            (mode, side),
            ("mixed", 4 | 8 | 16) | ("fixed" | "off" | "equal" | "resume", 8)
        ))
        || !matches!(law, "balanced" | "sites" | "transport")
    {
        return Err("unregistered gravity remap".into());
    }
    let mesh = ParticleMesh::new(side, 1.)?;
    let boost = match mode {
        "plus" => [1., -0.5, 0.25],
        "minus" => [-1., 0.5, -0.25],
        _ => [0.; 3],
    };
    let mut gas = fixture::setup(4, mode, boost)?;
    let mut dm = joint::initial()?;
    if boosted {
        for p in &mut dm {
            *p = Particle::from_canonical_momentum(p.id(), p.mass(), p.position(), boost)?;
        }
    }
    let balanced = law != "sites";
    let moving = law == "transport";
    let mut model = Model {
        mesh: &mesh,
        origin: moving
            .then(|| CicOrigin::new(gas.synchronized().geometry()))
            .transpose()?,
        balance: balanced
            .then(|| CicBalance::new(&mesh, NODE_LIMIT))
            .transpose()?,
        sites: (!balanced)
            .then(|| Sources::new(gas.synchronized()))
            .transpose()?,
    };
    let mut out = BufWriter::new(std::io::stdout().lock());
    model.snapshot(&mut out, "START", gas.synchronized(), &dm, NO_FIT)?;
    for window in 0..4 {
        let fit = if mode == "fixed" {
            NO_FIT
        } else {
            model.edit(&mut gas, window)?
        };
        model.snapshot(&mut out, "EDIT", gas.synchronized(), &dm, fit)?;
        let (r, work) =
            joint::advance_using(&mut gas, &mut dm, &mut model.sites, None, |s, all| {
                if mode == "off" {
                    return Ok(vec![[0.; 3]; all.len()]);
                }
                if let Some(b) = &model.balance {
                    let (_, v) = assignment(s, b, model.origin.as_ref())?;
                    let mut a = v.forces(s.geometry(), &masses(s), &all[s.cells().len()..], 1.)?;
                    a.gas.append(&mut a.particles);
                    Ok(a.gas)
                } else {
                    Ok(mesh.forces(all, 1.)?)
                }
            })?;
        let mut mixed = 0;
        let mut gcl = 0.0_f64;
        let mut projection = 0.0_f64;
        for event in &r.events {
            mixed += event.event.committed_mixed_faces;
            gcl = gcl.max(event.max_gcl);
            projection = projection.max(event.event.projection_residual);
        }
        writeln!(
            out,
            "KDK {} {mixed} {gcl} {projection} {} {work} {}",
            r.events.len(),
            r.opening.work + r.closing.work,
            r.opening.work_residual + r.closing.work_residual
        )?;
        model.snapshot(&mut out, "END", gas.synchronized(), &dm, NO_FIT)?;
        let state = joint::checkpoint(&gas, &dm, model.sites.as_ref(), window + 1)?;
        let saved = pack(&mesh, mode, model.balance.as_ref(), &state);
        let saved = transport::encode(model.origin.as_ref(), saved);
        writeln!(out, "HASH {:02x?}", mhd_io::digest(&[&saved]))?;
        if mode == "resume" && window == 1 {
            let (anchors, inner) = transport::decode(moving, &saved)?;
            let (b, payload) = unpack(&mesh, balanced, inner)?;
            (gas, dm, model.sites) = joint::resume(payload, window + 1)?;
            model.origin = anchors
                .map(|a| CicOrigin::restore(gas.synchronized().geometry(), a))
                .transpose()?;
            let rebuilt = pack(&mesh, mode, b.as_ref(), payload);
            if model.sites.is_some() == balanced
                || transport::encode(model.origin.as_ref(), rebuilt) != saved
            {
                return Err("inconsistent remap checkpoint".into());
            }
            model.balance = b;
        }
    }
    if !gas.is_finished() {
        return Err("unfinished gravity remap".into());
    }
    out.flush()?;
    Ok(())
}
