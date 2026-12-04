//! Initialize and evolve the C03 blast and 3D Orszag–Tang fixtures.
use mhd_core::{IdealGas, dot};
use mhd_vector_pot::moving3::{
    CellMaterial3, CellState3, Model3, PeriodicMhd3, Result, StageReport3,
};
use mhd_vector_pot::operators3::independent_divergence;
use moving_mesh::three_d::{
    Boundary3, Domain3, FaceKey3, Generator3, Image3, ValidatedGeometry3, Vec3,
    fit::FitOrder3,
    operator_mesh::{CellId, OperatorMesh3},
};
use std::f64::consts::TAU;
use std::io::{self, Write};

const GAMMA: f64 = 5. / 3.;
const EPSILON: f64 = 0.2;
const PATH_IMAGE_BUDGET: usize = 100_000;

#[derive(Clone, Copy)]
enum Fixture {
    Blast,
    Vortex,
}

#[derive(Clone, Copy)]
enum Motion {
    Fixed,
    Rigid,
    Separable,
}

impl Motion {
    fn select(name: &str) -> Result<Self> {
        match name {
            "fixed" => Ok(Self::Fixed),
            "rigid" => Ok(Self::Rigid),
            "separable" => Ok(Self::Separable),
            _ => Err("select fixed, rigid or separable mesh motion".into()),
        }
    }

    fn parameters(self) -> Vec3 {
        match self {
            Self::Fixed => [0.; 3],
            Self::Rigid => [0.5, -0.25, 0.125],
            Self::Separable => [0.25, -0.1875, 0.125],
        }
    }

    fn velocity(self, position: Vec3) -> Vec3 {
        let parameters = self.parameters();
        match self {
            Self::Fixed | Self::Rigid => parameters,
            Self::Separable => {
                std::array::from_fn(|k| parameters[k] * (0.25 - (position[k] - 0.5).abs()))
            }
        }
    }
}

impl Fixture {
    fn select(name: &str) -> Result<Self> {
        match name {
            "periodic-blast-v1" => Ok(Self::Blast),
            "periodic-orszag-tang-v1" => Ok(Self::Vortex),
            _ => Err("expected periodic-blast-v1 or periodic-orszag-tang-v1".into()),
        }
    }

    fn end_time(self) -> f64 {
        match self {
            Self::Blast => 0.02,
            Self::Vortex => 1.,
        }
    }

    fn model(self) -> Result<Model3> {
        let oblique = 10. / 2_f64.sqrt();
        let (mean_field, field_scale) = match self {
            Self::Blast => ([oblique, 0., oblique], 10.),
            Self::Vortex => ([0.; 3], (2. * TAU).sqrt().recip()),
        };
        Ok(Model3 {
            eos: IdealGas::new(GAMMA)?,
            mean_field,
            reference_velocity: [0.; 3],
            field_scale,
        })
    }

    fn material(self, center: Vec3, width: f64, volume: f64) -> CellMaterial3 {
        let (density, velocity, pressure, speed_squared, potential) = match self {
            Self::Blast => {
                let offset = center.map(|x| x - 0.5);
                let pressure = if dot(offset, offset) < 0.125_f64.powi(2) {
                    100.
                } else {
                    1.
                };
                (1., [0.; 3], pressure, 0., [0.; 3])
            }
            Self::Vortex => {
                let normalization = 2. * TAU;
                let phase = center.map(|x| TAU * x);
                let half_width = 0.5 * TAU * width;
                let mean_sine = phase.map(|angle| angle.sin() * sinc(half_width));
                let mean_square =
                    phase.map(|angle| 0.5 * (1. - (2. * angle).cos() * sinc(2. * half_width)));
                let z = EPSILON * mean_sine[2];
                let z_squared = EPSILON * EPSILON * mean_square[2];
                let in_plane_squared = 1. + 2. * z + z_squared;
                let velocity = [-(1. + z) * mean_sine[1], (1. + z) * mean_sine[0], z];
                let speed_squared =
                    in_plane_squared * (mean_square[0] + mean_square[1]) + z_squared;
                let az = (2. * phase[1].cos() + (2. * phase[0]).cos()) / normalization.powf(1.5);
                (
                    GAMMA * GAMMA / normalization,
                    velocity,
                    GAMMA / normalization,
                    speed_squared,
                    [0., 0., az],
                )
            }
        };
        let gas_energy = pressure / (GAMMA - 1.) + 0.5 * density * speed_squared;
        CellMaterial3 {
            gas_conserved: [
                density,
                density * velocity[0],
                density * velocity[1],
                density * velocity[2],
                gas_energy,
            ]
            .map(|q| q * volume),
            potential,
            phi: 0.,
        }
    }
}

fn sinc(x: f64) -> f64 {
    x.sin() / x
}

fn words(out: &mut impl Write, values: impl IntoIterator<Item = f64>) -> io::Result<()> {
    for v in values {
        write!(out, " {:016x}", v.to_bits())?;
    }
    writeln!(out)
}

fn initialize(fixture: Fixture, n: u32, motion: Motion) -> Result<PeriodicMhd3> {
    let width = f64::from(n).recip();
    let count = n.pow(3);
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let sites: Vec<_> = (0..count)
        .map(|i| {
            let entity = format!("{:016x}{i:016x}", 303_u64).parse()?;
            Ok(Generator3 {
                id: CellId::new(entity),
                position: [i % n, (i / n) % n, i / (n * n)].map(|j| (f64::from(j) + 0.5) * width),
                winding: Image3::ZERO,
            })
        })
        .collect::<Result<_>>()?;
    let mesh_velocity = sites
        .iter()
        .map(|g| (g.id, motion.velocity(g.position)))
        .collect();
    PeriodicMhd3::from_material_integrals(
        domain,
        &sites,
        mesh_velocity,
        fixture.model()?,
        |g, owner| {
            let cell = g.cell(owner)?;
            if cell.volume != width.powi(3) || cell.centroid_offset != [0.; 3] {
                return Err("C03 seed requires the registered Cartesian cells".into());
            }
            Ok(fixture.material(cell.generator.position, width, cell.volume))
        },
    )
}

fn prepare(out: &mut impl Write, name: &str, n: u32) -> Result<()> {
    let fixture = Fixture::select(name)?;
    let model = fixture.model()?;
    let count = n.pow(3);
    let sim = initialize(fixture, n, Motion::Fixed)?;
    writeln!(
        out,
        "openmhd-c03-cartesian-initial-v1 {name} {n} {} {count}",
        moving_mesh::parallel::team_size()
    )?;
    write!(out, "MODEL")?;
    words(
        out,
        [GAMMA, fixture.end_time(), model.field_scale]
            .into_iter()
            .chain(model.mean_field),
    )?;
    for (i, cell) in sim.geometry().cells().iter().enumerate() {
        let state = sim.cells()[i];
        let primitive = &sim.primitives()[i];
        write!(out, "CELL {}", cell.generator.id.entity())?;
        words(
            out,
            cell.generator
                .position
                .into_iter()
                .chain([cell.volume])
                .chain(state.conserved)
                .chain(state.potential)
                .chain([state.phi])
                .chain(sim.field()[i])
                .chain([primitive.density, primitive.pressure]),
        )?;
    }
    writeln!(out, "END {count}")?;
    Ok(())
}

fn write_endpoint(out: &mut impl Write, sim: &PeriodicMhd3, step: usize) -> Result<()> {
    let geometry = sim.geometry();
    let mesh = OperatorMesh3::from_validated(geometry)?;
    let fits = (0..geometry.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let divergence = independent_divergence(&mesh, sim.field(), &fits)?;
    write!(
        out,
        "C03_SNAPSHOT {step} {} {}",
        geometry.cells().len(),
        geometry.faces().len()
    )?;
    words(out, [sim.time()])?;
    for (i, cell) in geometry.cells().iter().enumerate() {
        let id = cell.generator.id.entity();
        let [ix, iy, iz] = cell.generator.winding.0;
        let state = sim.cells()[i];
        let gas = sim.primitives()[i];
        write!(out, "CELL {id} {ix} {iy} {iz}")?;
        words(
            out,
            cell.generator
                .position
                .into_iter()
                .chain(cell.centroid_offset)
                .chain([cell.volume])
                .chain(state.conserved)
                .chain(state.potential)
                .chain([state.phi])
                .chain(sim.field()[i])
                .chain([gas.density, gas.pressure])
                .chain([
                    divergence.cell_ls[i],
                    divergence.face_mean[i],
                    divergence.face_limited[i],
                ]),
        )?;
        for face in geometry.oriented_faces(geometry.cell_ref(i)?)? {
            let (peer, image) = face
                .incidence
                .neighbour
                .ok_or("wall face in periodic C03")?;
            let [jx, jy, jz] = image.0;
            let vertices = face.vertices();
            write!(
                out,
                "POLYGON {id} {} {} {} {jx} {jy} {jz} {}",
                face.handle.index(),
                face.incidence.sign,
                peer.entity(),
                vertices.len()
            )?;
            words(out, vertices.flatten())?;
        }
    }
    writeln!(out, "END_SNAPSHOT {step}")?;
    Ok(())
}

fn write_stage_audit(
    out: &mut impl Write,
    stage: &StageReport3,
    geometry: &ValidatedGeometry3,
    cells: &[CellState3],
    field: &[Vec3],
) -> Result<()> {
    for (key, &exchange) in &stage.exchanges {
        let FaceKey3::Interior { lo, hi, hi_image } = key else {
            return Err("wall exchange in periodic C03".into());
        };
        let [ix, iy, iz] = hi_image.0;
        write!(
            out,
            "EXCHANGE {} {} {ix} {iy} {iz}",
            lo.entity(),
            hi.entity()
        )?;
        words(out, exchange)?;
    }
    for (i, c) in geometry.cells().iter().enumerate() {
        write!(out, "STAGE_CELL {}", c.generator.id.entity())?;
        words(
            out,
            [c.volume]
                .into_iter()
                .chain(cells[i].conserved)
                .chain(field[i])
                .chain(stage.target_field[i]),
        )?;
    }
    Ok(())
}

fn evolve(
    out: &mut impl Write,
    name: &str,
    n: u32,
    motion: &str,
    end: f64,
    cap_count: u32,
    audit: bool,
) -> Result<()> {
    let fixture = Fixture::select(name)?;
    let prescribed = Motion::select(motion)?;
    if !end.is_finite() || end <= 0. || end > fixture.end_time() || cap_count == 0 {
        return Err(
            "expected positive end time within the fixture duration and nonzero cap count".into(),
        );
    }
    let cap = end / f64::from(cap_count);
    if cap == 0. {
        return Err("timestep cap underflow".into());
    }
    let mut sim = initialize(fixture, n, prescribed)?;
    let model = fixture.model()?;
    let schema = if audit {
        "openmhd-c03-cartesian-face-audit-v1"
    } else {
        "openmhd-c03-cartesian-evolution-v1"
    };
    writeln!(
        out,
        "{schema} {name} {n} {} {motion} {cap_count}",
        moving_mesh::parallel::team_size()
    )?;
    write!(out, "EVOLUTION")?;
    words(
        out,
        [end, cap, GAMMA, model.field_scale]
            .into_iter()
            .chain(prescribed.parameters())
            .chain(model.mean_field)
            .chain(sim.conservation_scales()),
    )?;
    let mut step = 0;
    while sim.time() < end {
        let start = sim.time();
        let limit = sim.timestep_limit();
        let dt = cap.min(limit).min(end - start);
        let (report, predictor) = sim.step_with_certified_predictor(dt, PATH_IMAGE_BUDGET)?;
        step += 1;
        for (label, stage, cells, field) in [
            (
                "predictor",
                &report.predictor,
                predictor.cells.as_slice(),
                predictor.field.as_slice(),
            ),
            ("corrector", &report.corrector, sim.cells(), sim.field()),
        ] {
            let totals: [f64; 5] =
                std::array::from_fn(|k| cells.iter().map(|cell| cell.conserved[k]).sum());
            write!(
                out,
                "STAGE {step} {label} {} {} {}",
                stage.solve.iterations,
                stage.auxiliary_intervals,
                stage.exchanges.len()
            )?;
            words(
                out,
                [
                    start,
                    sim.time(),
                    dt,
                    limit,
                    stage.solve.true_residual,
                    stage.max_gcl_residual,
                    stage.max_relative_sweep_correction,
                    stage.min_density,
                    stage.min_pressure,
                ]
                .into_iter()
                .chain(totals)
                .chain(stage.mean_field),
            )?;
            if audit {
                write_stage_audit(out, stage, sim.geometry(), cells, field)?;
            }
        }
    }
    if sim.time().to_bits() != end.to_bits() {
        return Err("C03 did not reach its represented endpoint".into());
    }
    write_endpoint(out, &sim, step)
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (name, side, threads, evolution) =
        match args.as_slice() {
            [name, side, threads] => (name, side, threads, None),
            [command, name, side, threads, motion, end, cap_count]
                if matches!(command.as_str(), "evolve" | "audit") =>
            {
                (name, side, threads, Some((motion, end, cap_count, command == "audit")))
            }
            _ => return Err(
                "expected FIXTURE N THREADS or evolve/audit FIXTURE N THREADS MOTION END_TIME CAP_COUNT"
                    .into(),
            ),
        };
    let n: u32 = side.parse()?;
    if ![8, 16, 32, 64].contains(&n) {
        return Err("select 8, 16, 32 or 64 cells per side".into());
    }
    moving_mesh::parallel::with_threads(threads.parse()?, || -> Result<()> {
        let mut output = io::BufWriter::new(io::stdout().lock());
        if let Some((motion, end, cap_count, audit)) = evolution {
            evolve(
                &mut output,
                name,
                n,
                motion,
                end.parse()?,
                cap_count.parse()?,
                audit,
            )?;
        } else {
            prepare(&mut output, name, n)?;
        }
        output.flush()?;
        Ok(())
    })??;
    Ok(())
}
