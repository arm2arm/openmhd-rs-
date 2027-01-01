//! Read-only probe compiled only in the isolated serial staging tree.
use super::*;
use std::cell::RefCell;

const ZERO: Vec3 = [0.; 3];
const TOL: f64 = 1e-10;
const TERMS: [&str; 10] = ["WW", "WN", "NW", "NN", "Iw", "In", "Cw", "Cn", "X", "total"];
thread_local! {
    static STATE: RefCell<Option<Probe>> = const { RefCell::new(None) };
}

fn fit(fits: &Fits, i: usize) -> &Fit {
    let f = fits[i].as_deref().expect("omitted fit");
    assert!(!f.linear);
    f
}
fn agree(x: Vec3, y: Vec3) {
    assert!(norm(sub(x, y)) <= TOL * norm(x).max(norm(y)).max(1.));
}
fn mark(hash: &mut Sha256, x: f64) {
    assert!(x.is_finite());
    hash.update(x.to_le_bytes());
}
struct Frame {
    fits: [Fits; 4],
    centers: Vec<Vec3>,
    widths: Vec<f64>,
    rings: Vec<Vec<usize>>,
    digest: String,
}
impl Frame {
    fn new(gas: &Gas, a: &[Carried; 2]) -> Self {
        let fits = std::array::from_fn(|k| {
            let mut field = a[k / 2].clone();
            field.local_curl = k % 2 == 1;
            field.fits(gas).unwrap()
        });
        let owners: Vec<_> = (0..gas.len())
            .into_par_iter()
            .map(|i| {
                let (ring, wall) = rings(gas, i);
                assert!(!wall);
                ring
            })
            .collect();
        let centers: Vec<_> = (0..gas.len()).map(|i| gas.center(i)).collect();
        let widths = gas.mesh.shapes.iter().map(|s| s.volume.cbrt()).collect();
        let mut h = Sha256::new();
        for (i, ring) in owners.iter().enumerate() {
            for x in gas.sites[i].into_iter().chain(centers[i]) {
                mark(&mut h, x);
            }
            mark(&mut h, gas.mesh.shapes[i].volume);
            h.update(ring.len().to_le_bytes());
            for j in ring {
                h.update(j.to_le_bytes());
            }
            for k in 0..4 {
                let f = fit(&fits[k], i);
                assert_eq!(f.value, a[k / 2].potential[i]);
                assert_eq!(f.mean, a[k / 2].mean);
            }
        }
        Self {
            fits,
            centers,
            widths,
            rings: owners,
            digest: format!("{:x}", h.finalize()),
        }
    }
}
struct Probe {
    a: [Carried; 2],
    frame: Frame,
    seq: usize,
    outer: u64,
    epoch: f64,
}
#[derive(Clone, Copy)]
struct PathData {
    origin: Vec3,
    way: Vec3,
    map: [Vec3; 3],
    seep: Vec3,
}
impl PathData {
    fn new(i: usize, b: &Before, gas: &Gas, dt: f64) -> Self {
        let identity = [[1., 0., 0.], [0., 1., 0.], [0., 0., 1.]];
        let moved = gas.domain.nearest_image(sub(gas.center(i), b.centers[i]));
        let (new, old) = (gas.cells[i].velocity(), b.velocities[i]);
        let (late, early) = (turn(gas, i), &b.turns[i]);
        let first = shift(moved, -dt, new);
        let there = add(old, early.map(|row| dot(row, first)));
        let origin = shift(moved, -0.5 * dt, add(new, there));
        let back: [Vec3; 3] = std::array::from_fn(|k| shift(identity[k], -dt, late[k]));
        let early = early.map(|r| left(r, &back));
        let map = std::array::from_fn(|k| shift(identity[k], -0.5 * dt, add(late[k], early[k])));
        Self {
            origin,
            way: sub(origin, moved),
            map,
            seep: b.seep[i],
        }
    }
    fn update(&self, interp: &Fit, gauge: &Fit, dt: f64) -> (Vec3, bool) {
        // Only the value interpolation selects W or N. Both derivatives are N.
        assert_eq!(interp.value, gauge.value);
        assert_eq!(interp.at(ZERO), gauge.at(ZERO));
        let v = interp.at(self.origin);
        let along = left(self.way, &gauge.slopes(self.origin));
        let a = sub(v, left(along, &self.map));
        let e = cross(interp.mean, self.way);
        let a = shift(a, 0.5, add(e, left(e, &self.map)));
        (shift(a, dt, self.seep), v != interp.raw(self.origin))
    }
}
#[derive(Default, Clone, Copy)]
struct Activity {
    slip: f64,
    limited: [bool; 2],
}

fn stationary(gas: &Gas) {
    // Use this same periodic geometry with a prescribed identity map.
    let mut c = Carried::uniform(gas, [0., 0., 1.]).unwrap();
    c.potential.fill([0.25, -0.75, 0.5]);
    let wide = c.fits(gas).unwrap();
    c.local_curl = true;
    let near = c.fits(gas).unwrap();
    let still = PathData {
        origin: ZERO,
        way: ZERO,
        seep: ZERO,
        map: [[1., 0., 0.], [0., 1., 0.], [0., 0., 1.]],
    };
    for i in 0..gas.len() {
        for f in [fit(&wide, i), fit(&near, i)] {
            assert_eq!(still.update(f, fit(&near, i), 1.), (c.potential[i], false));
            agree(f.field(ZERO), c.mean);
        }
    }
}

fn passive(gas: &Gas, driver: &Carried) -> Carried {
    let mut a = Carried::uniform(gas, driver.mean).unwrap();
    a.potential.clone_from(&driver.potential);
    a
}

pub(crate) fn begin(gas: &Gas, driver: &Carried) {
    assert_eq!(gas.len(), 32768);
    assert_eq!(gas.domain.periodic, [true; 3]);
    assert!(
        driver.local_curl
            && driver.force
            && driver.heat.is_some()
            && driver.damped
            && driver.careful
    );
    assert_eq!(driver.linear, 0);
    assert_eq!(&driver.mean[..2], &[0., 0.]);
    assert!(driver.mean[2] > 0.);
    stationary(gas);
    let a = std::array::from_fn(|_| passive(gas, driver));
    let frame = Frame::new(gas, &a);
    let bytes = std::fs::read("local32/b-0.1250.bin").unwrap();
    assert_eq!(bytes.len(), 24 * gas.len());
    let mut err = 0.0_f64;
    for i in 0..gas.len() {
        let expected = std::array::from_fn(|k| {
            let p = i * 24 + k * 8;
            f64::from_le_bytes(bytes[p..p + 8].try_into().unwrap()) / 1e-14
        });
        let actual = scale(1. / driver.mean[2], fit(&frame.fits[3], i).field(ZERO));
        agree(actual, expected);
        err = err.max(norm(sub(actual, expected)));
    }
    println!(
        "START stationary=ok initial_max={err:.12e} geometry={}",
        frame.digest
    );
    let probe = Probe {
        a,
        frame,
        seq: 0,
        outer: 130,
        epoch: 0.125,
    };
    probe.report(
        gas,
        driver,
        &driver.fits(gas).unwrap(),
        &vec![Activity::default(); gas.len()],
        &probe.frame,
    );
    STATE.with(|s| assert!(s.replace(Some(probe)).is_none()));
}

pub(crate) fn accepted(
    outer: u64,
    epoch: f64,
    dt: f64,
    ratio: f64,
    old: &Before,
    gas: &Gas,
    driver: &Carried,
    live: &Fits,
) {
    STATE.with(|s| {
        let mut state = s.borrow_mut();
        let p = state.as_mut().unwrap();
        assert!((131..=140).contains(&outer) && (outer == p.outer || outer == p.outer + 1));
        assert!(epoch > p.epoch && dt > 0. && ratio > 1.);
        assert!((p.epoch * ratio - epoch).abs() < 1e-14);
        assert_eq!(gas.len(), 32768);
        assert_eq!(old.centers, p.frame.centers);
        assert_eq!(old.seep.len(), gas.len());
        assert_eq!(old.least, 0.);
        let steps: Vec<_> = (0..gas.len())
            .into_par_iter()
            .map(|i| {
                let path = PathData::new(i, old, gas, dt);
                let f = &p.frame.fits;
                let source = fit(&old.fits, i);
                let dup = fit(&f[3], i);
                assert_eq!(source.value, dup.value);
                assert_eq!(source.slopes, dup.slopes);
                assert_eq!(source.bends, dup.bends);
                let (w, lw) = path.update(fit(&f[0], i), fit(&f[1], i), dt);
                let (n, ln) = path.update(dup, dup, dt);
                let act = Activity {
                    slip: norm(path.origin) / p.frame.widths[i],
                    limited: [lw, ln],
                };
                (path, [w, n], act)
            })
            .collect();
        let mut h = Sha256::new();
        h.update(p.frame.digest.as_bytes());
        for v in [epoch, dt, ratio] {
            mark(&mut h, v);
        }
        for (i, (path, results, _)) in steps.iter().enumerate() {
            for x in path
                .origin
                .into_iter()
                .chain(path.way)
                .chain(path.map.into_iter().flatten())
                .chain(path.seep)
            {
                mark(&mut h, x);
            }
            for k in 0..2 {
                p.a[k].potential[i] = results[k];
            }
        }
        for a in &mut p.a {
            a.grow(ratio);
            assert_eq!(a.mean, driver.mean);
        }
        assert_eq!(p.a[1].potential, driver.potential);
        assert_eq!(driver.linear, 0);
        let next = Frame::new(gas, &p.a);
        h.update(next.digest.as_bytes());
        let prev = std::mem::replace(&mut p.frame, next);
        p.seq += 1;
        p.outer = outer;
        p.epoch = epoch;
        let activity: Vec<_> = steps.iter().map(|r| r.2).collect();
        let count = |k: usize| activity.iter().filter(|x| x.limited[k]).count();
        let max_slip = activity.iter().map(|x| x.slip).fold(0., f64::max);
        println!(
            "STEP {} {outer} {epoch:.17e} {dt:.17e} {ratio:.17e} {max_slip:.9e} {} {} 0 {:x} {}",
            p.seq,
            count(0),
            count(1),
            h.finalize(),
            p.frame.digest
        );
        p.report(gas, driver, live, &activity, &prev);
    });
}

impl Probe {
    fn report(&self, gas: &Gas, driver: &Carried, live: &Fits, act: &[Activity], prev: &Frame) {
        let s = self.seq;
        let unit = driver.mean[2];
        let mut sum = [0.; 10];
        let mut largest = [0.; 10];
        let mut index = [0usize; 10];
        let mut resolved = [0usize; 10];
        let mut values = Vec::with_capacity(gas.len());
        let mut volume = 0.;
        let mut residual = 0.0_f64;
        for i in 0..gas.len() {
            let read = |k: usize| scale(1. / unit, fit(&self.frame.fits[k], i).field(ZERO));
            let (ww, wn, nw, nn) = (read(0), read(1), read(2), read(3));
            assert_eq!(
                fit(live, i).field(ZERO),
                fit(&self.frame.fits[3], i).field(ZERO)
            );
            let (iw, inn, cw, cn) = (sub(nw, ww), sub(nn, wn), sub(wn, ww), sub(nn, nw));
            let (x, total) = (sub(inn, iw), sub(nn, ww));
            let row = [ww, wn, nw, nn, iw, inn, cw, cn, x, total];
            let lim = |a, b| TOL * norm(a).max(norm(b)).max(1.);
            let tol = lim(ww, nn).max(lim(wn, nw));
            let threshold = [
                TOL,
                TOL,
                TOL,
                TOL,
                lim(nw, ww),
                lim(nn, wn),
                lim(wn, ww),
                lim(nn, nw),
                tol,
                lim(nn, ww),
            ];
            let error = norm(sub(add(add(iw, cw), x), total));
            residual = residual.max(error);
            assert!(error <= tol && norm(sub(sub(cn, cw), x)) <= tol);
            if s == 0 {
                assert_eq!([iw, inn, x], [ZERO; 3]);
            }
            let v = gas.mesh.shapes[i].volume;
            assert!(v.is_finite() && v > 0.);
            volume += v;
            for (k, y) in row.iter().enumerate() {
                let size = norm(*y);
                assert!(size.is_finite());
                sum[k] += v * dot(*y, *y);
                if size > largest[k] {
                    largest[k] = size;
                    index[k] = i;
                }
                if size > threshold[k] {
                    resolved[k] += 1;
                }
            }
            values.push(row);
        }
        let peak = index[3];
        let axis = scale(1. / largest[3], values[peak][3]);
        let density = gas.total().mass / volume;
        println!(
            "CHECK {s} {residual:.12e} {} {} {}",
            self.outer, peak, driver.linear
        );
        let mut unique = index.to_vec();
        unique.sort_unstable();
        unique.dedup();
        for i in unique {
            let q = gas.primitive(i);
            let rho = q.density / density;
            let b = values[i][3];
            let pressure = 0.5 * dot(b, b) * unit * unit / q.pressure;
            assert!(rho.is_finite() && pressure.is_finite() && pressure > 0.);
            let [w, n] = act[i].limited;
            let ids = |v: &[usize]| v.iter().map(usize::to_string).collect::<Vec<_>>().join(",");
            println!(
                "CELL {s} {i} {rho:.10e} {pressure:.10e} {:.10e} {} {} {} {}",
                act[i].slip,
                w as u8,
                n as u8,
                ids(&prev.rings[i]),
                ids(&self.frame.rings[i])
            );
        }
        for k in 0..10 {
            let rms = (sum[k] / volume).sqrt();
            let at = values[peak][k];
            let projection = dot(axis, at);
            println!(
                "TERM {s} {} {rms:.12e} {:.12e} {} {} {:.12e} {projection:.12e} {:.12e} {:.12e} {:.12e}",
                TERMS[k],
                largest[k],
                index[k],
                resolved[k],
                norm(at),
                at[0],
                at[1],
                at[2]
            );
        }
    }
}
