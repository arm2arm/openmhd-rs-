//! One complete dyadic branch of prescribed analytic exchange for the S20 D–E face.
#[path = "support/kinetic_exchange.rs"]
mod kinetic_exchange;
#[path = "support/kinetic_fixture.rs"]
mod kinetic_fixture;
#[path = "support/kinetic_words.rs"]
mod kinetic_words;
use kinetic_exchange::{Exchange, Fields};
use kinetic_fixture::Fixture;
use kinetic_words::{Result, token, vector, word};
use moving_mesh::three_d::{
    FaceKey3, Generator3, GeometryError3, HalfSpaceOracle3, Image3,
    kinetic::{
        clock::{FaceSampling3, MacroPartition3, StageTime3},
        contact::{KineticCellPath3, OwnerConstraint3, three_sides_exclude_face3},
    },
    prescribed_motion_rates3,
};
use std::{
    collections::BTreeMap,
    io::{self, Write},
};

fn materialize(f: &Fixture, t: StageTime3) -> std::result::Result<Vec<Generator3>, GeometryError3> {
    let mut sites = f.sites.clone();
    for (site, velocity) in sites.iter_mut().zip(&f.velocities) {
        for (x, &w) in site.position.iter_mut().zip(velocity) {
            let delta = w * t.elapsed_arg;
            *x += delta;
            if !(*x > 0. && *x < 1.) {
                return Err(GeometryError3::Unrepresentable("S20 primary cloud lift"));
            }
        }
    }
    Ok(sites)
}

fn full_cloud_positive(
    f: &Fixture,
    sites: &[Generator3],
) -> std::result::Result<bool, GeometryError3> {
    let zero = vec![[0.; 3]; sites.len()];
    let mut present = [false; 2];
    for (flag, (i, j)) in present.iter_mut().zip([(3, 4), (4, 3)]) {
        let owner =
            KineticCellPath3::new(f.domain, [0.; 3], sites, &zero, sites[i].id, f.dt, 100_000)?;
        *flag = owner
            .at(0, 0)?
            .contact(OwnerConstraint3::Neighbour(sites[j].id, Image3::ZERO))?
            .dimension()
            == Some(2);
    }
    if present[0] != present[1] {
        return Err(GeometryError3::InvalidTopology(
            "opposite exact cloud incidences disagree",
        ));
    }
    Ok(present[0])
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    Ok(mhd_parallel::run_cli(&args, run)?)
}

fn run(args: &[String]) -> Result<()> {
    let mut args = args.iter().cloned();
    let first = token(&mut args)?;
    let (level, sampling, macro_count): (u8, Option<FaceSampling3>, u32) =
        if first == "--macro-parts" {
            let count = token(&mut args)?.parse()?;
            (token(&mut args)?.parse()?, None, count)
        } else {
            (first.parse()?, Some(token(&mut args)?.parse()?), 1)
        };
    let fields = Fields {
        gamma: word(&mut args)?,
        pressure: word(&mut args)?,
        rho0: word(&mut args)?,
        density_amplitudes: vector(&mut args)?,
        potential_amplitude: word(&mut args)?,
        flow: vector(&mut args)?,
        mean: vector(&mut args)?,
    };
    fields.validate()?;
    let f = kinetic_fixture::read(&mut args)?;
    if !f.sites.windows(2).all(|p| p[0].id < p[1].id)
        || f.velocities
            .iter()
            .enumerate()
            .any(|(i, w)| i != 4 && *w != [0.; 3])
    {
        return Err("incompatible S20 owner order or moving sites".into());
    }
    let clock = MacroPartition3::new(0., f.dt, 1., macro_count)?;
    let key = |i: usize| OwnerConstraint3::Neighbour(f.sites[i].id, Image3::ZERO);
    let sides = [key(0), key(1), key(2)];
    let rows = |i: usize| {
        KineticCellPath3::new(
            f.domain,
            [0.; 3],
            &f.sites,
            &f.velocities,
            f.sites[i].id,
            f.dt,
            100_000,
        )?
        .predicate_rows(1.)
    };
    let d = rows(3)?;
    let e = rows(4)?;
    let cert = d.transient_triangle(key(4), sides, 48)?;
    let reverse = e.transient_triangle(key(3), sides, 48)?;
    for i in 0..2 {
        if cert
            .contact_polynomial
            .sign_at_root(&reverse.contact_polynomial, i, 48)?
            != 0
            || reverse
                .contact_polynomial
                .sign_at_root(&cert.contact_polynomial, i, 48)?
                != 0
        {
            return Err("opposite cloud event roots differ".into());
        }
    }
    let select = clock.choose_clock_stage(&cert, |t| {
        let sites = materialize(&f, t)?;
        Ok(full_cloud_positive(&f, &sites)?.then_some(()))
    })?;
    let witness = select
        .chosen
        .ok_or("no materialized positive-face clock tick")?
        .0
        .tick;
    let knots = match sampling {
        Some(mode) => {
            let (_, _, single) = clock.spans().next().ok_or("missing physical macrostep")?;
            let compulsory = cert.compulsory_ticks(single, level, witness, mode)?;
            single.branch(level, &compulsory)?
        }
        None => clock.branch(&cert, level, witness)?,
    };
    let mut out = io::BufWriter::new(io::stdout().lock());
    if sampling.is_none() {
        writeln!(
            out,
            "PARTITION {macro_count} {level} {}",
            clock.fraction_bits()
        )?;
        for (j, (first, last, local)) in clock.spans().enumerate() {
            writeln!(
                out,
                "MACRO {j} {first} {last} {} {:016x} {:016x} {:016x}",
                local.fraction_bits(),
                clock.stage(first)?.time_arg.to_bits(),
                clock.stage(last)?.time_arg.to_bits(),
                local.stage(local.ticks())?.elapsed_arg.to_bits()
            )?;
        }
    }
    writeln!(
        out,
        "CLOCK {} {level} {witness} {} {} {} {} {} {}",
        clock.fraction_bits(),
        sampling.map_or(3, |mode| mode as u8),
        cert.fraction_bits,
        cert.roots[0].lower,
        cert.roots[0].upper,
        cert.roots[1].lower,
        cert.roots[1].upper
    )?;
    for (stage, reason) in select.rejected {
        writeln!(out, "REJECT {} {reason:?}", stage.tick)?;
    }
    let velocities = f
        .sites
        .iter()
        .zip(&f.velocities)
        .map(|(s, w)| (s.id, *w))
        .collect::<BTreeMap<_, _>>();
    let face_key = FaceKey3::Interior {
        lo: f.sites[3].id,
        hi: f.sites[4].id,
        hi_image: Image3::ZERO,
    };
    let mut exchange = Exchange::default();
    let mut previous = None;
    let mut hits = 0;
    for tick in knots {
        let t = clock.stage(tick)?;
        let sites = materialize(&f, t)?;
        let target = cert
            .contact_polynomial
            .sign_at_dyadic(u64::from(tick), t.fraction_bits)?
            == cert.determinant_sign;
        let excluded = three_sides_exclude_face3(
            sites[3].position,
            sites[4].position,
            [0, 1, 2].map(|i| sites[i].position),
        )?;
        let cloud = !excluded && full_cloud_positive(&f, &sites)?;
        if cloud != target {
            return Err(format!("target and rounded cloud differ at tick {tick}").into());
        }
        let mut rate = [0.; 9];
        if cloud {
            let mesh = HalfSpaceOracle3::build_motion_epoch(f.domain, &sites)
                .map_err(|e| format!("backend at {tick}: {e}"))?;
            let j = mesh
                .faces()
                .binary_search_by_key(&face_key, |face| face.key)
                .map_err(|_| format!("backend omitted positive face at tick {tick}"))?;
            let face = &mesh.faces()[j];
            if mesh.cells()[face.left as usize].generator.id != sites[3].id
                || face.right.map(|r| mesh.cells()[r as usize].generator.id) != Some(sites[4].id)
                || face.polygon.len() != 3
            {
                return Err(format!("incompatible backend triangle at tick {tick}").into());
            }
            for (i, peer, sign) in [(3, 4, 1), (4, 3, -1)] {
                let cell = mesh.cell(mesh.cell_by_id(sites[i].id).ok_or("missing owner")?)?;
                if cell
                    .incidences
                    .iter()
                    .filter(|a| {
                        a.face as usize == j
                            && a.sign == sign
                            && a.neighbour == Some((sites[peer].id, Image3::ZERO))
                    })
                    .count()
                    != 1
                {
                    return Err("unpaired stage face".into());
                }
            }
            let motion = prescribed_motion_rates3(&mesh, &velocities, [0.; 3])?;
            let wn = motion.face(mesh.face_ref(j)?)?.normal_speed;
            let x = std::array::from_fn(|k| sites[3].position[k] + face.centroid_offset[k]);
            rate = fields.rates(x, t.time_arg, face.normal, face.area, wn)?;
            write!(
                out,
                "FACE {tick} {} {} {}",
                mesh.epoch().value(),
                sites[3].id.entity(),
                sites[4].id.entity()
            )?;
            for v in x.into_iter().chain(face.normal).chain([wn]) {
                write!(out, " {:016x}", v.to_bits())?;
            }
            writeln!(out)?;
            hits += 1;
        }
        write!(
            out,
            "STAGE {tick} {:016x} {:016x} {} {}",
            t.elapsed_arg.to_bits(),
            t.time_arg.to_bits(),
            excluded as u8,
            cloud as u8
        )?;
        for v in rate {
            write!(out, " {:016x}", v.to_bits())?;
        }
        writeln!(out)?;
        if let Some((before, v)) = previous {
            let step = clock.interval(before, tick)?;
            exchange.advance(step.step_arg, v, rate)?;
            writeln!(
                out,
                "STEP {before} {tick} {:016x} {:016x}",
                step.step_arg.to_bits(),
                step.endpoint_weight.to_bits()
            )?;
        }
        previous = Some((tick, rate));
    }
    if sampling != Some(FaceSampling3::Uniform) && hits == 0 {
        return Err("scheduled interior face was not evaluated".into());
    }
    write!(out, "EXCHANGE {hits}")?;
    for v in exchange.signed.into_iter().chain(exchange.absolute) {
        write!(out, " {:016x}", v.to_bits())?;
    }
    writeln!(out)?;
    Ok(out.flush()?)
}
