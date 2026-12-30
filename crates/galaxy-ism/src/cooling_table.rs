//! Rectilinear, optically thin rate tables for the one-cell source solver.
//!
//! All axes and stored fields use physical SI units. Interpolate the gross
//! channels (including UV heating) separately. The table excludes Compton
//! exchange with the CMB. The caller binds a single redshift and abundance
//! per source solve and must bind again when either changes. The optional
//! [CoolingTable::cold_carbon] line responds to CMB photons separately.

use crate::{
    IsmError,
    cooling::{COLDEST_EXTENDED, CoolingModel, Exchange, HOTTEST_EXTENDED, microwave_loss},
};
use sha2::{Digest, Sha256};

mod carbon;
mod generate;

#[cfg(test)]
mod tests;

/// Errors never contain excerpts from an input table or UV history.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TableError {
    MissingProvenance,
    InvalidAxis(&'static str),
    WrongSize,
    InvalidSample,
    NonIncreasingEnergy,
    IncompatibleUv,
    WrongTable,
    Outside(&'static str),
    UnresolvedEnergy,
    Generation,
}

impl std::fmt::Display for TableError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "gas cooling table: {self:?}")
    }
}

impl std::error::Error for TableError {}

/// Source and material conventions enter the table digest alongside the
/// complete numerical payload. Use a public identifier, never a private path.
#[derive(Clone)]
pub struct Provenance {
    pub model: String,
    pub version: String,
    pub usage: String,
    pub composition: String,
    /// Complete radiation history identity. Zero denotes **no** UV.
    pub uv_identity: [u8; 32],
}

/// Strictly increasing axes. A single metallicity of zero is allowed for
/// a primordial control. Every other axis requires at least two nodes.
#[derive(Clone)]
pub struct Axes {
    /// Proper gas mass density, kg/m³.
    pub densities: Vec<f64>,
    /// Gas temperature, K.
    pub temperatures: Vec<f64>,
    /// Radiation and CMB redshift.
    pub redshifts: Vec<f64>,
    /// Mass fraction in elements heavier than helium, starting at zero.
    pub metallicities: Vec<f64>,
}

impl Axes {
    fn ordered(&self) -> [&[f64]; 4] {
        [
            &self.redshifts,
            &self.metallicities,
            &self.densities,
            &self.temperatures,
        ]
    }

    fn count(&self) -> Result<usize, TableError> {
        let mut count = 1_usize;
        for (axis, name) in
            self.ordered()
                .into_iter()
                .zip(["redshift", "metallicity", "density", "temperature"])
        {
            if axis.is_empty()
                || (axis.len() == 1 && name != "metallicity")
                || axis.iter().any(|x| !x.is_finite())
                || axis.windows(2).any(|p| p[0] >= p[1])
            {
                return Err(TableError::InvalidAxis(name));
            }
            count = count.checked_mul(axis.len()).ok_or(TableError::WrongSize)?;
        }
        if self.redshifts[0] < 0. {
            return Err(TableError::InvalidAxis("redshift"));
        }
        if self.metallicities[0] != 0. || self.metallicities.last().unwrap() > &1. {
            return Err(TableError::InvalidAxis("metallicity"));
        }
        if self.densities[0] <= 0. {
            return Err(TableError::InvalidAxis("density"));
        }
        if self.temperatures[0] < COLDEST_EXTENDED
            || self.temperatures.last().unwrap() > &HOTTEST_EXTENDED
        {
            return Err(TableError::InvalidAxis("temperature"));
        }
        Ok(count)
    }
}

/// One table node. All rates are proper volume densities per time.
/// Do not include CMB exchange or net the two radiation channels.
#[derive(Clone, Copy, PartialEq)]
pub struct Sample {
    /// Specific thermal energy, J/kg. Strictly increasing with temperature.
    pub energy: f64,
    /// Free electrons per m³, including those from metals.
    pub electrons: f64,
    /// Gross emission in W/m³.
    pub cooling: f64,
    /// Gross UV heating in W/m³, zero for a zero-UV history.
    pub heating: f64,
}

impl Sample {
    fn fields(self) -> [f64; 4] {
        [self.energy, self.electrons, self.cooling, self.heating]
    }

    fn mix(self, b: Self, w: f64) -> Self {
        Self {
            energy: mix(self.energy, b.energy, w),
            electrons: mix(self.electrons, b.electrons, w),
            cooling: mix(self.cooling, b.cooling, w),
            heating: mix(self.heating, b.heating, w),
        }
    }
}

/// Interpolated state including the separate signed radiation terms.
#[derive(Clone, Copy)]
pub struct Evaluation {
    pub sample: Sample,
    pub temperature: f64,
    /// Compton exchange in W/m³. Positive for cooling.
    pub microwave: f64,
    /// Net [C II] exchange including CMB pumping in W/m³, positive for
    /// cooling. Zero unless using [CoolingTable::cold_carbon].
    pub carbon_line: f64,
}

impl Evaluation {
    pub fn exchange(&self) -> Exchange {
        Exchange {
            cooling: self.sample.cooling + self.microwave.max(0.) + self.carbon_line.max(0.),
            heating: self.sample.heating + (-self.microwave).max(0.) + (-self.carbon_line).max(0.),
            temperature: self.temperature,
        }
    }
}

/// Immutable after construction. Share a single table among local workers.
///
/// Array order is [redshift][metallicity][density][temperature], with
/// temperature contiguous. Identity is independent of the owner layout.
pub struct CoolingTable {
    axes: Axes,
    samples: Vec<Sample>,
    carbon: Option<Vec<f64>>,
    provenance: Provenance,
    identity: [u8; 32],
}

impl CoolingTable {
    /// Validate every node before exposing the first query. Physical inputs
    /// should also pass [Self::verify] against an independent pinned receipt.
    pub fn new(
        axes: Axes,
        samples: Vec<Sample>,
        provenance: Provenance,
    ) -> Result<Self, TableError> {
        if axes.count()? != samples.len() {
            return Err(TableError::WrongSize);
        }
        let mut digest = Sha256::new();
        digest.update(
            b"openmhd-cooling-v1/linear-z-Z-rho-T/optically-thin/SI/u-ne-C-Huv/CMB-Cen-2.72548",
        );
        digest.update(provenance.uv_identity);
        for label in [
            &provenance.model,
            &provenance.version,
            &provenance.usage,
            &provenance.composition,
        ] {
            if label.trim().is_empty() {
                return Err(TableError::MissingProvenance);
            }
            digest.update((label.len() as u64).to_le_bytes());
            digest.update(label.as_bytes());
        }
        for axis in axes.ordered() {
            digest.update((axis.len() as u64).to_le_bytes());
            for value in axis {
                digest.update(value.to_le_bytes());
            }
        }
        for column in samples.chunks_exact(axes.temperatures.len()) {
            let mut last = 0.;
            for sample in column {
                for value in sample.fields() {
                    if !value.is_finite() || value < 0. {
                        return Err(TableError::InvalidSample);
                    }
                    digest.update(value.to_le_bytes());
                }
                if sample.energy <= last {
                    return Err(TableError::NonIncreasingEnergy);
                }
                if provenance.uv_identity == [0; 32] && sample.heating != 0. {
                    return Err(TableError::IncompatibleUv);
                }
                last = sample.energy;
            }
        }
        Ok(Self {
            axes,
            samples,
            carbon: None,
            provenance,
            identity: digest.finalize().into(),
        })
    }

    pub fn provenance(&self) -> &Provenance {
        &self.provenance
    }

    pub fn axes(&self) -> &Axes {
        &self.axes
    }

    /// SHA-256 of the canonical table and versioned model choices.
    pub fn identity(&self) -> [u8; 32] {
        self.identity
    }

    /// Compare to a trusted input digest or the table identifier saved with
    /// a checkpoint. Do this before committing a source-state change.
    pub fn verify(&self, expected: [u8; 32]) -> Result<(), TableError> {
        if self.identity != expected {
            return Err(TableError::WrongTable);
        }
        Ok(())
    }

    /// Use the same UV history as the generator. Every lookup is inside
    /// closed table bounds, with no tolerance, floors or extrapolation.
    pub fn bind(
        &self,
        uv_identity: [u8; 32],
        redshift: f64,
        metallicity: f64,
    ) -> Result<BoundCooling<'_>, TableError> {
        if uv_identity != self.provenance.uv_identity {
            return Err(TableError::IncompatibleUv);
        }
        Ok(BoundCooling {
            table: self,
            redshift,
            metallicity,
            z: Location::on(&self.axes.redshifts, redshift, "redshift")?,
            metals: Location::on(&self.axes.metallicities, metallicity, "metallicity")?,
        })
    }
}

/// Measure the weight at the right node in untransformed coordinates.
#[derive(Clone, Copy)]
struct Location {
    left: usize,
    right: usize,
    weight: f64,
}

impl Location {
    fn on(axis: &[f64], x: f64, field: &'static str) -> Result<Self, TableError> {
        Self::find(axis.len(), x, field, |i| axis[i])
    }

    fn find(
        len: usize,
        x: f64,
        field: &'static str,
        at: impl Fn(usize) -> f64,
    ) -> Result<Self, TableError> {
        let (mut left, mut right) = (0, len - 1);
        if !x.is_finite() || x < at(left) || x > at(right) {
            return Err(TableError::Outside(field));
        }
        if left == right {
            return Ok(Self {
                left,
                right,
                weight: 0.,
            });
        }
        while right - left > 1 {
            let middle = left + (right - left) / 2;
            if at(middle) <= x {
                left = middle;
            } else {
                right = middle;
            }
        }
        let (a, b) = (at(left), at(right));
        if b <= a || (left > 0 && x == a && at(left - 1) >= x) {
            return Err(TableError::UnresolvedEnergy);
        }
        Ok(Self {
            left,
            right,
            weight: (x - a) / (b - a),
        })
    }

    fn blend<T>(self, at: impl Fn(usize) -> T, combine: fn(T, T, f64) -> T) -> T {
        if self.weight == 0. {
            at(self.left)
        } else if self.weight == 1. {
            at(self.right)
        } else {
            combine(at(self.left), at(self.right), self.weight)
        }
    }
}

fn mix(a: f64, b: f64, w: f64) -> f64 {
    if w <= 0.5 {
        a + w * (b - a)
    } else {
        b + (1. - w) * (a - b)
    }
}

/// One epoch and abundance of a gas element. Rebind for a changed epoch
/// or composition. Calls do not mutate a cache or use rank-local options.
#[derive(Clone, Copy)]
pub struct BoundCooling<'a> {
    table: &'a CoolingTable,
    redshift: f64,
    metallicity: f64,
    z: Location,
    metals: Location,
}

impl BoundCooling<'_> {
    /// Interpolate at one temperature index before blending in T. The
    /// resulting piecewise-linear u(T) has the same knots in both directions.
    fn column<T: Copy>(
        &self,
        rho: Location,
        temperature: usize,
        values: &[T],
        combine: fn(T, T, f64) -> T,
    ) -> T {
        let axes = &self.table.axes;
        self.z.blend(
            |i| {
                self.metals.blend(
                    |j| {
                        let slab = (i * axes.metallicities.len() + j) * axes.densities.len();
                        rho.blend(
                            |k| values[(slab + k) * axes.temperatures.len() + temperature],
                            combine,
                        )
                    },
                    combine,
                )
            },
            combine,
        )
    }

    fn at(
        &self,
        density: f64,
        rho: Location,
        t: Location,
        temperature: f64,
    ) -> Result<Evaluation, TableError> {
        let sample = t.blend(
            |index| self.column(rho, index, &self.table.samples, Sample::mix),
            Sample::mix,
        );
        let carbon_line = match &self.table.carbon {
            Some(values) if self.metallicity > 0. => {
                let factor = t.blend(|index| self.column(rho, index, values, mix), mix);
                carbon::loss(
                    factor,
                    density,
                    self.metallicity,
                    temperature,
                    self.redshift,
                )
            }
            _ => 0.,
        };
        let result = Evaluation {
            sample,
            temperature,
            carbon_line,
            microwave: microwave_loss(sample.electrons, self.redshift, temperature),
        };
        let rates = result.exchange();
        if !result.microwave.is_finite()
            || !carbon_line.is_finite()
            || !rates.cooling.is_finite()
            || !rates.heating.is_finite()
        {
            return Err(TableError::InvalidSample);
        }
        Ok(result)
    }

    pub fn evaluate(&self, density: f64, temperature: f64) -> Result<Evaluation, TableError> {
        let axes = &self.table.axes;
        let rho = Location::on(&axes.densities, density, "density")?;
        let t = Location::on(&axes.temperatures, temperature, "temperature")?;
        self.at(density, rho, t, temperature)
    }

    pub fn from_energy(&self, density: f64, energy: f64) -> Result<Evaluation, TableError> {
        let axes = &self.table.axes;
        let rho = Location::on(&axes.densities, density, "density")?;
        let temperatures = &axes.temperatures;
        let t = Location::find(temperatures.len(), energy, "energy", |i| {
            self.column(rho, i, &self.table.samples, Sample::mix).energy
        })?;
        let temperature = mix(temperatures[t.left], temperatures[t.right], t.weight);
        self.at(density, rho, t, temperature)
    }
}

impl CoolingModel for BoundCooling<'_> {
    fn exchange(&self, density: f64, energy: f64) -> Result<Exchange, IsmError> {
        match self.from_energy(density, energy) {
            Ok(state) => Ok(state.exchange()),
            Err(TableError::Outside("energy")) => {
                Err(IsmError::OutsideRateDomain { density, energy })
            }
            Err(_) => Err(IsmError::InvalidInput("tabulated gas exchange")),
        }
    }

    fn energy(&self, density: f64, temperature: f64) -> Result<f64, IsmError> {
        self.evaluate(density, temperature)
            .map(|s| s.sample.energy)
            .map_err(|_| IsmError::InvalidInput("tabulated gas state"))
    }
}
