//! Exact line integrals of the piecewise-constant Voronoi density.
//! Standalone post-processing helper for make_voronoi.py. No simulation steps.
use std::{
    env,
    io::{self, Read, Write},
    thread,
};
type Site = [f64; 4];

fn ray(x: f64, y: f64, r2: f64, sites: &[Site], hull: &mut Vec<Site>) -> f64 {
    // At fixed (x,y) subtract z² from every squared distance. What remains
    // is a line with slope -2z_i. Its lower envelope gives the intersections.
    hull.clear();
    for &[a, b, c, rho] in sites {
        let d = (x - a).powi(2) + (y - b).powi(2);
        if d > r2 {
            continue;
        }
        let intercept = d + c * c;
        let mut start = -3.;
        while let Some(&[z, old, from, _]) = hull.last() {
            if z == c {
                if old <= intercept {
                    start = 3.;
                    break;
                }
            } else {
                let crossing = (intercept - old) / (2. * (c - z));
                if crossing > from {
                    start = crossing;
                    break;
                }
            }
            hull.pop();
        }
        if start < 3. {
            hull.push([c, intercept, start, rho]);
        }
    }
    assert!(!hull.is_empty());
    let mut upper = 3.;
    let mut column = 0.;
    for &[_, _, from, rho] in hull.iter().rev() {
        column += (upper - from) * rho;
        upper = from;
    }
    assert_eq!(upper, -3.);
    column
}

fn main() {
    let a: Vec<f64> = env::args().skip(1).map(|s| s.parse().unwrap()).collect();
    let (x0, y0, w, r, n, workers) = (a[0], a[1], a[2], a[3], a[4] as usize, a[5] as usize);
    let mut raw = Vec::new();
    io::stdin().read_to_end(&mut raw).unwrap();
    assert!(raw.len().is_multiple_of(32));
    let mut sites: Vec<Site> = raw
        .chunks_exact(32)
        .map(|row| {
            std::array::from_fn(|i| f64::from_le_bytes(row[8 * i..8 * i + 8].try_into().unwrap()))
        })
        .collect();
    sites.sort_unstable_by(|a, b| a[2].total_cmp(&b[2]));
    let h = w / n as f64;
    let bins = (w / 0.30).ceil() as usize;
    let step = w / bins as f64;
    let mut local = vec![Vec::<Site>::new(); bins * bins];
    for s in &sites {
        let bound = |v: f64| ((v / step).floor() as usize).min(bins - 1);
        for j in bound(s[1] - r - y0)..=bound(s[1] + r - y0) {
            for i in bound(s[0] - r - x0)..=bound(s[0] + r - x0) {
                local[j * bins + i].push(*s);
            }
        }
    }
    let mut image = vec![0u8; n * n * 8];
    let length = n.div_ceil(workers);
    thread::scope(|scope| {
        for (k, strip) in image.chunks_mut(8 * n * length).enumerate() {
            let grid = &local;
            scope.spawn(move || {
                let mut hull = Vec::with_capacity(80);
                for (idx, cell) in strip.chunks_exact_mut(8).enumerate() {
                    let dx = h * ((idx % n) as f64 + 0.5);
                    let dy = h * ((k * length + idx / n) as f64 + 0.5);
                    let row = &grid[(dy / step) as usize * bins + (dx / step) as usize];
                    let v = ray(x0 + dx, y0 + dy, r * r, row, &mut hull);
                    cell.copy_from_slice(&v.to_le_bytes());
                }
            });
        }
    });
    io::stdout().write_all(&image).unwrap();
}
