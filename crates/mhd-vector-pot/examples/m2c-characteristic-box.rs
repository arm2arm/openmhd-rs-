//! Staged spline transport with a cellwise cubic shared-face curl.
#[path = "support/field_metrics.rs"]
mod field_metrics;

use mhd_io::{Decoder, Encoder};
use mhd_vector_pot::{
    moving3::{Result, characteristic::CharacteristicEvolution3, kinematic::PrescribedFlow3},
    operators3::{CUBIC_SAMPLES, CubicFaceCurl3, independent_divergence},
};
use moving_mesh::{
    parallel,
    three_d::{Boundary3, Domain3, Vec3, fit::FitOrder3},
};
use std::{
    fs,
    io::{self, BufRead, Write},
    path::Path,
};

struct Frame {
    n: usize,
    curl: CubicFaceCurl3,
    mean: Vec3,
    values: Vec<Vec3>,
}

fn read_frame(r: &mut Decoder<'_>, tag: &[u8; 8], times: [f64; 2]) -> Result<Frame> {
    if r.take(8)? != tag || r.floats::<2>()? != times {
        return Err("wrong characteristic epoch schema or time binding".into());
    }
    let n = r.usize()?;
    if ![8, 16, 32].contains(&n) {
        return Err("unsupported characteristic box resolution".into());
    }
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let field = field_metrics::read(r, n.pow(3), domain)?;
    if field
        .covariance
        .iter()
        .flatten()
        .flatten()
        .any(|v| !v.is_finite())
    {
        return Err("nonfinite shared-face covariance in characteristic frame".into());
    }
    let mut donors = vec![[0; CUBIC_SAMPLES]; field.mesh.cells().len()];
    for owner in donors.iter_mut().flatten() {
        *owner = r.usize()?;
    }
    let mut fans = Vec::with_capacity(field.mesh.faces().len());
    for _ in field.mesh.faces() {
        let count = r.count(3 * std::mem::size_of::<f64>())?;
        if !(3..=128).contains(&count) {
            return Err("unsupported characteristic polygon size".into());
        }
        fans.push(
            (0..count)
                .map(|_| r.floats())
                .collect::<std::result::Result<Vec<Vec3>, _>>()?,
        );
    }
    let curl = CubicFaceCurl3::from_unit_box(field.mesh, n, donors, fans)?;
    Ok(Frame {
        n,
        curl,
        mean: field.mean,
        values: field.values,
    })
}

struct Diagnostic {
    initial_b: Vec<Vec3>,
    shift: Vec3,
    min_dt: f64,
    max_dt: f64,
    max_mean_error: f64,
}

impl Diagnostic {
    fn finish(
        &self,
        curl: &CubicFaceCurl3,
        state: &CharacteristicEvolution3,
        output: &Path,
    ) -> Result<()> {
        let mesh = curl.mesh();
        let stage = state.stage();
        let linear = parallel::map(mesh.cells().len(), |i| mesh.fit(i, FitOrder3::Linear))
            .into_iter()
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let div = independent_divergence(mesh, &stage.magnetic, &linear)?;
        let mut out = Encoder::new();
        out.string("openmhd-f02-characteristic-cellwise-v1");
        out.usize(mesh.cells().len());
        out.usize(state.steps());
        out.floats(&[stage.time, self.min_dt, self.max_dt, self.max_mean_error]);
        out.floats(&stage.gauge_offset);
        for (i, c) in mesh.cells().iter().enumerate() {
            out.floats(&std::array::from_fn::<_, 3, _>(|j| {
                c.centroid[j] + self.shift[j]
            }));
            out.float(c.volume);
            out.floats(&stage.potential[i]);
            out.floats(&self.initial_b[i]);
            out.floats(&stage.magnetic[i]);
            out.floats(&[div.cell_ls[i], div.face_mean[i], div.face_limited[i]]);
        }
        let mut file = fs::File::create_new(output)?;
        file.write_all(&out.finish())?;
        file.sync_all()?;
        Ok(())
    }
}

fn run(initial: &Path, output: &Path) -> Result<()> {
    let bytes = fs::read(initial)?;
    let mut r = Decoder::new(&bytes);
    let frame = read_frame(&mut r, b"M2CSCIN1", [0., 0.])?;
    let flow = PrescribedFlow3 {
        velocity: r.floats()?,
        reference_velocity: r.floats()?,
        mean_field: frame.mean,
    };
    r.finish()?;
    let mut curl = frame.curl;
    let n = frame.n;
    let mut state = CharacteristicEvolution3::new(n, &curl, flow, frame.values)?;
    let mut diagnostic = Diagnostic {
        initial_b: state.stage().magnetic.clone(),
        shift: [0.; 3],
        min_dt: f64::INFINITY,
        max_dt: 0.,
        max_mean_error: state.stage().mean_error,
    };
    let (iterations, residual) = state.fit_report();
    println!(
        "ready {iterations} {residual:.17e} {:.17e}",
        diagnostic.max_mean_error
    );
    io::stdout().flush()?;
    for line in io::stdin().lock().lines() {
        let line = line?;
        let words: Vec<_> = line.split_whitespace().collect();
        let from = state.stage().time;
        match words.as_slice() {
            ["reuse", target, x, y, z] => {
                let shift = [x.parse()?, y.parse()?, z.parse()?];
                state.advance(&curl, from, target.parse()?, shift)?;
                diagnostic.shift = shift;
            }
            ["end", target] => {
                let time: f64 = target.parse()?;
                let bytes = fs::read(initial.with_file_name("epoch.bin"))?;
                let mut r = Decoder::new(&bytes);
                let next = read_frame(&mut r, b"M2CSCEN1", [from, time])?;
                r.finish()?;
                if next.n != n || next.mean != flow.mean_field {
                    return Err(
                        "characteristic epoch changed the resolution or harmonic field".into(),
                    );
                }
                state.advance(&next.curl, from, time, [0.; 3])?;
                curl = next.curl;
                diagnostic.shift = [0.; 3];
            }
            ["finish", target] if state.steps() > 0 && target.parse::<f64>()? == from => {
                diagnostic.finish(&curl, &state, output)?;
                println!("finished {} {:.17e}", state.steps(), from);
                return Ok(());
            }
            _ => return Err("unknown or incompatible characteristic command".into()),
        }
        let actual = state.stage();
        let dt = actual.time - from;
        diagnostic.min_dt = diagnostic.min_dt.min(dt);
        diagnostic.max_dt = diagnostic.max_dt.max(dt);
        diagnostic.max_mean_error = diagnostic.max_mean_error.max(actual.mean_error);
        println!("at {:.17e} {:.17e}", actual.time, actual.mean_error);
        io::stdout().flush()?;
    }
    Err("missing characteristic finish".into())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().collect();
    let [initial, output, threads] = &args[1..] else {
        return Err("expected characteristic initial.bin output.bin threads".into());
    };
    parallel::with_threads(threads.parse()?, || {
        run(Path::new(initial), Path::new(output))
    })?
}
