//! Prepare the C03 blast and 3D Orszag–Tang initial states on a Cartesian tessellation.
use mhd_core::{IdealGas, dot};
use mhd_vector_pot::moving3::{CellMaterial3, Model3, PeriodicMhd3, Result};
use moving_mesh::three_d::{Boundary3, Domain3, Generator3, Image3, Vec3, operator_mesh::CellId};
use std::f64::consts::TAU;
use std::io::{self, Write};

const GAMMA: f64 = 5. / 3.;
const EPSILON: f64 = 0.2;

#[derive(Clone, Copy)]
enum Fixture {
    Blast,
    Vortex,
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

fn prepare(out: &mut impl Write, name: &str, n: u32) -> Result<()> {
    let fixture = Fixture::select(name)?;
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
    let mesh_velocity = sites.iter().map(|g| (g.id, [0.; 3])).collect();
    let model = fixture.model()?;
    let sim =
        PeriodicMhd3::from_material_integrals(domain, &sites, mesh_velocity, model, |g, owner| {
            let cell = g.cell(owner)?;
            if cell.volume != width.powi(3) || cell.centroid_offset != [0.; 3] {
                return Err("C03 seed requires the registered Cartesian cells".into());
            }
            Ok(fixture.material(cell.generator.position, width, cell.volume))
        })?;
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

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [name, side, threads] = args.as_slice() else {
        return Err("expected C03 fixture name, cells per side and thread count".into());
    };
    let n: u32 = side.parse()?;
    if ![8, 16, 32, 64].contains(&n) {
        return Err("select 8, 16, 32 or 64 cells per side".into());
    }
    moving_mesh::parallel::with_threads(threads.parse()?, || -> Result<()> {
        let mut output = io::BufWriter::new(io::stdout().lock());
        prepare(&mut output, name, n)?;
        output.flush()?;
        Ok(())
    })??;
    Ok(())
}
