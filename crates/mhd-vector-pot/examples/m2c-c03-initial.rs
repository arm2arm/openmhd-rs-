//! Initialize and evolve the C03 blast, 3D Orszag–Tang and field-advection fixtures.
//! Set OPENMHD_C03_STEP_TIMINGS to a new file to measure accepted steps.
//! Timing records are separate from the scientific stream and checkpoint.
//!
//! Without a profile option the driver keeps its original default operators and
//! output. `--projected-initial-v1` selects the frozen C03 configuration: the
//! compact-cell-averages faces, the mesh-scaled residual correction and the two
//! screened projections of the initial field onto analytic cell averages.
//! `--dual-energy-v1`, after that option, adds the opt-in dual-energy closure
//! `dual-energy-entropy-v1` (docs/DUAL_ENERGY.md) to a single `evolve` run.
use mhd_core::{Conservative, IdealGas, dot};
use mhd_vector_pot::dual_energy::DualEnergy;
use mhd_vector_pot::moving3::{
    CellMaterial3, CellState3, CoupledMethods3, DualStageReport3, FaceReconstruction3,
    InductionCorrection3, Model3, PeriodicMhd3, Result, StageReport3,
};
use mhd_vector_pot::operators3::independent_divergence;
use moving_mesh::three_d::{
    Boundary3, Domain3, FaceKey3, Generator3, Image3, ValidatedGeometry3, Vec3,
    fit::FitOrder3,
    operator_mesh::{CellId, OperatorMesh3},
};
use std::f64::consts::TAU;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::{fs, io::ErrorKind};

#[path = "m2c_c03/advection.rs"]
mod advection;
use advection::{AdvectedField, Targets};
#[path = "m2c_c03/live_blast.rs"]
mod live_blast;
#[path = "m2c_c03/local_steps.rs"]
mod local_steps;

const GAMMA: f64 = 5. / 3.;
const EPSILON: f64 = 0.2;
const PATH_IMAGE_BUDGET: usize = 100_000;
const PROJECTED_OPTION: &str = "--projected-initial-v1";
const DRIFT_OPTION: &str = "--cartesian-drift-hlld-v1";
const CENTERED_OPTION: &str = "--cartesian-centered-hlld-v1";
const SLIP_OPTION: &str = "--cartesian-slip-hlld-v1";
const GUIDE_OPTION: &str = "--cartesian-guide-hlld-v1";
const RESOLVED_OPTION: &str = "--cartesian-resolved-hlld-v1";
const COLD_OPTION: &str = "--cartesian-cold-hlld-v1";
const MASS_FRAME_OPTION: &str = "--cartesian-mass-frame-v1";
const ADAPTIVE_OPTION: &str = "--cartesian-adaptive-hlld-v1";
const HLLD_OPTION: &str = "--hlld-weight-one-v1";
const DUAL_ENERGY_OPTION: &str = "--dual-energy-v1";
const DUAL_ENERGY_SCHEMA: &str = "openmhd-c03-projected-initial-dual-energy-evolution-v1";

#[derive(Clone, Copy, PartialEq, Eq)]
enum FluxProfile {
    Compact,
    FullHlld,
    Adaptive,
    MassFrame,
    Cold,
    Drift,
    Centered,
    Slip,
    Guide,
    Resolved,
}

impl FluxProfile {
    fn reconstruction(self) -> FaceReconstruction3 {
        match self {
            Self::Compact => FaceReconstruction3::CompactCellAverages,
            Self::FullHlld => FaceReconstruction3::CompactCellAveragesHlld,
            Self::Drift => FaceReconstruction3::CartesianDriftHlld,
            Self::Centered => FaceReconstruction3::CartesianCenteredHlld,
            Self::Slip => FaceReconstruction3::CartesianSlipHlld,
            Self::Guide => FaceReconstruction3::CartesianGuideHlld,
            Self::Resolved => FaceReconstruction3::CartesianResolvedHlld,
            Self::Cold => FaceReconstruction3::CartesianColdHlld,
            Self::Adaptive | Self::MassFrame => FaceReconstruction3::CartesianAdaptiveHlld,
        }
    }

    /// The initial momentum divided by the total mass in the evolved
    /// chart. The periodic vortex has zero mean by sine orthogonality.
    fn reference(self, fixture: Fixture, shift: Vec3) -> Vec3 {
        if !matches!(
            self,
            Self::MassFrame
                | Self::Cold
                | Self::Resolved
                | Self::Guide
                | Self::Slip
                | Self::Centered
                | Self::Drift
        ) {
            return shift;
        }
        let mean = match fixture {
            Fixture::Advection(_) => advection::FLOW,
            Fixture::Blast | Fixture::Vortex => [0.; 3],
        };
        std::array::from_fn(|k| mean[k] + shift[k])
    }
}

fn projected_methods(face: FluxProfile) -> CoupledMethods3 {
    CoupledMethods3 {
        face: face.reconstruction(),
        correction: InductionCorrection3::MeshScaledResidual,
        ..CoupledMethods3::default()
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Fixture {
    Blast,
    Vortex,
    Advection(AdvectedField),
}

#[derive(Clone, Copy, PartialEq)]
enum Motion {
    Fixed,
    Rigid,
    Separable,
    /// The registered rigid translation evolved in the mesh rest frame.
    RigidRest,
    /// Joint fluid, generator and reference-frame boosts of the fixed case.
    Boost1,
    Boost2,
}

/// Operator profile: the original default operators, or the frozen C03 profile.
#[derive(Clone, Copy, PartialEq)]
enum Profile {
    Default,
    ProjectedInitial,
}

impl Motion {
    fn select(name: &str, profile: Profile) -> Result<Self> {
        match (profile, name) {
            (Profile::Default | Profile::ProjectedInitial, "fixed") => Ok(Self::Fixed),
            (Profile::Default, "rigid") => Ok(Self::Rigid),
            (Profile::Default, "separable") => Ok(Self::Separable),
            (Profile::ProjectedInitial, "rigid-rest") => Ok(Self::RigidRest),
            (Profile::ProjectedInitial, "boost-b1") => Ok(Self::Boost1),
            (Profile::ProjectedInitial, "boost-b2") => Ok(Self::Boost2),
            (Profile::Default, _) => Err("select fixed, rigid or separable mesh motion".into()),
            (Profile::ProjectedInitial, _) => {
                Err("select fixed, rigid-rest, boost-b1 or boost-b2 mesh motion".into())
            }
        }
    }

    /// The registered laboratory-frame generator velocity parameters.
    fn parameters(self) -> Vec3 {
        match self {
            Self::Fixed => [0.; 3],
            Self::Rigid | Self::RigidRest => [0.5, -0.25, 0.125],
            Self::Separable => [0.25, -0.1875, 0.125],
            Self::Boost1 => [2., -1., 0.5],
            Self::Boost2 => [10., 7., -3.],
        }
    }

    /// Velocity added to the fluid, the generators and the reference frame.
    fn frame_shift(self) -> Vec3 {
        match self {
            Self::Fixed | Self::Rigid | Self::Separable => [0.; 3],
            Self::RigidRest => self.parameters().map(|v| -v),
            Self::Boost1 | Self::Boost2 => self.parameters(),
        }
    }

    fn velocity(self, position: Vec3) -> Vec3 {
        let parameters = self.parameters();
        match self {
            Self::Fixed | Self::Rigid | Self::Boost1 | Self::Boost2 => parameters,
            Self::RigidRest => {
                let shift = self.frame_shift();
                std::array::from_fn(|k| parameters[k] + shift[k])
            }
            Self::Separable => {
                std::array::from_fn(|k| parameters[k] * (0.25 - (position[k] - 0.5).abs()))
            }
        }
    }
}

/// Galilean transformation of conserved integrals by a frame velocity.
fn shift_frame(q: Conservative, shift: Vec3) -> Conservative {
    if shift == [0.; 3] {
        return q;
    }
    let momentum = [q[1], q[2], q[3]];
    [
        q[0],
        momentum[0] + q[0] * shift[0],
        momentum[1] + q[0] * shift[1],
        momentum[2] + q[0] * shift[2],
        q[4] + dot(shift, momentum) + 0.5 * q[0] * dot(shift, shift),
    ]
}

impl Fixture {
    fn select(name: &str, profile: Profile) -> Result<Self> {
        match (profile, name) {
            (_, "periodic-blast-v1") => Ok(Self::Blast),
            (_, "periodic-orszag-tang-v1") => Ok(Self::Vortex),
            (Profile::ProjectedInitial, _) => AdvectedField::select(name).map(Self::Advection),
            _ => Err("expected periodic-blast-v1 or periodic-orszag-tang-v1".into()),
        }
    }

    fn end_time(self) -> f64 {
        match self {
            Self::Blast => 0.02,
            Self::Vortex | Self::Advection(_) => 1.,
        }
    }

    fn model(self) -> Result<Model3> {
        let oblique = 10. / 2_f64.sqrt();
        let (mean_field, field_scale) = match self {
            Self::Blast => ([oblique, 0., oblique], 10.),
            Self::Vortex => ([0.; 3], (2. * TAU).sqrt().recip()),
            Self::Advection(_) => ([0.; 3], advection::AMPLITUDE),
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
            Self::Advection(field) => {
                let velocity = advection::FLOW;
                (
                    1.,
                    velocity,
                    1.,
                    dot(velocity, velocity),
                    field.potential(center),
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

impl Fixture {
    /// Analytic cell-average target of the projected initialization.
    fn target_field(
        self,
        center: Vec3,
        width: f64,
        targets: Option<&Targets>,
        id: CellId,
    ) -> Result<Vec3> {
        match self {
            Self::Blast => self.model().map(|model| model.mean_field),
            Self::Vortex => {
                let scale = (2. * TAU).sqrt().recip();
                Ok([
                    -(TAU * center[1]).sin() * sinc(0.5 * TAU * width) * scale,
                    (2. * TAU * center[0]).sin() * sinc(TAU * width) * scale,
                    0.,
                ])
            }
            Self::Advection(field) => targets
                .filter(|t| t.field == field)
                .ok_or("field advection requires its own F02 target file")?
                .get(id),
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

fn cartesian_sites(n: u32) -> Result<Vec<Generator3>> {
    let width = f64::from(n).recip();
    (0..n.pow(3))
        .map(|i| {
            let entity = format!("{:016x}{i:016x}", 303_u64).parse()?;
            Ok(Generator3 {
                id: CellId::new(entity),
                position: [i % n, (i / n) % n, i / (n * n)].map(|j| (f64::from(j) + 0.5) * width),
                winding: Image3::ZERO,
            })
        })
        .collect()
}

const DOMAIN: Domain3 = Domain3 {
    anchor: [0.; 3],
    width: [1.; 3],
    boundary: Boundary3::Periodic,
};

/// Initialize with the selected operator profile and frame.
fn initialize_case(
    fixture: Fixture,
    n: u32,
    motion: Motion,
    profile: Profile,
    targets: Option<&Targets>,
    face: FluxProfile,
) -> Result<PeriodicMhd3> {
    match profile {
        Profile::Default => initialize(fixture, n, motion),
        Profile::ProjectedInitial => initialize_projected(fixture, n, motion, targets, face),
    }
}

/// The frozen C03 initialization: registered gas integrals in the selected
/// frame, `V |B_target|^2 / 2` added to the energy, the registered potential as
/// seed and two screened projections onto the analytic cell-average target.
fn initialize_projected(
    fixture: Fixture,
    n: u32,
    motion: Motion,
    targets: Option<&Targets>,
    face: FluxProfile,
) -> Result<PeriodicMhd3> {
    if let Some(targets) = targets {
        let field = match fixture {
            Fixture::Advection(field) => Some(field),
            Fixture::Blast | Fixture::Vortex => None,
        };
        targets.check(field, n)?;
    }
    let width = f64::from(n).recip();
    let sites = cartesian_sites(n)?;
    let shift = motion.frame_shift();
    let mesh_velocity = sites
        .iter()
        .map(|g| (g.id, motion.velocity(g.position)))
        .collect();
    let mut model = fixture.model()?;
    model.reference_velocity = face.reference(fixture, shift);
    PeriodicMhd3::from_conserved_integrals_with_projected_field(
        DOMAIN,
        &sites,
        mesh_velocity,
        model,
        projected_methods(face),
        |g, owner| {
            let cell = g.cell(owner)?;
            if cell.volume != width.powi(3) || cell.centroid_offset != [0.; 3] {
                return Err("C03 seed requires the registered Cartesian cells".into());
            }
            let center = cell.generator.position;
            let material = fixture.material(center, width, cell.volume);
            let target = fixture.target_field(center, width, targets, cell.generator.id)?;
            let mut conserved = shift_frame(material.gas_conserved, shift);
            conserved[4] += 0.5 * cell.volume * dot(target, target);
            Ok((
                CellState3 {
                    conserved,
                    potential: material.potential,
                    phi: material.phi,
                },
                target,
            ))
        },
    )
}

fn initialize(fixture: Fixture, n: u32, motion: Motion) -> Result<PeriodicMhd3> {
    let width = f64::from(n).recip();
    let domain = DOMAIN;
    let sites = cartesian_sites(n)?;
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
    let fixture = Fixture::select(name, Profile::Default)?;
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
    write_initial_cells(out, &sim, count)
}

/// Export the projected initial state in the original cell grammar, preceded
/// by the frame. Fixed blast cells must equal the default export byte for byte.
fn prepare_projected(
    out: &mut impl Write,
    name: &str,
    n: u32,
    motion_name: &str,
    targets: Option<&Targets>,
) -> Result<()> {
    let fixture = Fixture::select(name, Profile::ProjectedInitial)?;
    let motion = Motion::select(motion_name, Profile::ProjectedInitial)?;
    let model = fixture.model()?;
    let count = n.pow(3);
    let sim = initialize_projected(fixture, n, motion, targets, FluxProfile::Compact)?;
    writeln!(
        out,
        "openmhd-c03-projected-initial-v1 {name} {n} {} {motion_name} {count} {}",
        moving_mesh::parallel::team_size(),
        Targets::label(targets)
    )?;
    write!(out, "MODEL")?;
    words(
        out,
        [GAMMA, fixture.end_time(), model.field_scale]
            .into_iter()
            .chain(model.mean_field),
    )?;
    write!(out, "FRAME")?;
    words(
        out,
        motion.parameters().into_iter().chain(motion.frame_shift()),
    )?;
    write_initial_cells(out, &sim, count)
}

fn write_initial_cells(out: &mut impl Write, sim: &PeriodicMhd3, count: u32) -> Result<()> {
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

/// Opt-in, output-only watch (`--watch COUNT FIRST IDS`): after accepted step
/// FIRST, every stage writes the COUNT lowest-pressure cells, the COUNT cells
/// whose pressure fell most (relative to the last accepted step), any listed
/// cells (comma-separated IDs, or `-`) and the face neighbours of all of them.
/// It only reads the stage results, so the trace, the checkpoint and its
/// identity are those of the same command without the option.
struct Watch {
    count: usize,
    first: usize,
    ids: Vec<CellId>,
}

impl Watch {
    fn parse(count: &str, first: &str, ids: &str) -> Result<Self> {
        let ids = if ids == "-" {
            Vec::new()
        } else {
            ids.split(',')
                .map(|text| Ok(CellId::new(text.parse()?)))
                .collect::<Result<_>>()?
        };
        Ok(Self {
            count: count.parse()?,
            first: first.parse()?,
            ids,
        })
    }
}

/// Density, velocity, total, kinetic and curl-field magnetic energy densities
/// and the pressure they leave, with the expression of `IdealGas::recover`.
fn gas_split(volume: f64, conserved: Conservative, b: Vec3) -> [f64; 8] {
    let u = conserved.map(|x| x / volume);
    let velocity = [u[1] / u[0], u[2] / u[0], u[3] / u[0]];
    let kinetic = 0.5 * (u[0] * dot(velocity, velocity));
    let magnetic = 0.5 * dot(b, b);
    let pressure = (GAMMA - 1.0) * (u[4] - 0.5 * (u[0] * dot(velocity, velocity) + dot(b, b)));
    [
        u[0],
        velocity[0],
        velocity[1],
        velocity[2],
        u[4],
        kinetic,
        magnetic,
        pressure,
    ]
}

fn watch_pressures(
    geometry: &ValidatedGeometry3,
    cells: &[CellState3],
    field: &[Vec3],
) -> Vec<f64> {
    geometry
        .cells()
        .iter()
        .zip(cells)
        .zip(field)
        .map(|((c, s), &b)| gas_split(c.volume, s.conserved, b)[7])
        .collect()
}

fn watch_index(geometry: &ValidatedGeometry3, id: CellId) -> Result<usize> {
    geometry
        .cells()
        .binary_search_by_key(&id, |c| c.generator.id)
        .map_err(|_| "watched cell is not in the geometry".into())
}

#[allow(clippy::too_many_arguments)]
fn write_watch(
    out: &mut impl Write,
    watch: &Watch,
    step: usize,
    label: &str,
    stage: &StageReport3,
    geometry: &ValidatedGeometry3,
    cells: &[CellState3],
    field: &[Vec3],
    pressures: &[f64],
    previous: &[f64],
) -> Result<()> {
    let mut order: Vec<usize> = (0..pressures.len()).collect();
    let mut roles = std::collections::BTreeMap::<usize, String>::new();
    order.sort_by(|&a, &b| pressures[a].total_cmp(&pressures[b]).then(a.cmp(&b)));
    for (rank, &i) in order.iter().take(watch.count).enumerate() {
        roles.entry(i).or_insert_with(|| format!("low{rank}"));
    }
    let fall = |i: usize| (previous[i] - pressures[i]) / previous[i];
    order.sort_by(|&a, &b| fall(b).total_cmp(&fall(a)).then(a.cmp(&b)));
    for (rank, &i) in order.iter().take(watch.count).enumerate() {
        roles.entry(i).or_insert_with(|| format!("drop{rank}"));
    }
    for &id in &watch.ids {
        roles
            .entry(watch_index(geometry, id)?)
            .or_insert_with(|| "listed".into());
    }
    let centres: Vec<usize> = roles.keys().copied().collect();
    for &i in &centres {
        for face in geometry.oriented_faces(geometry.cell_ref(i)?)? {
            let (peer, _) = face
                .incidence
                .neighbour
                .ok_or("wall face in periodic C03")?;
            roles
                .entry(watch_index(geometry, peer)?)
                .or_insert_with(|| "nb".into());
        }
    }
    write!(out, "WATCH_STAGE {step} {label} {}", roles.len())?;
    // The minimum over all cells, folded as in the stage report.
    words(
        out,
        [pressures.iter().copied().fold(f64::INFINITY, f64::min)],
    )?;
    for (&i, role) in &roles {
        let c = &geometry.cells()[i];
        let id = c.generator.id.entity();
        let [ix, iy, iz] = c.generator.winding.0;
        let s = cells[i];
        write!(out, "WATCH_CELL {step} {label} {role} {id} {ix} {iy} {iz}")?;
        words(
            out,
            c.generator
                .position
                .into_iter()
                .chain([c.volume])
                .chain(s.conserved)
                .chain(s.potential)
                .chain([s.phi])
                .chain(field[i])
                .chain(stage.target_field[i])
                .chain(stage.magnetic_transfers[i])
                .chain(gas_split(c.volume, s.conserved, field[i]))
                .chain([previous[i]]),
        )?;
        if role == "nb" {
            continue;
        }
        for face in geometry.oriented_faces(geometry.cell_ref(i)?)? {
            let (peer, image) = face
                .incidence
                .neighbour
                .ok_or("wall face in periodic C03")?;
            let [jx, jy, jz] = image.0;
            let exchange = stage
                .exchanges
                .get(&face.shared.key)
                .copied()
                .unwrap_or([f64::NAN; 8]);
            write!(
                out,
                "WATCH_FACE {step} {label} {id} {} {} {} {jx} {jy} {jz}",
                face.handle.index(),
                face.incidence.sign,
                peer.entity()
            )?;
            words(
                out,
                [face.shared.area]
                    .into_iter()
                    .chain(face.outward_normal())
                    .chain(face.centroid_offset())
                    .chain(exchange),
            )?;
        }
    }
    Ok(())
}

/// One line per stage of a dual-energy run: the branch counts and the injection.
/// Counts: entropy branch, post-shock flags, pre-shock flags, entropy branch
/// on a pre-shock cell, cold cells, invalid entropies, detected shock faces.
/// Words: injected energy at this stage, cumulative injection before the step,
/// smallest entropy pressure and smallest energy-derived pressure over the
/// entropy-branch cells (infinite when there are none).
fn write_dual_stage(
    out: &mut impl Write,
    step: usize,
    label: &str,
    report: &DualStageReport3,
) -> Result<()> {
    let count = |flags: &[bool]| flags.iter().filter(|&&f| f).count();
    let entropy_pre_shock = report
        .entropy_branch
        .iter()
        .zip(&report.pre_shock)
        .filter(|&(&e, &p)| e && p)
        .count();
    write!(
        out,
        "DUAL {step} {label} {} {} {} {entropy_pre_shock} {} {} {}",
        count(&report.entropy_branch),
        count(&report.shocked),
        count(&report.pre_shock),
        count(&report.cold),
        report.invalid_entropy,
        report.shock_faces
    )?;
    words(
        out,
        [report.injected, report.injected_before]
            .into_iter()
            .chain(report.min_entropy_branch_pressures),
    )?;
    Ok(())
}

/// After the endpoint snapshot: the accepted entropy and the number of accepted
/// corrector stages each cell spent on the entropy branch.
fn write_dual_endpoint(
    out: &mut impl Write,
    sim: &PeriodicMhd3,
    step: usize,
    entropy: &[f64],
    stages: &[u64],
) -> Result<()> {
    write!(out, "DUAL_ENDPOINT {step} {}", entropy.len())?;
    words(out, [sim.injected_energy()])?;
    for (i, cell) in sim.geometry().cells().iter().enumerate() {
        write!(
            out,
            "DUAL_CELL {} {}",
            cell.generator.id.entity(),
            stages[i]
        )?;
        words(out, [entropy[i]])?;
    }
    writeln!(out, "END_DUAL_ENDPOINT {step}")?;
    Ok(())
}

const SEGMENT_CHECKPOINT: &str = "openmhd-c03-cartesian-segment-v1";
const PROJECTED_SEGMENT_CHECKPOINT: &str = "openmhd-c03-projected-initial-segment-v1";

struct EvolutionCase<'a> {
    name: &'a str,
    n: u32,
    motion: &'a str,
    end: f64,
    cap_count: u32,
    audit: bool,
    profile: Profile,
    targets: Option<&'a Targets>,
    /// Output only; not part of the checkpoint identity.
    watch: Option<&'a Watch>,
    /// Opt-in dual-energy closure (single `evolve` runs only).
    dual: bool,
    face: FluxProfile,
}

impl EvolutionCase<'_> {
    fn checkpoint_tag(&self) -> &'static str {
        match self.profile {
            Profile::Default => SEGMENT_CHECKPOINT,
            Profile::ProjectedInitial if self.face == FluxProfile::Drift => {
                "openmhd-c03-projected-initial-cartesian-drift-hlld-segment-v1"
            }
            Profile::ProjectedInitial if self.face == FluxProfile::Centered => {
                "openmhd-c03-projected-initial-cartesian-centered-hlld-segment-v1"
            }
            Profile::ProjectedInitial if self.face == FluxProfile::Slip => {
                "openmhd-c03-projected-initial-cartesian-slip-hlld-segment-v1"
            }
            Profile::ProjectedInitial if self.face == FluxProfile::Guide => {
                "openmhd-c03-projected-initial-cartesian-guide-hlld-segment-v1"
            }
            Profile::ProjectedInitial if self.face == FluxProfile::Resolved => {
                "openmhd-c03-projected-initial-cartesian-resolved-hlld-segment-v1"
            }
            Profile::ProjectedInitial if self.face == FluxProfile::Cold => {
                "openmhd-c03-projected-initial-cartesian-cold-hlld-segment-v1"
            }
            Profile::ProjectedInitial if self.face == FluxProfile::MassFrame => {
                "openmhd-c03-projected-initial-cartesian-mass-frame-segment-v1"
            }
            Profile::ProjectedInitial if self.face == FluxProfile::Adaptive => {
                "openmhd-c03-projected-initial-cartesian-adaptive-hlld-segment-v1"
            }
            Profile::ProjectedInitial if self.face == FluxProfile::FullHlld => {
                "openmhd-c03-projected-initial-hlld-weight-one-segment-v1"
            }
            Profile::ProjectedInitial => PROJECTED_SEGMENT_CHECKPOINT,
        }
    }

    fn checkpoint_identity(&self) -> [u8; 32] {
        let mut key = mhd_io::Encoder::new();
        key.string(self.checkpoint_tag());
        key.string(self.name);
        key.u64(u64::from(self.n));
        key.string(self.motion);
        key.float(self.end);
        key.u64(u64::from(self.cap_count));
        key.boolean(self.audit);
        if self.profile == Profile::ProjectedInitial {
            key.bytes(self.targets.map_or(&[][..], |t| &t.digest[..]));
        }
        mhd_io::digest(&[&key.finish()])
    }

    fn restore(&self, bytes: &[u8]) -> Result<(PeriodicMhd3, usize)> {
        let (sim, metadata) = PeriodicMhd3::from_checkpoint(bytes)?;
        let mut reader = mhd_io::Decoder::new(&metadata);
        if reader.string()? != self.checkpoint_tag()
            || reader.bytes()? != self.checkpoint_identity()
        {
            return Err("checkpoint belongs to a different C03 evolution case".into());
        }
        if self.profile == Profile::ProjectedInitial
            && (sim.face_reconstruction() != self.face.reconstruction()
                || sim.induction_correction() != InductionCorrection3::MeshScaledResidual)
        {
            return Err("checkpoint does not use the projected-initial C03 operators".into());
        }
        let step = reader.usize()?;
        let time = reader.float()?;
        reader.finish()?;
        if step == 0
            || !(0. < time && time < self.end)
            || sim.time().to_bits() != time.to_bits()
            || sim.geometry().cells().len() != usize::try_from(self.n.pow(3))?
        {
            return Err(
                "C03 resume requires an accepted checkpoint before the requested endpoint".into(),
            );
        }
        Ok((sim, step))
    }
}

#[derive(Clone, Copy)]
struct Segment<'a> {
    steps: usize,
    parent: Option<&'a str>,
    output: &'a str,
}

impl<'a> Segment<'a> {
    fn new(steps: &str, parent: Option<&'a str>, output: &'a str) -> Result<Self> {
        let steps = steps.parse()?;
        if steps == 0 {
            return Err("C03 segment needs a positive step count".into());
        }
        Ok(Self {
            steps,
            parent,
            output,
        })
    }

    fn destination(self) -> Result<&'a Path> {
        let path = Path::new(self.output);
        match fs::symlink_metadata(path) {
            Ok(_) => Err("C03 checkpoint destination already exists".into()),
            Err(error) if error.kind() == ErrorKind::NotFound => Ok(path),
            Err(error) => Err(error.into()),
        }
    }
}

fn publish_checkpoint(path: &Path, state: &[u8]) -> Result<()> {
    let mut temporary = path.as_os_str().to_os_string();
    temporary.push(".partial");
    let temporary = PathBuf::from(temporary);
    let mut file = fs::File::create_new(&temporary)?;
    let written = file.write_all(state).and_then(|_| file.sync_all());
    drop(file);
    let published = written.and_then(|_| fs::hard_link(&temporary, path));
    let cleaned = fs::remove_file(&temporary);
    published?;
    cleaned?;
    Ok(())
}

fn checkpoint_digest(bytes: &[u8]) -> String {
    const DIGITS: &[u8; 16] = b"0123456789abcdef";
    let mut text = String::with_capacity(64);
    for byte in mhd_io::digest(&[bytes]) {
        text.push(char::from(DIGITS[usize::from(byte >> 4)]));
        text.push(char::from(DIGITS[usize::from(byte & 15)]));
    }
    text
}

fn evolve(
    out: &mut impl Write,
    case: &EvolutionCase<'_>,
    segment: Option<Segment<'_>>,
) -> Result<()> {
    let &EvolutionCase {
        name,
        n,
        motion,
        end,
        cap_count,
        audit,
        profile,
        targets,
        watch,
        dual,
        face,
    } = case;
    if dual && (segment.is_some() || audit || profile != Profile::ProjectedInitial) {
        return Err("--dual-energy-v1 applies to a projected-initial evolve run".into());
    }
    let fixture = Fixture::select(name, profile)?;
    let prescribed = Motion::select(motion, profile)?;
    if matches!(
        face,
        FluxProfile::Adaptive
            | FluxProfile::MassFrame
            | FluxProfile::Cold
            | FluxProfile::Resolved
            | FluxProfile::Guide
            | FluxProfile::Slip
            | FluxProfile::Centered
            | FluxProfile::Drift
    ) && (profile != Profile::ProjectedInitial || dual || audit)
    {
        return Err("Cartesian adaptive HLLD requires projected total-energy evolution".into());
    }
    if face == FluxProfile::FullHlld
        && (profile != Profile::ProjectedInitial
            || dual
            || audit
            || !matches!(fixture, Fixture::Blast | Fixture::Vortex)
            || targets.is_some())
    {
        return Err(
            "--hlld-weight-one-v1 requires projected total-energy blast or vortex evolution".into(),
        );
    }
    if !end.is_finite() || end <= 0. || end > fixture.end_time() || cap_count == 0 {
        return Err(
            "expected positive end time within the fixture duration and nonzero cap count".into(),
        );
    }
    let cap = end / f64::from(cap_count);
    if cap == 0. {
        return Err("timestep cap underflow".into());
    }
    let output = segment.map(Segment::destination).transpose()?;
    let (mut sim, first, parent) = if let Some(path) = segment.and_then(|spec| spec.parent) {
        let bytes = fs::read(path)?;
        let (sim, first) = case.restore(&bytes)?;
        (sim, first, checkpoint_digest(&bytes))
    } else {
        let sim = initialize_case(fixture, n, prescribed, profile, targets, face)?;
        let sim = if dual {
            sim.with_dual_energy(DualEnergy::V1)?
        } else {
            sim
        };
        (sim, 0, String::from("-"))
    };
    if first == 0 {
        let model = fixture.model()?;
        let schema = match (profile, audit) {
            (Profile::Default, true) => "openmhd-c03-cartesian-face-audit-v1",
            (Profile::Default, false) => "openmhd-c03-cartesian-evolution-v1",
            (Profile::ProjectedInitial, true) => "openmhd-c03-projected-initial-face-audit-v1",
            (Profile::ProjectedInitial, false) if face == FluxProfile::Drift => {
                "openmhd-c03-projected-initial-cartesian-drift-hlld-evolution-v1"
            }
            (Profile::ProjectedInitial, false) if face == FluxProfile::Centered => {
                "openmhd-c03-projected-initial-cartesian-centered-hlld-evolution-v1"
            }
            (Profile::ProjectedInitial, false) if face == FluxProfile::Slip => {
                "openmhd-c03-projected-initial-cartesian-slip-hlld-evolution-v1"
            }
            (Profile::ProjectedInitial, false) if face == FluxProfile::Guide => {
                "openmhd-c03-projected-initial-cartesian-guide-hlld-evolution-v1"
            }
            (Profile::ProjectedInitial, false) if face == FluxProfile::Resolved => {
                "openmhd-c03-projected-initial-cartesian-resolved-hlld-evolution-v1"
            }
            (Profile::ProjectedInitial, false) if face == FluxProfile::Cold => {
                "openmhd-c03-projected-initial-cartesian-cold-hlld-evolution-v1"
            }
            (Profile::ProjectedInitial, false) if face == FluxProfile::MassFrame => {
                "openmhd-c03-projected-initial-cartesian-mass-frame-evolution-v1"
            }
            (Profile::ProjectedInitial, false) if face == FluxProfile::Adaptive => {
                "openmhd-c03-projected-initial-cartesian-adaptive-hlld-evolution-v1"
            }
            (Profile::ProjectedInitial, false) if face == FluxProfile::FullHlld => {
                "openmhd-c03-projected-initial-hlld-weight-one-evolution-v1"
            }
            (Profile::ProjectedInitial, false) if dual => DUAL_ENERGY_SCHEMA,
            (Profile::ProjectedInitial, false) => "openmhd-c03-projected-initial-evolution-v1",
        };
        write!(
            out,
            "{schema} {name} {n} {} {motion} {cap_count}",
            moving_mesh::parallel::team_size()
        )?;
        if profile == Profile::ProjectedInitial {
            write!(out, " {}", Targets::label(targets))?;
        }
        writeln!(out)?;
        write!(out, "EVOLUTION")?;
        words(
            out,
            [end, cap, GAMMA, model.field_scale]
                .into_iter()
                .chain(prescribed.parameters())
                .chain(model.mean_field)
                .chain(sim.conservation_scales()),
        )?;
        if let Some(params) = sim.dual_energy() {
            write!(out, "DUAL_ENERGY {}", DualEnergy::NAME)?;
            words(out, [params.cold_fraction, params.shock_mach])?;
        }
    }
    // Accepted corrector stages each cell spent on the entropy branch.
    let mut entropy_stages = vec![0_u64; sim.cells().len()];
    let mut previous =
        watch.map(|w| (w, watch_pressures(sim.geometry(), sim.cells(), sim.field())));
    if let Some(w) = watch {
        let ids: Vec<String> = w.ids.iter().map(|id| id.entity().to_string()).collect();
        let ids = if ids.is_empty() {
            String::from("-")
        } else {
            ids.join(",")
        };
        writeln!(out, "WATCH {} {} {ids}", w.count, w.first)?;
    }
    let mut timings = std::env::var_os("OPENMHD_C03_STEP_TIMINGS")
        .map(|path| -> Result<_> {
            if Some(Path::new(&path)) == output {
                return Err("timings and checkpoint require distinct destinations".into());
            }
            let mut file = io::BufWriter::new(fs::File::create_new(path)?);
            writeln!(file, "step,total_ns,path_ns,mesh_ns,operators_ns,heun_ns,predictor_projection_ns,predictor_rates_ns,corrector_projection_ns,accepted_rates_ns")?;
            Ok(file)
        }).transpose()?;
    let mut step = first;
    let m4_timer = local_steps::profile_timer();
    let steps = segment.map_or(usize::MAX, |spec| spec.steps);
    while sim.time() < end && step - first < steps {
        let start = sim.time();
        let limit = sim.timestep_limit();
        let dt = cap.min(limit).min(end - start);
        let (report, predictor, measurement) = if timings.is_some() {
            let begin = std::time::Instant::now();
            let (report, predictor, phases) =
                sim.step_with_certified_predictor_timed(dt, PATH_IMAGE_BUDGET)?;
            (report, predictor, Some((begin, phases)))
        } else {
            let (report, predictor) = sim.step_with_certified_predictor(dt, PATH_IMAGE_BUDGET)?;
            (report, predictor, None)
        };
        step = step
            .checked_add(1)
            .ok_or("C03 accepted step counter overflow")?;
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
            if let Some(report) = &stage.dual {
                write_dual_stage(out, step, label, report)?;
                if label == "corrector" {
                    for (count, &entropy) in entropy_stages.iter_mut().zip(&report.entropy_branch) {
                        *count += u64::from(entropy);
                    }
                }
            }
            if audit {
                write_stage_audit(out, stage, sim.geometry(), cells, field)?;
            }
            if let Some((w, last)) = previous.as_mut() {
                let pressures = watch_pressures(sim.geometry(), cells, field);
                if step > w.first {
                    write_watch(
                        out,
                        w,
                        step,
                        label,
                        stage,
                        sim.geometry(),
                        cells,
                        field,
                        &pressures,
                        last,
                    )?;
                }
                if label == "corrector" {
                    *last = pressures;
                }
            }
        }
        if let (Some(file), Some((begin, phases))) = (&mut timings, measurement) {
            drop((report, predictor));
            write!(file, "{step}")?;
            for duration in [
                begin.elapsed(),
                phases.path_preparation,
                phases.tessellation,
                phases.geometry_operators,
                phases.heun_advance,
                phases.predictor_projection,
                phases.predictor_rates,
                phases.corrector_projection,
                phases.accepted_rates,
            ] {
                write!(file, ",{}", duration.as_nanos())?;
            }
            writeln!(file)?;
        }
    }
    if let Some(mut file) = timings {
        file.flush()?;
    }
    local_steps::profile_elapsed(m4_timer);
    let finished = sim.time().to_bits() == end.to_bits();
    if finished {
        write_endpoint(out, &sim, step)?;
        if let Some(entropy) = sim.entropy() {
            write_dual_endpoint(out, &sim, step, entropy, &entropy_stages)?;
        }
    } else if output.is_none() || sim.time() >= end {
        return Err("C03 did not reach its represented endpoint".into());
    }
    if let Some(path) = output {
        let mut metadata = mhd_io::Encoder::new();
        metadata.string(case.checkpoint_tag());
        metadata.bytes(&case.checkpoint_identity());
        metadata.usize(step);
        metadata.float(sim.time());
        let state = sim.checkpoint_bytes(&metadata.finish())?;
        out.flush()?;
        publish_checkpoint(path, &state)?;
        writeln!(
            io::stderr().lock(),
            "C03_CHECKPOINT {first} {step} {} {:016x} {} {} {parent}",
            u8::from(finished),
            sim.time().to_bits(),
            state.len(),
            checkpoint_digest(&state)
        )?;
    }
    Ok(())
}

pub fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.first().is_some_and(|arg| arg == "live-blast") {
        return live_blast::dispatch(&args[1..]);
    }
    let profile = if args.first().is_some_and(|arg| arg == PROJECTED_OPTION) {
        Profile::ProjectedInitial
    } else {
        Profile::Default
    };
    let args = &args[usize::from(profile == Profile::ProjectedInitial)..];
    let face = match args.first().map(String::as_str) {
        Some(HLLD_OPTION) => FluxProfile::FullHlld,
        Some(DRIFT_OPTION) => FluxProfile::Drift,
        Some(CENTERED_OPTION) => FluxProfile::Centered,
        Some(SLIP_OPTION) => FluxProfile::Slip,
        Some(GUIDE_OPTION) => FluxProfile::Guide,
        Some(RESOLVED_OPTION) => FluxProfile::Resolved,
        Some(COLD_OPTION) => FluxProfile::Cold,
        Some(MASS_FRAME_OPTION) => FluxProfile::MassFrame,
        Some(ADAPTIVE_OPTION) => FluxProfile::Adaptive,
        _ => FluxProfile::Compact,
    };
    let special = face != FluxProfile::Compact;
    if special && profile != Profile::ProjectedInitial {
        return Err("optional HLLD methods require --projected-initial-v1".into());
    }
    let args = &args[usize::from(special)..];
    let dual = args.first().is_some_and(|arg| arg == DUAL_ENERGY_OPTION);
    if dual && profile != Profile::ProjectedInitial {
        return Err("--dual-energy-v1 requires the projected-initial profile".into());
    }
    let args = &args[usize::from(dual)..];
    let local = args.first().is_some_and(|arg| arg == local_steps::OPTION);
    if local && profile != Profile::ProjectedInitial {
        return Err("--mhd-local-steps-v1 requires --projected-initial-v1".into());
    }
    if local && special && (face != FluxProfile::Drift || dual) {
        return Err("local HLLD runs require Drift without dual energy".into());
    }
    let args = &args[usize::from(local)..];
    let (rule, args) = local_steps::quadrature(args, local && face == FluxProfile::Drift)?;
    let split = args.first().is_some_and(|arg| arg == local_steps::SPLIT);
    if split && (!local || face != FluxProfile::Drift) {
        return Err(
            "--half-box-clocks-v1 requires --cartesian-drift-hlld-v1 --mhd-local-steps-v1".into(),
        );
    }
    let args = &args[usize::from(split)..];
    let (targets, args) = match args {
        [option, path, rest @ ..] if option == "--targets" => {
            if profile != Profile::ProjectedInitial {
                return Err("F02 targets require the projected-initial profile".into());
            }
            (Some(Targets::read(Path::new(path))?), rest)
        }
        _ => (None, args),
    };
    let (watch, args) = match args {
        [option, count, first, ids, rest @ ..] if option == "--watch" => {
            (Some(Watch::parse(count, first, ids)?), rest)
        }
        _ => (None, args),
    };
    if local
        && !args
            .first()
            .is_some_and(|command| matches!(command.as_str(), "evolve" | "segment" | "resume"))
    {
        return Err(
            "--mhd-local-steps-v1 supports evolve, segment and resume on fixed or rigid-rest meshes. Remeshing, refinement and MPI time bins are unsupported".into(),
        );
    }
    if let [command, name, side, threads, motion] = args {
        if command != "initial"
            || profile != Profile::ProjectedInitial
            || watch.is_some()
            || dual
            || special
            || local
        {
            return Err(
                "initial FIXTURE N THREADS MOTION requires the projected-initial profile".into(),
            );
        }
        let n = cartesian_side(side)?;
        return moving_mesh::parallel::with_threads(threads.parse()?, || -> Result<()> {
            let mut output = io::BufWriter::new(io::stdout().lock());
            prepare_projected(&mut output, name, n, motion, targets.as_ref())?;
            output.flush()?;
            Ok(())
        })?;
    }
    let (name, side, threads, evolution, segment) = match args {
        [name, side, threads] if profile == Profile::Default => (name, side, threads, None, None),
        [command, name, side, threads, motion, end, cap]
            if matches!(command.as_str(), "evolve" | "audit") =>
        {
            (name, side, threads, Some((motion, end, cap, command == "audit")), None)
        }
        [command, name, side, threads, motion, end, cap, steps, output]
            if matches!(command.as_str(), "segment" | "audit-segment") =>
        {
            (
                name, side, threads, Some((motion, end, cap, command == "audit-segment")),
                Some(Segment::new(steps, None, output)?),
            )
        }
        [command, name, side, threads, motion, end, cap, steps, parent, output]
            if matches!(command.as_str(), "resume" | "audit-resume") =>
        {
            (
                name, side, threads, Some((motion, end, cap, command == "audit-resume")),
                Some(Segment::new(steps, Some(parent), output)?),
            )
        }
        _ => return Err(
            concat!(
                "expected FIXTURE N THREADS, evolve/audit FIXTURE N THREADS MOTION END_TIME CAP_COUNT, ",
                "segment/audit-segment FIXTURE N THREADS MOTION END_TIME CAP_COUNT STEPS OUTPUT, or ",
                "resume/audit-resume FIXTURE N THREADS MOTION END_TIME CAP_COUNT STEPS PARENT OUTPUT. ",
                "Prefix --projected-initial-v1 [--dual-energy-v1 | --hlld-weight-one-v1 | --cartesian-adaptive-hlld-v1 | --cartesian-mass-frame-v1 | --cartesian-cold-hlld-v1 | --cartesian-resolved-hlld-v1 | --cartesian-guide-hlld-v1 | --cartesian-slip-hlld-v1 | --cartesian-centered-hlld-v1 | --cartesian-drift-hlld-v1] [--mhd-local-steps-v1 [--shared-stages-v1 | --wide-shared-stages-v1] [--half-box-clocks-v1]] [--targets F02_TARGETS]. ",
                "The full HLLD weight is an experimental projected blast/vortex profile. ",
                "(--dual-energy-v1 adds the opt-in dual-energy closure to an evolve run), ",
                "which also takes initial FIXTURE N THREADS MOTION. ",
                "An evolution may also take the output-only --watch COUNT FIRST IDS after those options"
            ).into(),
        ),
    };
    let n = cartesian_side(side)?;
    moving_mesh::parallel::with_threads(threads.parse()?, || -> Result<()> {
        let mut output = io::BufWriter::new(io::stdout().lock());
        if let Some((motion, end, cap_count, audit)) = evolution {
            let case = EvolutionCase {
                name,
                n,
                motion,
                end: end.parse()?,
                cap_count: cap_count.parse()?,
                audit,
                profile,
                targets: targets.as_ref(),
                watch: watch.as_ref(),
                dual,
                face,
            };
            if local {
                local_steps::evolve(&mut output, &case, segment, split, rule)?;
            } else {
                evolve(&mut output, &case, segment)?;
            }
        } else if watch.is_some() || dual {
            return Err("--watch applies to evolve, segment and resume commands".into());
        } else {
            prepare(&mut output, name, n)?;
        }
        output.flush()?;
        Ok(())
    })??;
    Ok(())
}

fn cartesian_side(side: &str) -> Result<u32> {
    let n: u32 = side.parse()?;
    if ![8, 16, 32, 64].contains(&n) {
        return Err("select 8, 16, 32 or 64 cells per side".into());
    }
    Ok(n)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mass_frame_matches_independent_box_integrals_in_each_chart() {
        for fixture in [
            Fixture::Advection(AdvectedField::Sphere),
            Fixture::Advection(AdvectedField::TubeZ),
            Fixture::Vortex,
            Fixture::Blast,
        ] {
            for motion in [
                Motion::Fixed,
                Motion::RigidRest,
                Motion::Boost1,
                Motion::Boost2,
            ] {
                let shift = motion.frame_shift();
                let mut total = [0.; 5];
                for i in 0..512 {
                    let x = [i % 8, i / 8 % 8, i / 64].map(|j| (f64::from(j) + 0.5) / 8.);
                    let q = fixture.material(x, 0.125, 1. / 512.).gas_conserved;
                    for (t, v) in total.iter_mut().zip(shift_frame(q, shift)) {
                        *t += v;
                    }
                }
                let reference = FluxProfile::MassFrame.reference(fixture, shift);
                for k in 0..3 {
                    assert!((reference[k] - total[k + 1] / total[0]).abs() < 3e-13);
                }
                assert_eq!(FluxProfile::Drift.reference(fixture, shift), reference);
                assert_eq!(FluxProfile::Centered.reference(fixture, shift), reference);
                assert_eq!(FluxProfile::Slip.reference(fixture, shift), reference);
                assert_eq!(FluxProfile::Guide.reference(fixture, shift), reference);
                assert_eq!(FluxProfile::Resolved.reference(fixture, shift), reference);
                assert_eq!(FluxProfile::Cold.reference(fixture, shift), reference);
                assert_eq!(FluxProfile::Adaptive.reference(fixture, shift), shift);
            }
        }
    }
}
