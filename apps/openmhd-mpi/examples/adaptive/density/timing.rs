//! Compare fresh solves on the identical first-close transported assignment.
//! Alternate execution order to expose rather than hide timing variability.
use super::{Law, ParticleMesh, Result, Source, fs, masses};
use cosmology::CicWindow;
use std::{hint::black_box, io::Write, time::Instant};

const CALLS: usize = 256;
const PAIRS: usize = 20;

pub(super) fn run(source: &str, dest: &str) -> Result<()> {
    let mesh = ParticleMesh::new(8, 1.)?;
    let law = Law::Band {
        limit: 1,
        paired: true,
    };
    let (begin, gas, dm, pm) = Source::resume(&mesh, law, &fs::read(source)?, false)?;
    if begin != 1 {
        return Err("expected the first mixed close".into());
    }
    let s = gas.synchronized();
    let m = masses(s);
    let mut report = String::new();
    for k in [1, 3] {
        let single = pm.weights(s, &m)?.with_band(k, CicWindow::Compensated)?;
        let paired = pm.weights(s, &m)?.with_interlaced_band(k)?;
        let run = |pair: bool| {
            let map = if pair { &paired } else { &single };
            map.forces(s.geometry(), &m, &dm, 1.)
        };
        let warm = [run(false)?, run(true)?];
        if warm[0] == warm[1] {
            return Err("indistinguishable lattice fields".into());
        }
        for sample in 0..PAIRS {
            for j in 0..2 {
                let pair = (sample + j) % 2 == 1;
                let start = Instant::now();
                for _ in 0..CALLS {
                    black_box(run(black_box(pair))?);
                }
                let ns = start.elapsed().as_nanos();
                if ns == 0 || run(pair)? != warm[usize::from(pair)] {
                    return Err("unrepeatable particle timing".into());
                }
                report.push_str(&format!(
                    "TIME {} {k} {sample} {} {CALLS} {ns}\n",
                    mhd_parallel::team_size(),
                    usize::from(pair)
                ));
            }
        }
    }
    fs::File::create_new(dest)?.write_all(report.as_bytes())?;
    Ok(())
}
