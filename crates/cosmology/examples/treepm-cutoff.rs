//! Total TreePM force for several short cutoffs and opening angles against
//! the default cutoff with every node opened.
//! Usage: treepm-cutoff THREADS INPUT.csv BOX_LENGTH MESH_SIDE OMEGA_M H0 G SOFTENING A [WIDTHS THETA]...
#[allow(dead_code, reason = "this example only reads particles")]
mod box_io;
use cosmology::{DistributedTreePm, FlatLambdaCdm, Multipole, ParticleMesh, Vec3};
use mhd_parallel::layout::LocalLayout;
use std::{error::Error, fs, time::Instant};

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (head, cases) = args.split_at_checked(9).ok_or("missing arguments")?;
    let x = |i: usize| head[i].parse::<f64>();
    let a = x(8)?;
    let text = fs::read_to_string(&head[1])?;
    let columns = box_io::columns(text.lines().next(), a)?;
    let particles = text
        .lines()
        .skip(1)
        .map(|r| box_io::parse_row(r, columns, a))
        .collect::<Result<Vec<_>, _>>()?;
    let layout = LocalLayout(head[0].parse()?);
    let background = FlatLambdaCdm::new(x(5)?, x(4)?, x(6)?)?;
    let force = |widths: f64, theta: f64| -> Result<(Vec<Vec3>, u64, f64), Box<dyn Error>> {
        let mesh = ParticleMesh::gaussian_split_tsc(head[3].parse()?, x(2)?, x(7)?)?
            .with_short_cutoff(widths)?
            .with_octree(theta, Multipole::Quadrupole)?;
        let start = Instant::now();
        let s = DistributedTreePm::new(&layout, background, mesh, a, particles.clone())?;
        let seconds = start.elapsed().as_secs_f64();
        Ok((s.forces()?, s.short_forces()?.1[0], seconds))
    };
    let size = |g: Vec3| g.iter().map(|x| x * x).sum::<f64>().sqrt();
    let (reference, pairs, seconds) = force(8., 0.)?;
    let mean = reference.iter().map(|&g| size(g)).sum::<f64>() / reference.len() as f64;
    println!("widths,theta,exact_pairs,seconds,rms_over_mean_force,p50,p99,p999,max");
    println!("8,0,{pairs},{seconds:.3},0,0,0,0,0");
    for case in cases.as_chunks::<2>().0 {
        let (values, pairs, seconds) = force(case[0].parse()?, case[1].parse()?)?;
        let mut square = 0.;
        let mut errors: Vec<_> = values
            .iter()
            .zip(&reference)
            .map(|(&g, &r)| {
                let d = size(std::array::from_fn(|k| g[k] - r[k]));
                square += d * d;
                d / size(r)
            })
            .collect();
        errors.sort_unstable_by(f64::total_cmp);
        let at = |q: f64| errors[((errors.len() - 1) as f64 * q) as usize];
        println!(
            "{},{},{pairs},{seconds:.3},{:.3e},{:.3e},{:.3e},{:.3e},{:.3e}",
            case[0],
            case[1],
            (square / values.len() as f64).sqrt() / mean,
            at(0.5),
            at(0.99),
            at(0.999),
            at(1.)
        );
    }
    Ok(())
}
