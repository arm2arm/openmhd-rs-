//! Potential energy of matter in a periodic box by a sum over all pairs.
//!
//! `pairs BOX SOFTENING FILE...`: each file holds x, y, z and mass as 8-byte numbers, one
//! body after the other. Prints W / G of the comoving box, for bodies with the spline
//! softening of GADGET and AREPO (`h` = 2.8 SOFTENING), without their self-energy.
//!
//! `pairs BOX SOFTENING snap FOLDER...` reads parts of a snapshot of AREPO, each in a file of
//! 8-byte numbers: `x0`, `m0`, `v0`, `u0` of the gas and `x1`, `m1`, `v1` of the dark matter.
//! `x0` are centres of mass. AREPO writes them with the random shift of its box, which the sites
//! in `p0` do not have.
//! It prints heat, both kinetic energies divided by the scale factor, and W / G.
use rayon::prelude::*;
use std::f64::consts::PI;

const N: usize = 64;

fn erfc(x: f64) -> f64 {
    // Numerical Recipes, relative error below 1.2e-7
    let t = 1.0 / (1.0 + 0.5 * x);
    let c = [
        -1.26551223,
        1.00002368,
        0.37409196,
        0.09678418,
        -0.18628806,
        0.27886807,
        -1.13520398,
        1.48851587,
        -0.82215223,
        0.17087277,
    ];
    let s = c.iter().rev().fold(0.0, |s, c| s * t + c);
    t * (-x * x + s).exp()
}

/// Potential of a unit mass, its images and the background in a box of size 1, plus 1/r.
fn images([x, y, z]: [f64; 3]) -> f64 {
    let alpha = 2.0;
    let mut sum = PI / (alpha * alpha);
    let r = (x * x + y * y + z * z).sqrt();
    for i in -4i32..=4 {
        for j in -4i32..=4 {
            for k in -4i32..=4 {
                let d = [x - f64::from(i), y - f64::from(j), z - f64::from(k)];
                let s = (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt();
                if (i, j, k) != (0, 0, 0) {
                    sum -= erfc(alpha * s) / s;
                } else {
                    // (1 - erfc) / r
                    sum += if r < 1e-4 {
                        2.0 * alpha / PI.sqrt()
                    } else {
                        (1.0 - erfc(alpha * r)) / r
                    };
                    continue;
                }
            }
        }
    }
    for i in -5i32..=5 {
        for j in -5i32..=5 {
            for k in -5i32..=5 {
                let n = f64::from(i * i + j * j + k * k);
                if n > 0.0 {
                    let phase = 2.0 * PI * (f64::from(i) * x + f64::from(j) * y + f64::from(k) * z);
                    sum -= (-PI * PI * n / (alpha * alpha)).exp() * phase.cos() / (PI * n);
                }
            }
        }
    }
    sum
}

fn soft(r: f64, h: f64) -> f64 {
    let u = r / h;
    if u >= 1.0 {
        -1.0 / r
    } else if u < 0.5 {
        (-2.8 + u * u * (16.0 / 3.0 + u * u * (6.4 * u - 9.6))) / h
    } else {
        (-3.2 + 1.0 / (15.0 * u) + u * u * (32.0 / 3.0 + u * (-16.0 + u * (9.6 - 32.0 / 15.0 * u))))
            / h
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let size: f64 = args[0].parse().unwrap();
    let h = 2.8 * args[1].parse::<f64>().unwrap() / size;
    let m = N + 1;
    let table: Vec<f64> = (0..m * m * m)
        .into_par_iter()
        .map(|i| images([i % m, i / m % m, i / m / m].map(|k| 0.5 * k as f64 / N as f64)))
        .collect();
    // The known value for a cubic lattice
    if args[2] == "check" {
        println!("image potential at 0: {:.6} (2.837297)", table[0]);
        return;
    }
    let snap = args[2] == "snap";
    for name in &args[2 + usize::from(snap)..] {
        let read = |file: &str| -> Vec<f64> {
            let bytes = std::fs::read(file).unwrap_or_default();
            bytes
                .chunks_exact(8)
                .map(|c| f64::from_le_bytes(c.try_into().unwrap()))
                .collect()
        };
        let mut rows = Vec::new();
        let mut sums = String::new();
        if snap {
            for kind in 0..2 {
                let [x, m, v, u] = ["x", "m", "v", "u"].map(|k| read(&format!("{name}/{k}{kind}")));
                let mut x = x;
                let sites = read(&format!("{name}/p{kind}"));
                assert!(x.len() == 3 * m.len() && v.len() == x.len());
                assert!(kind == 1 || sites.len() == x.len(), "no sites");
                for k in 0..if sites.is_empty() { 0 } else { 3 } {
                    let apart = |x: &[f64], i: usize| 2.0 * PI * (x[i] - sites[i]) / size;
                    let of = |i: usize| 3 * i + k;
                    let sum = (0..m.len()).fold([0.0; 2], |s, i| {
                        let (sin, cos) = apart(&x, of(i)).sin_cos();
                        [s[0] + sin, s[1] + cos]
                    });
                    let shift = sum[0].atan2(sum[1]) * size / (2.0 * PI);
                    (0..m.len()).for_each(|i| x[of(i)] -= shift);
                }
                for (x, m) in x.chunks_exact(3).zip(&m) {
                    rows.extend([x[0], x[1], x[2], *m]);
                }
                let square = |v: &[f64]| v.iter().map(|v| v * v).sum::<f64>();
                let kinetic: f64 = m
                    .iter()
                    .zip(v.chunks_exact(3))
                    .map(|(m, v)| 0.5 * m * square(v))
                    .sum();
                if kind == 0 {
                    sums += &format!(
                        "\t{:.10e}",
                        u.iter().zip(&m).map(|(u, m)| u * m).sum::<f64>()
                    );
                }
                sums += &format!("\t{kinetic:.10e}");
            }
        } else {
            rows = read(name);
        }
        let body: Vec<[f64; 4]> = rows
            .chunks_exact(4)
            .map(|c| [c[0], c[1], c[2], c[3]])
            .map(|[x, y, z, m]| [x / size, y / size, z / size, m])
            .collect();
        let parts: Vec<f64> = (0..body.len())
            .into_par_iter()
            .with_max_len(64)
            .map(|i| {
                let [x, y, z, mass] = body[i];
                let mut sum = 0.5 * mass * table[0];
                for b in &body[i + 1..] {
                    let near = |d: f64| (d - d.round()).abs();
                    let d = [near(x - b[0]), near(y - b[1]), near(z - b[2])];
                    let r = (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt();
                    let at = d.map(|d| d * 2.0 * N as f64);
                    let k = at.map(|a| (a as usize).min(N - 1));
                    let f = [
                        at[0] - k[0] as f64,
                        at[1] - k[1] as f64,
                        at[2] - k[2] as f64,
                    ];
                    let t = &table[k[0] + m * (k[1] + m * k[2])..];
                    let line = |o: usize| t[o] + f[0] * (t[o + 1] - t[o]);
                    let sheet = |o: usize| line(o) + f[1] * (line(o + m) - line(o));
                    let far = sheet(0) + f[2] * (sheet(m * m) - sheet(0));
                    sum += b[3] * (soft(r, h) + far);
                }
                mass * sum
            })
            .collect();
        println!(
            "{name}\t{}{sums}\t{:.10e}",
            body.len(),
            parts.iter().sum::<f64>() / size
        );
    }
}
