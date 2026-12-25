//! Long force from a real mass on the mesh. The modes k and -k of a real field are
//! conjugate, so only x modes up to the middle are kept and sent. This halves the
//! messages and most of the work of the complex transforms.
use super::{
    exchange::{Route, blocks, transpose_block},
    grid::finite,
    *,
};
use rayon::prelude::*;
use rustfft::Fft;

/// Columns that are copied together, to use whole cache lines.
const COLUMNS: usize = 8;

/// Lines of one thread.
struct Lines {
    line: Vec<Complex64>,
    scratch: Vec<Complex64>,
}

impl Lines {
    fn new(fft: &dyn Fft<f64>) -> Self {
        Self {
            line: vec![Complex64::default(); COLUMNS * fft.len()],
            scratch: vec![Complex64::default(); fft.get_inplace_scratch_len()],
        }
    }

    /// Transforms the columns of a plane with rows of `half` modes.
    fn columns(&mut self, fft: &dyn Fft<f64>, plane: &mut [Complex64], half: usize) {
        let n = fft.len();
        for first in (0..half).step_by(COLUMNS) {
            let count = COLUMNS.min(half - first);
            for (i, row) in plane.chunks_exact(half).enumerate() {
                for (c, x) in row[first..first + count].iter().enumerate() {
                    self.line[c * n + i] = *x;
                }
            }
            fft.process_with_scratch(&mut self.line[..count * n], &mut self.scratch);
            for (i, row) in plane.chunks_exact_mut(half).enumerate() {
                for (c, x) in row[first..first + count].iter_mut().enumerate() {
                    *x = self.line[c * n + i];
                }
            }
        }
    }
}

/// Pairs of equal blocks of two grids. The work on one does not depend on the team.
fn pairs<T: Send, S: Sync>(
    to: &mut [T],
    from: &[S],
    [width, other]: [usize; 2],
    fft: &dyn Fft<f64>,
    work: impl Fn(&mut Lines, usize, &mut [T], &[S]) + Sync + Send,
) {
    to.par_chunks_exact_mut(width)
        .zip(from.par_chunks_exact(other))
        .enumerate()
        .for_each_init(
            || Lines::new(fft),
            |lines, (i, (to, from))| work(lines, i, to, from),
        );
}

impl ParticleMesh {
    /// Force along each axis on the nodes of the own z planes, in ZYX order.
    pub(super) fn real_slab_forces<L: Reductions>(
        &self,
        route: &Route<'_, L>,
        [outer, middle]: [&Cut; 2],
        mass: Vec<f64>,
        filter: Option<&[f64]>,
        scale: f64,
    ) -> Result<[Vec<f64>; 3]> {
        let l = route.layout;
        let (n, half) = (self.side, self.side / 2 + 1);
        let (forward, inverse) = (self.forward.as_ref(), self.inverse.as_ref());
        let zero = Complex64::default();
        let modes = joined(
            l,
            l.with_local_team(|| {
                let mut modes = vec![zero; outer.local().len() * n * half];
                pairs(
                    &mut modes,
                    &mass,
                    [n * half, n * n],
                    forward,
                    |lines, _, to, from| {
                        for (to, from) in to.chunks_exact_mut(half).zip(from.chunks_exact(n)) {
                            let line = &mut lines.line[..n];
                            for (x, &m) in line.iter_mut().zip(from) {
                                *x = Complex64::new(m, 0.);
                            }
                            forward.process_with_scratch(line, &mut lines.scratch);
                            to.copy_from_slice(&line[..half]);
                        }
                        lines.columns(forward, to, half);
                    },
                );
                modes
            }),
        )?;
        drop(mass);
        let mut modes = transpose_block(route, outer, middle, modes, half, false, 3)?;
        joined(
            l,
            l.with_local_team(|| {
                blocks(&mut modes, n * half, |i, plane| {
                    Lines::new(forward).columns(forward, plane, half);
                    let y = middle.local()[i];
                    if y == 0 {
                        plane[0] = zero;
                    }
                    let Some(filter) = filter else { return };
                    for (z, row) in plane.chunks_exact_mut(half).enumerate() {
                        let w = filter[y] * filter[z];
                        for (a, f) in row.iter_mut().zip(filter) {
                            *a *= w * f;
                        }
                    }
                });
                finite(&modes)
            })
            .and_then(|r| r),
        )?;
        let mut fields = std::array::from_fn(|_| Vec::new());
        for (d, field) in fields.iter_mut().enumerate() {
            let force = joined(
                l,
                l.with_local_team(|| {
                    let mut force = vec![zero; modes.len()];
                    let size = [n * half; 2];
                    pairs(&mut force, &modes, size, inverse, |lines, i, to, from| {
                        let y = middle.local()[i];
                        for (j, (to, &from)) in to.iter_mut().zip(from).enumerate() {
                            *to = self.force_mode(from, [j % half, y, j / half], d, scale);
                        }
                        lines.columns(inverse, to, half);
                    });
                    force
                }),
            )?;
            let mut force = transpose_block(route, middle, outer, force, half, false, 4 + d as u8)?;
            *field = joined(
                l,
                l.with_local_team(|| {
                    blocks(&mut force, n * half, |_, plane| {
                        Lines::new(inverse).columns(inverse, plane, half);
                    });
                    finite(&force)?;
                    let mut field = vec![0.; outer.len()];
                    pairs(
                        &mut field,
                        &force,
                        [n * n, n * half],
                        inverse,
                        |lines, _, to, from| {
                            for (to, from) in to.chunks_exact_mut(n).zip(from.chunks_exact(half)) {
                                let line = &mut lines.line[..n];
                                line[..half].copy_from_slice(from);
                                for x in half..n {
                                    line[x] = from[n - x].conj();
                                }
                                inverse.process_with_scratch(line, &mut lines.scratch);
                                for (to, x) in to.iter_mut().zip(line) {
                                    *to = x.re;
                                }
                            }
                        },
                    );
                    Ok(field)
                })
                .and_then(|r| r),
            )?;
        }
        Ok(fields)
    }
}
