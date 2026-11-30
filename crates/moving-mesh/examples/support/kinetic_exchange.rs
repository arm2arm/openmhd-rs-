//! Analytic S20 states and the E4 moving-face centroid rule in code units.
use moving_mesh::three_d::Vec3;

pub struct Fields {
    pub gamma: f64,
    pub pressure: f64,
    pub rho0: f64,
    pub density_amplitudes: Vec3,
    pub potential_amplitude: f64,
    pub flow: Vec3,
    pub mean: Vec3,
}

fn dot(a: Vec3, b: Vec3) -> f64 {
    a.into_iter().zip(b).map(|(x, y)| x * y).sum()
}

impl Fields {
    pub fn validate(&self) -> Result<(), &'static str> {
        let scalars = [
            self.gamma,
            self.pressure,
            self.rho0,
            self.potential_amplitude,
        ];
        if !scalars
            .into_iter()
            .chain(self.density_amplitudes)
            .chain(self.flow)
            .chain(self.mean)
            .all(f64::is_finite)
            || self.gamma <= 1.
            || self.pressure <= 0.
            || self.rho0 <= self.density_amplitudes.iter().map(|x| x.abs()).sum()
        {
            return Err("invalid analytic field words");
        }
        Ok(())
    }

    /// Return area followed by mass, Cartesian momenta, total energy and
    /// three completed induction fluxes. The canonical normal is D to E.
    pub fn rates(
        &self,
        x: Vec3,
        t: f64,
        n: Vec3,
        area: f64,
        wn: f64,
    ) -> Result<[f64; 9], &'static str> {
        if area <= 0. || (dot(n, n) - 1.).abs() > 1e-10 {
            return Err("invalid positive face metric");
        }
        let tau = std::f64::consts::TAU;
        let sc: [(f64, f64); 3] =
            std::array::from_fn(|i| (tau * (x[i] - self.flow[i] * t)).sin_cos());
        let rho = self.rho0 + dot(self.density_amplitudes, [sc[0].0, sc[1].1, sc[2].0]);
        let b: Vec3 = std::array::from_fn(|i| {
            self.mean[i]
                + self.potential_amplitude * tau * sc[i].0 * (sc[(i + 1) % 3].1 - sc[(i + 2) % 3].1)
        });
        let mag = 0.5 * dot(b, b);
        let pt = self.pressure + mag;
        let energy =
            self.pressure / (self.gamma - 1.) + 0.5 * rho * dot(self.flow, self.flow) + mag;
        let vn = dot(self.flow, n);
        let bn = dot(b, n);
        let relative = vn - wn;
        let mut out = [0.; 9];
        out[0] = area;
        out[1] = area * rho * relative;
        for k in 0..3 {
            out[2 + k] = area * (rho * self.flow[k] * relative + pt * n[k] - bn * b[k]);
            // The frame is Vref=v; -Bn*v and +Bn*Vref cancel identically.
            out[6 + k] = area * relative * b[k];
        }
        out[5] = area * (energy * relative + pt * vn - bn * dot(self.flow, b));
        if !out.into_iter().all(f64::is_finite) || rho <= 0. {
            return Err("nonfinite analytic face flux");
        }
        Ok(out)
    }
}

/// Integral of |linear interpolant| divided by its interval duration.
pub fn mean_absolute_linear(a: f64, b: f64) -> f64 {
    let (x, y) = (a.abs(), b.abs());
    if x == y {
        return if a == b { x } else { 0.5 * x };
    }
    // Divide by an exact power of two before either adding or squaring.
    // For subnormals the smallest normal power still keeps the squares normal.
    const EXPONENT_BITS: u64 = 0x7ff0_0000_0000_0000;
    let scale = f64::from_bits(x.max(y).to_bits() & EXPONENT_BITS).max(f64::MIN_POSITIVE);
    let (u, v) = (x / scale, y / scale);
    let mean = if x == 0. || y == 0. || a.is_sign_negative() == b.is_sign_negative() {
        0.5 * (u + v)
    } else {
        // The two triangles at a crossing have total area (u²+v²)/(2(u+v)).
        (u * u + v * v) / (2. * (u + v))
    };
    scale * mean
}

#[derive(Default)]
pub struct Exchange {
    pub signed: [f64; 9],
    pub absolute: [f64; 9],
}
impl Exchange {
    pub fn advance(&mut self, h: f64, a: [f64; 9], b: [f64; 9]) -> Result<(), &'static str> {
        if !h.is_finite() || h <= 0. || a[0] < 0. || b[0] < 0. {
            return Err("invalid face integration interval");
        }
        for i in 0..9 {
            self.signed[i] += h * (0.5 * a[i] + 0.5 * b[i]);
            self.absolute[i] += h * mean_absolute_linear(a[i], b[i]);
            if !(self.signed[i].is_finite() && self.absolute[i].is_finite()) {
                return Err("nonfinite integrated face exchange");
            }
        }
        Ok(())
    }
}
