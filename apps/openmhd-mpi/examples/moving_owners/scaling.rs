//! Independent, common-time checks for the two-node scaling example.
//! Diagnostics and checkpoint production are outside the advance timer.
use mhd_io::{Encoder, digest};
use mhd_vector_pot::{moving3::Result, operators3::independent_divergence};
use moving_mesh::three_d::{fit::FitOrder3, operator_mesh::OperatorMesh3};
use std::fmt::Write;

pub(super) fn cpu(rank: usize) -> Result<()> {
    let source = std::fs::read_to_string("/proc/cpuinfo")?;
    let model = source
        .lines()
        .filter_map(|line| line.split_once(':'))
        .find_map(|(key, value)| (key.trim() == "model name").then_some(value.trim()))
        .ok_or("no CPU model in /proc/cpuinfo")?;
    eprintln!("CPU {rank} {model}");
    Ok(())
}

pub(super) fn divergence(
    (clock, g, field): (f64, &moving_mesh::three_d::ValidatedGeometry3, &[[f64; 3]]),
    rank: usize,
    step: usize,
    time: f64,
) -> Result<()> {
    if time != clock {
        return Err("diagnostic requested on a stale parent".into());
    }
    let mesh = OperatorMesh3::from_validated(g)?;
    let n = g.cells().len();
    let fits = (0..n)
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let d = independent_divergence(&mesh, field, &fits)?;
    let mut line = format!("DIVB {rank} {step} {time:.17e} {n}");
    let mut bytes = Encoder::new();
    bytes.usize(n);
    for values in [&d.cell_ls, &d.face_mean, &d.face_limited] {
        let mut peak = 0_f64;
        let mut squares = 0.;
        let mut integral = 0.;
        if values.len() != n {
            return Err("missing divergence samples".into());
        }
        for (&value, cell) in values.iter().zip(g.cells()) {
            peak = peak.max(value.abs());
            squares += value * value;
            integral += value * cell.volume;
            bytes.float(value);
        }
        let rms = (squares / n as f64).sqrt();
        if !(rms.is_finite() && integral.is_finite()) {
            return Err("invalid divergence statistics".into());
        }
        write!(&mut line, " {peak:.17e} {rms:.17e} {integral:.17e}")?;
    }
    line.push(' ');
    for byte in digest(&[b"moving-divergence-v1", &bytes.finish()]) {
        write!(&mut line, "{byte:02x}")?;
    }
    eprintln!("{line}");
    Ok(())
}
