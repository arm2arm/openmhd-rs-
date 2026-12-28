//! Attribute errors of the failed frame without modifying any field or stencil.
use super::{
    Choice, Potential, System, Toroidal, Vec3, WALL, dot, norm, reconstruct, sub, support::Support,
};
use crate::magnetic::tesla;
use rayon::prelude::*;
use std::collections::BTreeMap;

#[derive(Default)]
struct Bin {
    cells: usize,
    over: usize,
    active_over: usize,
    failed: usize,
    high: usize,
    dominant: usize,
    error: f64,
    reference: f64,
    peak: f64,
    ratio: f64,
}

#[derive(Clone, Copy)]
struct Point {
    id: u64,
    centre: Vec3,
    h: f64,
    owners: usize,
    active: bool,
    missing: bool,
    field: f64,
    pressure: f64,
    reference: f64,
    error: f64,
}

impl Point {
    fn show(self, label: &str) {
        let [x, y, z] = self.centre;
        println!(
            "{label} {} {x:.15e} {y:.15e} {z:.15e} {:.15e} {} {} {} {:.15e} {:.15e} {:.15e} {:.15e}",
            self.id,
            self.h,
            self.owners,
            u8::from(self.active),
            u8::from(self.missing),
            self.field,
            self.pressure,
            self.reference,
            self.error
        );
    }
}

impl Bin {
    fn add(&mut self, p: Point) {
        self.cells += 1;
        self.over += usize::from(p.owners > 256);
        self.active_over += usize::from(p.owners > 256 && p.active);
        self.failed += usize::from(p.missing);
        self.high += usize::from(p.field > 0.101);
        self.dominant += usize::from(p.pressure >= 1.);
        self.error += p.error;
        self.reference += p.reference;
        self.peak = self.peak.max(p.field);
        self.ratio = self.ratio.max(p.pressure);
    }

    fn show(&self, label: &str) {
        println!(
            "{label} {} {} {} {} {} {} {:.15e} {:.15e} {:.15e} {:.15e}",
            self.cells,
            self.over,
            self.active_over,
            self.failed,
            self.high,
            self.dominant,
            self.error,
            self.reference,
            self.peak,
            self.ratio
        );
    }
}

fn region([x, y, z]: Vec3) -> (usize, usize) {
    let r = x.hypot(y);
    let edges = [3., 6., 7.5, 9.];
    let levels = [0.05, 0.1, 0.125, 0.14, 0.2, 0.5];
    (
        edges.partition_point(|&e| e <= r),
        levels.partition_point(|&e| e <= z.abs()),
    )
}

/// Total cells, overfull supports and failed fits, then the largest field,
/// the largest pressure ratio and the relative vector error.
type Totals = ([usize; 3], [f64; 3]);

pub(crate) fn report(
    s: &System,
    seed: Toroidal,
    samples: &[Potential],
    rows: &[Support],
) -> Totals {
    let gas = &s.gas;
    let mut interface = vec![false; gas.len()];
    for f in &gas.mesh.faces {
        if f.right != WALL {
            let (i, j) = (f.left as usize, f.right as usize);
            if rows[i].ambient != rows[j].ambient {
                interface[i] = true;
                interface[j] = true;
            }
        }
    }
    let fits: Vec<_> = (0..gas.len())
        .into_par_iter()
        .map(|i| reconstruct(gas, samples, i, Choice::Rings))
        .collect();
    let mut bins = BTreeMap::<_, Bin>::new();
    let mut total = Bin::default();
    let mut worst = [None::<Point>; 3];
    for (i, fit) in fits.into_iter().enumerate() {
        let row = rows[i];
        let centre = gas.center(i).map(|p| p - 250.);
        let analytic = seed.at(centre).1;
        let v = gas.mesh.shapes[i].volume;
        let missing = fit.is_err();
        // A check on the cause of a missing curl, not a recovery path.
        if missing {
            assert_eq!(fit, Err("stencil exceeds capacity"));
            assert!(row.ambient && row.count > 256 && row.active);
            assert_eq!(analytic, [0.; 3]);
        }
        let field = fit.unwrap_or([0.; 3]);
        let point = Point {
            id: s.names[i],
            centre,
            h: v.cbrt(),
            owners: row.count,
            active: row.active,
            missing,
            field: norm(field) * tesla() / 1e-10,
            pressure: 0.5 * dot(field, field) / gas.primitive(i).pressure,
            reference: v * norm(analytic),
            error: v * norm(sub(analytic, field)),
        };
        assert!(
            [point.error, point.reference, point.pressure, point.field]
                .iter()
                .all(|x| x.is_finite() && *x >= 0.)
        );
        let (r, z) = region(centre);
        let phase = if row.ambient { "atmosphere" } else { "disc" };
        bins.entry((phase, u8::from(interface[i]), r, z))
            .or_default()
            .add(point);
        total.add(point);
        if row.count > 256 {
            point.show("OVER");
        }
        for (slot, better) in [
            worst[0].is_none_or(|p| point.field > p.field),
            worst[1].is_none_or(|p| point.pressure > p.pressure),
            worst[2].is_none_or(|p| point.error > p.error),
        ]
        .into_iter()
        .enumerate()
        {
            if better {
                worst[slot] = Some(point);
            }
        }
    }
    for (label, point) in ["PEAK", "PRESSURE", "ERROR"].into_iter().zip(worst) {
        point.unwrap().show(label);
    }
    for ((phase, direct, r, z), bin) in bins {
        bin.show(&format!("BIN {phase} {direct} {r} {z}"));
    }
    total.show("TOTAL");
    (
        [total.cells, total.over, total.failed],
        [total.peak, total.ratio, total.error / total.reference],
    )
}

/// One row of [`COLUMNS`] numbers for every cell near the field, as little-endian
/// `f32`. Changes nothing. Cell numbers stay below 2²⁴ and are exact.
///
/// Columns: number, centre (3), volume, density, pressure, velocity (3), metals,
/// distance of the site from the centre over the cell radius, distances to the
/// nearest and farthest neighbour sites over h, faces, support count, reach over h,
/// failed fit, potential, analytic field (3) and fitted field (3) in μG.
pub(crate) const COLUMNS: usize = 25;

pub(crate) fn table(
    s: &System,
    seed: Toroidal,
    samples: &[Potential],
    rows: &[Support],
) -> Vec<u8> {
    let gas = &s.gas;
    let unit = tesla() / 1e-10;
    let near: Vec<usize> = (0..gas.len())
        .filter(|&i| {
            let [x, y, z] = gas.center(i).map(|p| p - 250.);
            x.hypot(y) < 9.5 && z.abs() < 0.25
        })
        .collect();
    near.into_par_iter()
        .flat_map_iter(|i| {
            let centre = gas.center(i).map(|p| p - 250.);
            let shape = &gas.mesh.shapes[i];
            let h = shape.volume.cbrt();
            let radius = (0.75 * shape.volume / std::f64::consts::PI).cbrt();
            let faces = gas.mesh.faces_of(i);
            let (mut low, mut high) = (f64::INFINITY, 0.0_f64);
            for &index in faces {
                let apart = norm(gas.mesh.faces[index as usize].offset);
                (low, high) = (low.min(apart), high.max(apart));
            }
            let state = gas.primitive(i);
            let fit = reconstruct(gas, samples, i, Choice::Rings);
            let missing = f64::from(u8::from(fit.is_err()));
            let fitted = fit.unwrap_or([0.; 3]).map(|b| b * unit);
            let exact = seed.at(centre).1.map(|b| b * unit);
            let row: Vec<f64> = [s.names[i] as f64]
                .into_iter()
                .chain(centre)
                .chain([shape.volume, state.density, state.pressure])
                .chain(state.velocity)
                .chain([gas.cells[i].tracers[0] / gas.cells[i].mass])
                .chain([norm(shape.center) / radius, low / h, high / h])
                .chain([faces.len() as f64, rows[i].count as f64, rows[i].reach_h])
                .chain([missing, samples[i].a[2]])
                .chain(exact)
                .chain(fitted)
                .collect();
            assert_eq!(row.len(), COLUMNS);
            row.into_iter().flat_map(|x| (x as f32).to_le_bytes())
        })
        .collect()
}

#[test]
fn bin_edges() {
    assert_eq!(region([0., 0., 0.]), (0, 0));
    assert_eq!(region([0., -3., -0.05]), (1, 1));
    assert_eq!(region([-6., 0., 0.125]), (2, 3));
    assert_eq!(region([0., 7.5, -0.14]), (3, 4));
    assert_eq!(region([9., 0., 0.5]), (4, 6));
}

#[test]
fn count_boundaries() {
    let p = Point {
        id: 1,
        centre: [0.; 3],
        h: 1.,
        owners: 256,
        active: true,
        missing: false,
        field: 0.101,
        pressure: 1.,
        reference: 2.,
        error: 0.25,
    };
    let mut b = Bin::default();
    b.add(p);
    b.add(Point {
        owners: 257,
        field: 0.102,
        pressure: 0.,
        ..p
    });
    b.add(Point {
        owners: 258,
        active: false,
        field: 0.,
        pressure: 0.,
        ..p
    });
    assert_eq!((b.cells, b.over, b.active_over, b.failed), (3, 2, 1, 0));
    assert_eq!((b.high, b.dominant, b.peak, b.ratio), (1, 1, 0.102, 1.));
    assert_eq!((b.reference, b.error), (6., 0.75));
}
