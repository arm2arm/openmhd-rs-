//! Independent, initialization-only control on complete periodic cubes.
use mhd_core::cross;
use mhd_vector_pot::{
    benchmarks::oblique3::ObliqueWave3, moving3::Result, operators3::independent_divergence,
};
use moving_mesh::three_d::{
    Generator3, HalfSpaceOracle3, Image3, Vec3,
    fit::{FitOrder3, SampleKey3},
    motion_io,
    operator_mesh::OperatorMesh3,
};
use std::io::{self, Write};

#[derive(Clone, Copy)]
enum LineRule {
    Midpoint,
    Average,
}

impl LineRule {
    fn coupling(self) -> f64 {
        match self {
            Self::Midpoint => 3. / 10.,
            Self::Average => 17. / 206.,
        }
    }

    // Exact moments through degree five. See CARTESIAN_OPENING.md.
    fn rhs(self, left: f64, center: f64, right: f64, next: f64) -> f64 {
        match self {
            Self::Midpoint => 0.75 * (center + right) + (left + next) / 20.,
            Self::Average => (186. * center + 27. * (left + right)) / 206.,
        }
    }

    fn apply(self, n: usize, stride: usize, values: &mut [Vec3]) {
        let a = self.coupling();
        // A = T - a v vᵀ with v=e₀−eₙ₋₁. Removing the corner terms
        // raises the two end diagonals by a. Factor T once per axis.
        let mut diag = vec![1.; n];
        diag[0] += a;
        diag[n - 1] += a;
        for i in 1..n {
            diag[i] -= a * a / diag[i - 1];
        }
        let solve = |line: &mut [f64]| {
            for i in 1..n {
                line[i] -= a * line[i - 1] / diag[i - 1];
            }
            line[n - 1] /= diag[n - 1];
            for i in (0..n - 1).rev() {
                line[i] = (line[i] - a * line[i + 1]) / diag[i];
            }
        };
        let mut z = vec![0.; n];
        z[0] = 1.;
        z[n - 1] = -1.;
        solve(&mut z);
        let factor = a / (1. - a * (z[0] - z[n - 1]));
        let mut line = vec![0.; n];
        for block in values.chunks_exact_mut(n * stride) {
            for lane in 0..stride {
                for component in 0..3 {
                    let get = |j: usize| block[lane + stride * (j % n)][component];
                    for (i, y) in line.iter_mut().enumerate() {
                        *y = self.rhs(get(i + n - 1), get(i), get(i + 1), get(i + 2));
                    }
                    solve(&mut line);
                    let weight = factor * (line[0] - line[n - 1]);
                    for (i, &y) in line.iter().enumerate() {
                        block[lane + i * stride][component] = y + weight * z[i];
                    }
                }
            }
        }
    }
}

fn faces(n: usize, axis: usize, samples: &[Vec3]) -> Vec<Vec3> {
    let mut values = samples.to_vec();
    for (j, stride) in [n * n, n, 1].into_iter().enumerate() {
        let rule = if j == axis {
            LineRule::Midpoint
        } else {
            LineRule::Average
        };
        rule.apply(n, stride, &mut values);
    }
    values
}

/// Each positive face contributes once to both cells. Area / volume = n.
fn curl(n: usize, samples: &[Vec3]) -> Vec<Vec3> {
    assert_eq!(samples.len(), n.pow(3));
    let mut field = vec![[0.; 3]; samples.len()];
    for (axis, stride) in [n * n, n, 1].into_iter().enumerate() {
        let mut normal = [0.; 3];
        normal[axis] = n as f64;
        for (i, face) in faces(n, axis, samples).into_iter().enumerate() {
            let j = if (i / stride) % n == n - 1 {
                i - (n - 1) * stride
            } else {
                i + stride
            };
            for (k, flux) in cross(normal, face).into_iter().enumerate() {
                field[i][k] += flux;
                field[j][k] -= flux;
            }
        }
    }
    field
}

fn lattice(n: usize, i: usize) -> Vec3 {
    [i / (n * n), (i / n) % n, i % n].map(|j| (j as f64 + 0.5) / n as f64)
}

fn run() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [path, side, name, frame] = args.as_slice() else {
        return Err("expected B01 catalog, side, wave, boost index".into());
    };
    let n: usize = side.parse()?;
    let wave = match name.as_str() {
        "standing" => ObliqueWave3::Standing,
        "travelling" => ObliqueWave3::Travelling,
        _ => return Err("unknown wave".into()),
    };
    let boost = match frame.as_str() {
        "0" => [0.; 3],
        "1" => [2., -1., 0.5],
        "2" => [10., 7., -3.],
        _ => return Err("unknown frame".into()),
    };
    let catalog = motion_io::read_catalog(path).map_err(|e| e.to_string())?;
    if !matches!(n, 8 | 16 | 32)
        || catalog.generators.len() != 512
        || catalog
            .generators
            .iter()
            .enumerate()
            .any(|(i, g)| g.position != lattice(8, i) || g.winding != Image3::ZERO)
    {
        return Err("expected regular B01 cubes and a registered refinement".into());
    }
    let sites = if n == 8 {
        catalog.generators
    } else {
        (0..n.pow(3))
            .map(|i| Generator3 {
                id: SampleKey3::from_words(73, i as u64, Image3::ZERO).owner,
                position: lattice(n, i),
                winding: Image3::ZERO,
            })
            .collect()
    };
    let support = HalfSpaceOracle3::try_supported_product(catalog.domain, &sites)?
        .ok_or("missing product")?;
    let g = support.geometry();
    let samples = (0..sites.len())
        .map(|i| {
            let c = &g.cells()[i];
            if c.generator.position != lattice(n, i)
                || c.centroid_offset != [0.; 3]
                || c.volume * n.pow(3) as f64 != 1.
            {
                return Err("required Cartesian cell ordering or volume".into());
            }
            wave.sample_boosted(g, g.cell_ref(i)?, 0., boost)
        })
        .collect::<Result<Vec<_>>>()?;
    let model = wave.model()?;
    let a: Vec<_> = samples.iter().map(|x| x.state.potential).collect();
    let mut field = curl(n, &a);
    for b in &mut field {
        for (v, mean) in b.iter_mut().zip(model.mean_field) {
            *v += mean;
        }
    }
    let mesh = OperatorMesh3::from_validated(g)?;
    let fits = (0..sites.len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let d = independent_divergence(&mesh, &field, &fits)?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    writeln!(out, "cartesian-opening-v1 {n} {name} {frame}")?;
    for (i, s) in samples.iter().enumerate() {
        let cell = &g.cells()[i];
        let q = s.state.conserved;
        let p = model.eos.recover(q.map(|x| x / cell.volume), field[i])?;
        write!(out, "{}", cell.generator.id.entity())?;
        for value in q
            .into_iter()
            .chain(a[i])
            .chain(s.mean_field)
            .chain(field[i])
            .chain([
                p.density,
                p.pressure,
                d.cell_ls[i],
                d.face_mean[i],
                d.face_limited[i],
            ])
        {
            write!(out, " {:016x}", value.to_bits())?;
        }
        writeln!(out)?;
    }
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    moving_mesh::parallel::with_threads(1, run)?
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exact_polynomial_equations() {
        for degree in 0..=5 {
            let u = |x: f64| x.powi(degree);
            for rule in [LineRule::Midpoint, LineRule::Average] {
                let target = |x: f64| match rule {
                    LineRule::Midpoint => u(x + 0.5),
                    LineRule::Average => {
                        ((x + 0.5).powi(degree + 1) - (x - 0.5).powi(degree + 1))
                            / (degree + 1) as f64
                    }
                };
                for i in [-1., 0., 1.] {
                    let lhs = target(i) + rule.coupling() * (target(i - 1.) + target(i + 1.));
                    let rhs = rule.rhs(u(i - 1.), u(i), u(i + 1.), u(i + 2.));
                    assert!((lhs - rhs).abs() < 2e-13);
                }
            }
        }
    }

    #[test]
    fn cyclic_line_equations_include_seam() {
        let n = 8;
        let data = [1., 0., 5., 4., 3., 1., -1., -3.];
        for rule in [LineRule::Midpoint, LineRule::Average] {
            let mut line = data.map(|x| [x; 3]);
            rule.apply(n, 1, &mut line);
            for i in 0..n {
                let left = (i + n - 1) % n;
                let right = (i + 1) % n;
                let value = line[i][0] + rule.coupling() * (line[left][0] + line[right][0]);
                assert!(
                    (value - rule.rhs(data[left], data[i], data[right], data[(i + 2) % n])).abs()
                        < 2e-13
                );
            }
        }
    }

    #[test]
    fn constant_and_matching_gauge_gradient() {
        let n = 8;
        let scalar: Vec<_> = (0..512)
            .map(|i| [((37 * i + 9) % 113) as f64 / 113.; 3])
            .collect();
        let mut grad = vec![[0.; 3]; 512];
        for (j, stride) in [64, 8, 1].into_iter().enumerate() {
            let face = faces(n, j, &scalar);
            for i in 0..512 {
                let prev = if (i / stride) % n == 0 {
                    i + 7 * stride
                } else {
                    i - stride
                };
                grad[i][j] = 8. * (face[i][0] - face[prev][0]);
            }
        }
        for a in [grad, vec![[1., -2., 0.5]; 512]] {
            assert!(curl(n, &a).iter().flatten().all(|x| x.abs() < 2e-12));
        }
    }

    #[test]
    fn constant_gauge_shift_and_shared_mean() {
        let a: Vec<_> = (0..512)
            .map(|i| {
                let [x, y, z] = lattice(8, i);
                [(x + y).sin(), z.cos(), y.sin()]
            })
            .collect();
        let mut shifted = a.clone();
        for row in &mut shifted {
            row[1] += 2.;
        }
        let b = curl(8, &a);
        assert!(b.iter().flatten().any(|x| x.abs() > 0.1));
        let other = curl(8, &shifted);
        for k in 0..3 {
            assert!(b.iter().map(|v| v[k]).sum::<f64>().abs() / 512. < 1e-13);
            assert!(
                b.iter()
                    .zip(&other)
                    .all(|(x, y)| (x[k] - y[k]).abs() < 2e-12)
            );
        }
    }
}
