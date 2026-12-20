//! Two displaced particle grids in one complex transform. The gas stays on
//! the original nodes. The phase shift is exact on the retained Fourier cube.
use super::{Complex64, Error, allocate};
use std::f64::consts::PI;

pub(super) type Corners = [(usize, f64); 8];

/// The unfiltered and single-grid paths have no extra stencils or phases.
pub(super) struct Transfer<'a> {
    pub filter: Option<&'a [f64]>,
    pub pair: Option<Pair<'a>>,
}

impl<'a> Transfer<'a> {
    pub fn single(filter: Option<&'a [f64]>) -> Self {
        Self { filter, pair: None }
    }
}

pub(super) struct Pair<'a> {
    pub shift: &'a Shift,
    pub points: Vec<Corners>,
}

/// The signed phase for a target shifted by (h/2,h/2,h/2).
pub(super) struct Shift {
    phase: Vec<Complex64>,
    modes: Vec<usize>,
    limit: usize,
}

impl Shift {
    // The band constructor already excludes every Nyquist plane.
    pub fn new(n: usize, limit: usize) -> Result<Self, Error> {
        let mut phase = allocate(n, Complex64::default())?;
        let mut modes = allocate(2 * limit + 1, 0)?;
        phase[0] = Complex64::new(1., 0.);
        for k in 1..=limit {
            phase[k] = Complex64::from_polar(1., PI * k as f64 / n as f64);
            phase[n - k] = phase[k].conj();
            modes[2 * k - 1] = k;
            modes[2 * k] = n - k;
        }
        Ok(Self {
            phase,
            modes,
            limit,
        })
    }

    pub(super) fn factor(&self, [x, y, z]: [usize; 3]) -> Complex64 {
        self.phase[x] * (self.phase[z] * self.phase[y])
    }

    /// Convert FFT(A + i B) into A_hat + exp(-i k.d) B_hat, using
    /// Hermitian symmetry of each real input. Iterate one of each pair.
    /// The caller masks every unused mode before the inverse transform.
    pub fn combine(&self, field: &mut [Complex64]) {
        field[0] = Complex64::default();
        self.visit(|k, mirror, phase| {
            let (f, g) = (field[k], field[mirror].conj());
            let a = (f + g) * 0.5;
            let b = (f - g) * Complex64::new(0., -0.5);
            let density = a + phase.conj() * b;
            field[k] = density;
            field[mirror] = density.conj();
        });
    }

    /// One inverse transform yields the unshifted field in the real
    /// component and its translated counterpart in the imaginary one.
    pub fn pack(&self, field: &mut [Complex64]) {
        let i = Complex64::new(0., 1.);
        self.visit(|k, mirror, phase| {
            field[k] *= 1. + i * phase;
            field[mirror] *= 1. + i * phase.conj();
        });
    }

    fn visit(&self, mut f: impl FnMut(usize, usize, Complex64)) {
        let n = self.phase.len();
        let neg = |j| if j == 0 { 0 } else { n - j };
        for z in 0..=self.limit {
            for &y in &self.modes {
                let yz = n * (y + n * z);
                let opposite = n * (neg(y) + n * neg(z));
                let phase = self.phase[z] * self.phase[y];
                for &x in &self.modes {
                    let k = yz + x;
                    let mirror = opposite + neg(x);
                    if k < mirror {
                        f(k, mirror, self.phase[x] * phase);
                    }
                }
            }
        }
    }
}

pub(super) fn deposit(
    grid: &mut [Complex64],
    mass: f64,
    row: &[(usize, f64)],
    extra: Option<&Corners>,
) {
    let m = if let Some(shifted) = extra {
        for &(j, w) in shifted {
            grid[j].im += 0.5 * mass * w;
        }
        0.5 * mass
    } else {
        mass
    };
    for &(j, w) in row {
        grid[j].re += m * w;
    }
}

pub(super) fn gather(grid: &[Complex64], row: &[(usize, f64)], extra: Option<&Corners>) -> f64 {
    let original = row.iter().map(|&(j, w)| w * grid[j].re).sum::<f64>();
    if let Some(shifted) = extra {
        let other = shifted.iter().map(|&(j, w)| w * grid[j].im).sum::<f64>();
        0.5 * (original + other)
    } else {
        original
    }
}
