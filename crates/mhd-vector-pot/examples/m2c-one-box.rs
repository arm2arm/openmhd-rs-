//! Evolve prescribed-flow centroid potentials through t=1 on periodic cells.
//! A steady command advances in a rigid chart. An end command consumes the
//! next actual geometry and centroid velocities from epoch.bin.
#[path = "support/field_metrics.rs"]
mod field_metrics;
use field_metrics::MetricField3;
use mhd_io::{Decoder, Encoder};
use mhd_vector_pot::{
    moving3::{
        Result,
        kinematic::{KinematicDonor3, KinematicStage3, KinematicStep3, PrescribedFlow3},
    },
    operators3::{SharedFaceCurl3, independent_divergence},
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

fn domain() -> Domain3 {
    Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    }
}

fn header(r: &mut Decoder<'_>, tag: &[u8; 8]) -> Result<usize> {
    if r.take(8)? != tag {
        return Err("unexpected one-box input schema".into());
    }
    let n = r.usize()?;
    if !(1..=32usize.pow(3)).contains(&n) {
        return Err("one-box cell count".into());
    }
    Ok(n)
}

fn stage(field: MetricField3, velocity: &[Vec3], flow: PrescribedFlow3) -> Result<KinematicStage3> {
    if field.mean != flow.mean_field || field.mesh.cells().len() != velocity.len() {
        return Err("inconsistent one-box epoch".into());
    }
    let rates: Vec<_> = field
        .mesh
        .cells()
        .iter()
        .zip(velocity)
        .map(|(c, &w)| (c.id, w))
        .collect();
    let curl = SharedFaceCurl3::from_metrics(field.mesh, field.covariance)?;
    KinematicStage3::from_curl(curl, &rates, flow)
}

fn mean_error(epoch: &KinematicStage3, field: &[Vec3], mean: Vec3) -> Result<f64> {
    let volume: f64 = epoch.mesh().cells().iter().map(|c| c.volume).sum();
    let mut sum = [0.; 3];
    for (c, b) in epoch.mesh().cells().iter().zip(field) {
        for i in 0..3 {
            sum[i] += c.volume * b[i];
        }
    }
    if !volume.is_finite() || (volume - 1.).abs() > 1e-10 || !sum.into_iter().all(f64::is_finite) {
        return Err("invalid unit-box magnetic volume integral".into());
    }
    Ok(sum
        .into_iter()
        .zip(mean)
        .map(|(s, b)| (s / volume - b).abs())
        .fold(0., f64::max))
}

struct Evolution {
    flow: PrescribedFlow3,
    a: Vec<Vec3>,
    b: Vec<Vec3>,
    initial_b: Vec<Vec3>,
    offset: Vec3,
    max_mean_error: f64,
    steps: usize,
    time: f64,
    min_dt: f64,
    max_dt: f64,
}

impl Evolution {
    fn accept(&mut self, end: &KinematicStage3, target: f64, step: KinematicStep3) -> Result<()> {
        let predictor = end.magnetic(&step.predictor)?;
        let b = end.magnetic(&step.potential)?;
        self.max_mean_error = self
            .max_mean_error
            .max(mean_error(end, &predictor, self.flow.mean_field)?)
            .max(mean_error(end, &b, self.flow.mean_field)?);
        self.b = b;
        self.a = step.potential;
        for (k, g) in self.offset.iter_mut().zip(step.gauge_increment) {
            *k += g;
        }
        let dt = target - self.time;
        self.time = target;
        self.steps += 1;
        self.min_dt = self.min_dt.min(dt);
        self.max_dt = self.max_dt.max(dt);
        Ok(())
    }

    fn finish(
        &self,
        epoch: &KinematicStage3,
        chart_shift: Vec3,
        output: &Path,
        donor: KinematicDonor3,
    ) -> Result<()> {
        if self.time != 1. || self.steps == 0 || !self.offset.into_iter().all(f64::is_finite) {
            return Err("incomplete one-box crossing".into());
        }
        let mesh = epoch.mesh();
        let linear = parallel::map(self.b.len(), |i| mesh.fit(i, FitOrder3::Linear))
            .into_iter()
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let div = independent_divergence(mesh, &self.b, &linear)?;
        let mut out = Encoder::new();
        out.string(match donor {
            KinematicDonor3::WideQuadratic => "openmhd-f01-heun-v1",
            KinematicDonor3::CompactCurvatureCorrected => "openmhd-f01-compact-donor-v1",
            KinematicDonor3::QuadraticFace => "openmhd-f01-quadratic-face-v1",
            KinematicDonor3::CompactUpwindPoint => "openmhd-f01-compact-upwind-point-v1",
            KinematicDonor3::BlendedUpwindPoint => "openmhd-f01-blended-upwind-point-v1",
            KinematicDonor3::LowDissipationPoint => "openmhd-f01-low-dissipation-point-v1",
        });
        out.usize(self.b.len());
        out.usize(self.steps);
        out.floats(&[self.time, self.min_dt, self.max_dt, self.max_mean_error]);
        out.floats(&self.offset);
        for (i, c) in mesh.cells().iter().enumerate() {
            out.floats(&std::array::from_fn::<_, 3, _>(|j| {
                c.centroid[j] + chart_shift[j]
            }));
            out.float(c.volume);
            out.floats(&self.a[i]);
            out.floats(&self.initial_b[i]);
            out.floats(&self.b[i]);
            out.floats(&[div.cell_ls[i], div.face_mean[i], div.face_limited[i]]);
        }
        let mut file = fs::File::create_new(output)?;
        file.write_all(&out.finish())?;
        file.sync_all()?;
        Ok(())
    }
}

fn run(initial: &Path, output: &Path, donor: KinematicDonor3) -> Result<()> {
    let bytes = fs::read(initial)?;
    let mut r = Decoder::new(&bytes);
    let n = header(&mut r, b"M2CFADV1")?;
    let mut field = field_metrics::read(&mut r, n, domain())?;
    let flow = PrescribedFlow3 {
        velocity: r.floats()?,
        reference_velocity: r.floats()?,
        mean_field: field.mean,
    };
    let velocity = (0..n)
        .map(|_| r.floats())
        .collect::<std::result::Result<Vec<Vec3>, _>>()?;
    r.finish()?;
    let rigid = velocity.iter().all(|v| *v == velocity[0]);
    let a = std::mem::take(&mut field.values);
    let mut epoch = stage(field, &velocity, flow)?.with_donor(donor);
    let initial_b = epoch.magnetic(&a)?;
    let max_mean_error = mean_error(&epoch, &initial_b, flow.mean_field)?;
    let mut evolution = Evolution {
        flow,
        a,
        b: initial_b.clone(),
        initial_b,
        offset: [0.; 3],
        max_mean_error,
        steps: 0,
        time: 0.,
        min_dt: f64::INFINITY,
        max_dt: 0.,
    };
    let mut chart_shift = [0.; 3];
    println!("ready {:.17e}", epoch.timestep_limit());
    io::stdout().flush()?;
    for line in io::stdin().lock().lines() {
        let line = line?;
        let words: Vec<_> = line.split_whitespace().collect();
        match words.as_slice() {
            ["rate"] if evolution.steps == 0 => {
                let rate = epoch.potential_rate(&evolution.a)?;
                let mut out = Encoder::new();
                out.string("openmhd-f01-point-rate-v1");
                out.usize(n);
                for (cell, value) in epoch.mesh().cells().iter().zip(rate) {
                    out.floats(&cell.centroid);
                    out.float(cell.volume);
                    out.floats(&value);
                }
                let mut file = fs::File::create_new(output)?;
                file.write_all(&out.finish())?;
                file.sync_all()?;
                println!("rated {n}");
                return Ok(());
            }
            ["steady"] if rigid && evolution.time == 0. => {
                let count = (1. / (0.95 * epoch.timestep_limit())).ceil().max(1.);
                if count > 1_000_000. {
                    return Err("steady trajectory exceeds the declared step budget".into());
                }
                let steps = count as usize;
                for i in 1..=steps {
                    let target = i as f64 / steps as f64;
                    let step = epoch.heun_step(&epoch, &evolution.a, target - evolution.time)?;
                    evolution.accept(&epoch, target, step)?;
                }
                chart_shift = velocity[0];
            }
            ["end", t] => {
                let target: f64 = t.parse()?;
                if !target.is_finite() || target <= evolution.time || target > 1. {
                    return Err("invalid requested endpoint time".into());
                }
                let bytes = fs::read(initial.with_file_name("epoch.bin"))?;
                let mut r = Decoder::new(&bytes);
                if header(&mut r, b"M2CFEND1")? != n {
                    return Err("owner inventory changed".into());
                }
                let mut field = field_metrics::read(&mut r, n, domain())?;
                r.finish()?;
                let rates = std::mem::take(&mut field.values);
                let next = stage(field, &rates, flow)?.with_donor(donor);
                let bound = epoch.timestep_limit().min(next.timestep_limit());
                if target - evolution.time > bound {
                    println!("retry {:.17e} {:.17e}", evolution.time, bound);
                    io::stdout().flush()?;
                    continue;
                }
                let step = epoch.heun_step(&next, &evolution.a, target - evolution.time)?;
                evolution.accept(&next, target, step)?;
                epoch = next;
            }
            ["finish"] => {
                evolution.finish(&epoch, chart_shift, output, donor)?;
                println!("finished {} {:.17e}", evolution.steps, evolution.time);
                return Ok(());
            }
            _ => return Err("unknown or incompatible one-box command".into()),
        }
        println!("at {:.17e} {:.17e}", evolution.time, epoch.timestep_limit());
        io::stdout().flush()?;
    }
    Err("missing finish at the end of the crossing".into())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().collect();
    let (initial, output, threads, donor) = match &args[1..] {
        [i, o, t] => (i, o, t, KinematicDonor3::WideQuadratic),
        [i, o, t, profile] if profile == "compact-curvature-corrected-donor-v1" => {
            (i, o, t, KinematicDonor3::CompactCurvatureCorrected)
        }
        [i, o, t, profile] if profile == "quadratic-face-v1" => {
            (i, o, t, KinematicDonor3::QuadraticFace)
        }
        [i, o, t, profile] if profile == "compact-upwind-point-v1" => {
            (i, o, t, KinematicDonor3::CompactUpwindPoint)
        }
        [i, o, t, profile] if profile == "blended-upwind-point-v1" => {
            (i, o, t, KinematicDonor3::BlendedUpwindPoint)
        }
        [i, o, t, profile] if profile == "low-dissipation-point-v1" => {
            (i, o, t, KinematicDonor3::LowDissipationPoint)
        }
        _ => return Err("expected initial.bin output.bin threads and optional donor".into()),
    };
    parallel::with_threads(threads.parse()?, || {
        run(Path::new(initial), Path::new(output), donor)
    })?
}
