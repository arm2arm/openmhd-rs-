//! Rasterize the periodic midplane using the saved Voronoi generators.
//! The farthest vertex distance bounds each cell, including periodic copies.
use std::{
    fs,
    io::{self, Write},
};
const L: f64 = 16. / 9.;
const W: usize = 1920;
const H: usize = 1080;

fn raster(cells: &[[f64; 4]], cx: f64, cy: f64, zoom: f64, ss: usize) -> Vec<usize> {
    let w = W * ss;
    let h = H * ss;
    let scale = h as f64 * zoom;
    let left = cx - L / (2. * zoom);
    let top = cy + 0.5 / zoom;
    let mut owners = vec![usize::MAX; w * h];
    let mut dist = vec![f64::INFINITY; w * h];
    for (id, &[x, y, _, radius]) in cells.iter().enumerate() {
        let r = radius * scale + 1e-6;
        for dy in [-1., 0., 1.] {
            let sy = (top - y - dy) * scale - 0.5;
            if sy + r < 0. || sy - r >= h as f64 {
                continue;
            }
            for dx in [-L, 0., L] {
                let sx = (x + dx - left) * scale - 0.5;
                if sx + r < 0. || sx - r >= w as f64 {
                    continue;
                }
                let x0 = (sx - r).ceil() as usize;
                let x1 = (((sx + r).floor() as usize) + 1).min(w);
                let y0 = (sy - r).ceil() as usize;
                let y1 = (((sy + r).floor() as usize) + 1).min(h);
                for j in y0..y1 {
                    let dy2 = (j as f64 - sy).powi(2);
                    for i in x0..x1 {
                        let d = (i as f64 - sx).powi(2) + dy2;
                        let k = j * w + i;
                        if d < dist[k] {
                            dist[k] = d;
                            owners[k] = id;
                        }
                    }
                }
            }
        }
    }
    assert!(owners.iter().all(|i| *i < cells.len()));
    owners
}

fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let data = fs::read(&args[0]).unwrap();
    let (rows, tail) = data.as_chunks::<32>();
    assert!(tail.is_empty());
    let cells: Vec<_> = rows
        .iter()
        .map(|b| {
            b.as_chunks::<8>()
                .0
                .try_into()
                .map(|a: [[u8; 8]; 4]| a.map(f64::from_le_bytes))
                .unwrap()
        })
        .collect();
    let mut out = io::BufWriter::new(io::stdout().lock());
    if args.len() == 1 {
        for id in raster(&cells, L / 2., 0.5, 1., 1) {
            out.write_all(&cells[id][2].to_le_bytes()).unwrap();
        }
        return;
    }
    let table = fs::read(&args[1]).unwrap();
    let colors: Vec<_> = cells
        .iter()
        .map(|row| {
            let index = (((row[2] - 0.8) / 1.6 * 256.) as usize).min(255);
            &table[3 * index..3 * index + 3]
        })
        .collect();
    let view: [f64; 4] = std::array::from_fn(|i| args[i + 2].parse().unwrap());
    let [cx, cy, zoom, alpha] = view;
    let owner = raster(&cells, cx, cy, zoom, 2);
    let w = 2 * W;
    let mut rgb = Vec::with_capacity(W * H * 3);
    for j in 0..H {
        for i in 0..W {
            let at = j * 2 * w + 2 * i;
            let mut sum = [0.; 3];
            for k in [at, at + 1, at + w, at + w + 1] {
                let id = owner[k];
                let edge = (k % w != w - 1 && owner[k + 1] != id)
                    || (k + w < owner.len() && owner[k + w] != id)
                    || (k % w != 0 && owner[k - 1] != id)
                    || (k >= w && owner[k - w] != id);
                for (s, &v) in sum.iter_mut().zip(colors[id]) {
                    let v = f64::from(v);
                    *s += if edge { v + alpha * (230. - v) } else { v };
                }
            }
            rgb.extend_from_slice(&sum.map(|s| (s * 0.25).round() as u8));
        }
    }
    out.write_all(&rgb).unwrap();
}
