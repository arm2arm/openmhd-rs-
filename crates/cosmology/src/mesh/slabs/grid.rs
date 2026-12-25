use super::{
    super::transform_line,
    exchange::{Route, transpose},
    *,
};
use rayon::prelude::*;
use rustfft::Fft;

enum Lines {
    Inner,
    Outer,
    Both,
}

fn transform_planes(grid: &mut [Complex64], fft: &dyn Fft<f64>, lines: Lines) {
    let n = fft.len();
    let scratch = || {
        (
            vec![Complex64::default(); n],
            vec![Complex64::default(); fft.get_inplace_scratch_len()],
        )
    };
    let apply = |(line, tmp): &mut (Vec<Complex64>, Vec<Complex64>), plane: &mut [Complex64]| {
        if !matches!(lines, Lines::Outer) {
            fft.process_with_scratch(plane, tmp);
        }
        if !matches!(lines, Lines::Inner) {
            for j in 0..n {
                transform_line(fft, plane, line, tmp, j, n);
            }
        }
    };
    if mhd_parallel::team_size() > 1 {
        grid.par_chunks_exact_mut(n * n)
            .for_each_init(scratch, apply);
    } else {
        let mut work = scratch();
        for plane in grid.chunks_exact_mut(n * n) {
            apply(&mut work, plane);
        }
    }
}

/// Independent planes. The work on one plane does not depend on the team.
fn each_plane(
    grid: &mut [Complex64],
    area: usize,
    work: impl Fn(usize, &mut [Complex64]) + Sync + Send,
) {
    if mhd_parallel::team_size() > 1 {
        grid.par_chunks_exact_mut(area)
            .enumerate()
            .for_each(|(i, plane)| work(i, plane));
    } else {
        for (i, plane) in grid.chunks_exact_mut(area).enumerate() {
            work(i, plane);
        }
    }
}

pub(super) fn finite(grid: &[Complex64]) -> Result<()> {
    if grid.iter().any(|a| !a.re.is_finite() || !a.im.is_finite()) {
        return Err("nonfinite distributed PM field".into());
    }
    Ok(())
}

// The spectral slab is indexed by (local y,z,x). In the paired case the
// inverse directory maps the reflected y plane back into the same slab.
// Visit each nonzero conjugate pair in the serial orientation (z,y,x).
fn combine(cut: &Cut, grid: &mut [Complex64], transfer: &interlace::Transfer<'_>) {
    let n = cut.n;
    // The serial paired transform drops DC during unpacking. For unpaired
    // energy keep it until the squared norm is checked, even at zero weight.
    if let Some(pair) = &transfer.pair {
        if cut.local().first() == Some(&0) {
            grid[0] = Complex64::default();
        }
        let neg = |j| if j == 0 { 0 } else { n - j };
        for (i, &y) in cut.local().iter().enumerate() {
            let (rank, j) = cut.address[neg(y)];
            debug_assert_eq!(rank, cut.rank);
            for z in 0..=n / 2 {
                for x in 0..n {
                    if (z, y, x) >= (neg(z), neg(y), neg(x)) {
                        continue;
                    }
                    let phase = pair.shift.factor([x, y, z]);
                    if phase == Complex64::default() {
                        continue;
                    }
                    let u = (i * n + z) * n + x;
                    let v = (j * n + neg(z)) * n + neg(x);
                    let (f, g) = (grid[u], grid[v].conj());
                    let a = (f + g) * 0.5;
                    let b = (f - g) * Complex64::new(0., -0.5);
                    grid[u] = a + phase.conj() * b;
                    grid[v] = grid[u].conj();
                }
            }
        }
    }
}

fn apply_weights(cut: &Cut, grid: &mut [Complex64], transfer: &interlace::Transfer<'_>) {
    let n = cut.n;
    if cut.local().first() == Some(&0) {
        grid[0] = Complex64::default();
    }
    if let Some(filter) = transfer.filter {
        each_plane(grid, n * n, |i, plane| {
            let y = cut.local()[i];
            for z in 0..n {
                let w = filter[y] * filter[z];
                for x in 0..n {
                    plane[z * n + x] *= w * filter[x];
                }
            }
        });
    }
}

impl ParticleMesh {
    pub(super) fn slab_spectrum<L: Reductions>(
        &self,
        route: &Route<'_, L>,
        outer: &Cut,
        middle: &Cut,
        mut input: Vec<Complex64>,
        transfer: &interlace::Transfer<'_>,
    ) -> Result<Vec<Complex64>> {
        let l = route.layout;
        // The transform order matters even though the axes commute in
        // exact arithmetic. Both directions use x, then y, then z.
        joined(
            l,
            l.with_local_team(|| transform_planes(&mut input, self.forward.as_ref(), Lines::Both)),
        )?;
        let mut mass = transpose(route, outer, middle, input, None)?;
        joined(
            l,
            l.with_local_team(|| {
                transform_planes(&mut mass, self.forward.as_ref(), Lines::Outer);
                finite(&mass)?;
                combine(middle, &mut mass, transfer);
                finite(&mass)
            })
            .and_then(|r| r),
        )?;

        Ok(mass)
    }

    pub(super) fn inverse_kernel<L: Reductions>(
        &self,
        route: &Route<'_, L>,
        outer: &Cut,
        middle: &Cut,
        mut kernel: Vec<Complex64>,
    ) -> Result<Vec<Complex64>> {
        let l = route.layout;
        joined(
            l,
            l.with_local_team(|| {
                transform_planes(&mut kernel, self.inverse.as_ref(), Lines::Inner)
            }),
        )?;
        let mut out = transpose(route, middle, outer, kernel, Some(3))?;
        joined(
            l,
            l.with_local_team(|| {
                transform_planes(&mut out, self.inverse.as_ref(), Lines::Both);
                finite(&out)
            })
            .and_then(|r| r),
        )?;
        Ok(out)
    }

    pub(super) fn slab_grid<L: Reductions>(
        &self,
        route: &Route<'_, L>,
        outer: &Cut,
        middle: &Cut,
        input: Vec<Complex64>,
        transfer: &interlace::Transfer<'_>,
        scale: f64,
    ) -> Result<[Vec<Complex64>; 3]> {
        let l = route.layout;
        let n = self.side;
        let mut mass = self.slab_spectrum(route, outer, middle, input, transfer)?;
        joined(
            l,
            l.with_local_team(|| {
                apply_weights(middle, &mut mass, transfer);
                finite(&mass)
            })
            .and_then(|r| r),
        )?;

        let mut fields = std::array::from_fn(|_| Vec::new());
        for (d, out) in fields.iter_mut().enumerate() {
            let mut work = joined(
                l,
                allocate(mass.len(), Complex64::default()).map_err(|e| e.to_string()),
            )?;
            joined(
                l,
                l.with_local_team(|| {
                    each_plane(&mut work, n * n, |i, plane| {
                        let y = middle.local()[i];
                        for z in 0..n {
                            for x in 0..n {
                                let j = (i * n + z) * n + x;
                                let mut value = self.force_mode(mass[j], [x, y, z], d, scale);
                                if let Some(pair) = &transfer.pair {
                                    value *=
                                        1. + Complex64::new(0., 1.) * pair.shift.factor([x, y, z]);
                                }
                                plane[z * n + x] = value;
                            }
                        }
                    });
                    transform_planes(&mut work, self.inverse.as_ref(), Lines::Inner);
                }),
            )?;
            *out = transpose(route, middle, outer, work, Some(d))?;
            joined(
                l,
                l.with_local_team(|| {
                    transform_planes(out, self.inverse.as_ref(), Lines::Both);
                    finite(out)
                })
                .and_then(|r| r),
            )?;
        }
        Ok(fields)
    }
}
