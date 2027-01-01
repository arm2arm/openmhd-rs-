//! Copy alongside cosmic-box.rs as refit.rs in an isolated staging tree.
#[allow(dead_code)]
#[path = "cosmic-box.rs"]
mod driver;

use galaxy_sim::{gas::Motion, magnetic::carried::Carried};
use std::fs;
use std::path::PathBuf;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    for name in std::env::args_os().skip(1) {
        let path = PathBuf::from(name);
        let (head, gas, _) = driver::load(&path, Motion::Angled)?;
        let old = Carried::from_bytes(&fs::read(path.with_extension("field"))?, &fs::read(&path)?)?;
        assert_eq!(gas.len(), 32_usize.pow(3));
        assert!(!old.local_curl());
        let mut local = Carried::uniform(&gas, old.mean)?.with_local_curl()?;
        local.potential.clone_from(&old.potential);
        let mass = gas.total().mass;
        let mut rows = vec![Vec::new(); 3];
        let (wide, failed) = old.field(&gas);
        let (near, missed) = local.field(&gas);
        let saved = path.with_file_name(
            path.file_name()
                .unwrap()
                .to_str()
                .unwrap()
                .replace("a-", "b-"),
        );
        let bytes = fs::read(saved)?;
        assert_eq!(bytes.len(), 24 * gas.len());
        let mut residual = 0.0_f64;
        let length = |v: [f64; 3]| v.iter().map(|x| x * x).sum::<f64>().sqrt();
        let unit = old.mean[2];
        for i in 0..gas.len() {
            let delta = std::array::from_fn(|j| {
                let p = 24 * i + 8 * j;
                let b = f64::from_le_bytes(bytes[p..p + 8].try_into().unwrap());
                wide[i][j] / unit - b / 1e-14
            });
            residual = residual.max(length(delta));
            let m = gas.cells[i].mass;
            let density = m / gas.mesh.shapes[i].volume / (mass / 50_f64.powi(3));
            for (k, row) in rows.iter_mut().enumerate() {
                let log = 0.5 * k as f64 - 1.5;
                if (10_f64.powf(log)..10_f64.powf(log + 0.5)).contains(&density) {
                    row.push([m, length(wide[i]) / unit, length(near[i]) / unit]);
                }
            }
        }
        for (k, row) in rows.iter_mut().enumerate() {
            if row.is_empty() {
                continue;
            }
            let mut median = |index: usize| {
                row.sort_by(|x, y| x[index].total_cmp(&y[index]));
                let half = 0.5 * row.iter().map(|r| r[0]).sum::<f64>();
                let mut sum = 0.0;
                row.iter()
                    .find(|r| {
                        sum += r[0];
                        sum >= half
                    })
                    .unwrap()[index]
            };
            let (wide, local) = (median(1), median(2));
            println!(
                "{}\t{k}\t{}\t{wide}\t{local}\t{residual}\t{failed}\t{missed}",
                head[0],
                row.len()
            );
        }
    }
    Ok(())
}
