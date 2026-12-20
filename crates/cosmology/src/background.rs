use crate::{Error, positive};
use std::f64::consts::PI;

/// H0 in inverse time and G in length³/(mass time²) in the box's units.
#[derive(Clone, Copy, Debug)]
pub struct FlatLambdaCdm {
    hubble_today: f64,
    omega_matter: f64,
    gravitational_constant: f64,
    mean_density_today: f64,
}

impl FlatLambdaCdm {
    pub(crate) fn parameters(self) -> [f64; 3] {
        [
            self.hubble_today,
            self.omega_matter,
            self.gravitational_constant,
        ]
    }

    /// Flat matter + Lambda background. Omega_m = 1 is the EdS limit.
    pub fn new(
        hubble_today: f64,
        omega_matter: f64,
        gravitational_constant: f64,
    ) -> Result<Self, Error> {
        positive(hubble_today, "Hubble constant")?;
        positive(gravitational_constant, "gravitational constant")?;
        if !(0.0 < omega_matter && omega_matter <= 1.0) {
            return Err(Error::Invalid(
                "matter density parameter in a flat background",
            ));
        }
        let mean_density_today = positive(
            3.0 * omega_matter * hubble_today.powi(2) / (8.0 * PI * gravitational_constant),
            "mean matter density today",
        )?;
        Ok(Self {
            hubble_today,
            omega_matter,
            gravitational_constant,
            mean_density_today,
        })
    }

    pub fn gravitational_constant(self) -> f64 {
        self.gravitational_constant
    }

    pub fn mean_density_today(self) -> f64 {
        self.mean_density_today
    }

    pub fn hubble(self, a: f64) -> Result<f64, Error> {
        positive(a, "scale factor")?;
        let expansion = self.omega_matter * a.recip().powi(3) + (1.0 - self.omega_matter);
        positive(self.hubble_today * expansion.sqrt(), "Hubble rate")
    }

    /// (first kick, full drift, last kick), for dx/da = q/(a³ H), dq/da = g/(a² H).
    pub fn step_factors(self, a_start: f64, a_end: f64) -> Result<(f64, f64, f64), Error> {
        let start = positive(a_start, "starting scale factor")?.ln();
        let end = positive(a_end, "ending scale factor")?.ln();
        self.log_step_factors(start, end)
    }

    pub(crate) fn log_step_factors(self, start: f64, end: f64) -> Result<(f64, f64, f64), Error> {
        let midpoint = (start + end) / 2.0;
        if !(start < midpoint && midpoint < end) {
            return Err(Error::Invalid("advancing scale factor interval"));
        }
        let (before_drift, before_kick) = self.integrate(start, midpoint)?;
        let (after_drift, after_kick) = self.integrate(midpoint, end)?;
        Ok((
            before_kick,
            positive(before_drift + after_drift, "drift integral")?,
            after_kick,
        ))
    }

    fn integrate(self, start: f64, end: f64) -> Result<(f64, f64), Error> {
        // Paired nodes and weights of eight-point Gauss–Legendre quadrature.
        const RULE: [(f64, f64); 4] = [
            (0.183_434_642_495_649_8, 0.362_683_783_378_362),
            (0.525_532_409_916_329, 0.313_706_645_877_887_3),
            (0.796_666_477_413_626_7, 0.222_381_034_453_374_5),
            (0.960_289_856_497_536_3, 0.101_228_536_290_376_3),
        ];
        // In ln(a) the integrands are 1/(a² H) and 1/(a H), respectively.
        let segments = (end - start).ceil() as usize;
        let width = (end - start) / segments as f64;
        let mut drift = 0.0;
        let mut kick = 0.0;
        for i in 0..segments {
            let center = start + (i as f64 + 0.5) * width;
            let half = 0.5 * width;
            for (node, weight) in RULE {
                for log_a in [center - half * node, center + half * node] {
                    let a = log_a.exp();
                    let scaled = half * weight / (a * self.hubble(a)?);
                    kick += scaled;
                    drift += scaled / a;
                }
            }
        }
        Ok((
            positive(drift, "drift integral")?,
            positive(kick, "kick integral")?,
        ))
    }
}
