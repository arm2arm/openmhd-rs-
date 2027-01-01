//! Opt-in thermal physics for source-enabled expanding volumes.
//! The opening composition selects one model for the entire G3 solve,
//! including phase decisions and trial steps. No extrapolation or fallback.
use super::{Background, CosmicError};
use galaxy_ism::{
    IsmError,
    cooling::{CoolingModel, Exchange, Primordial},
    cooling_table::{Axes, BoundCooling, CoolingTable},
};
use sha2::{Digest, Sha256};
use std::sync::Arc;

/// Experimental ordinary-gas target for a pressure match at each source epoch.
/// These choices use the direct primordial network, including the signed CMB term.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PressureMatch {
    /// Fully ionized H/He at 10⁴ K.
    Ionized,
    /// H/He ionization from the local network at 10⁴ K.
    Atomic,
}

impl PressureMatch {
    fn label(self) -> &'static str {
        match self {
            Self::Ionized => "ionized-1e4-endpoint",
            Self::Atomic => "atomic-1e4-endpoint",
        }
    }
}

/// Immutable source configuration. Direct primordial cooling is the default.
#[derive(Clone, Default)]
pub struct ThermalHistory {
    pub(super) uv: Background,
    lookup: Option<Arc<Lookup>>,
    pub(super) pressure: Option<PressureMatch>,
}

struct Lookup {
    table: CoolingTable,
    selection: Selection,
    identity: [u8; 32],
}

#[derive(Clone, Copy, PartialEq)]
enum Selection {
    Opening,
    Passive,
    ColdCarbon,
}

impl From<Background> for ThermalHistory {
    fn from(uv: Background) -> Self {
        Self {
            uv,
            ..Self::default()
        }
    }
}

impl ThermalHistory {
    /// Use a moving pressure threshold with direct primordial rates. Keep the
    /// wind reservation in the thermal closure. No cooling table is selected.
    pub fn pressure_matched(uv: Background, target: PressureMatch) -> Self {
        Self {
            uv,
            lookup: None,
            pressure: Some(target),
        }
    }

    /// The legacy fixed calibration leaves both restart formats unchanged.
    pub fn pressure_identity(&self) -> Option<[u8; 32]> {
        let target = self.pressure?;
        let mut hash = Sha256::new();
        hash.update(b"C3join01/direct-primordial/wind-thermal/");
        hash.update(target.label().as_bytes());
        hash.update(self.uv.identity());
        Some(hash.finalize().into())
    }

    /// Bind the heating rates and pressure rule together for the box driver.
    pub fn radiation_receipt(&self) -> Option<String> {
        let Some(target) = self.pressure else {
            return self.uv.receipt();
        };
        let rates = self
            .uv
            .receipt()
            .unwrap_or_else(|| "zero-uv cmb-once".into());
        let hash = self.pressure_identity()?;
        Some(format!(
            "C3join01 {} {:x} {}",
            target.label(),
            <sha2::digest::Output<Sha256>>::from(hash),
            rates.trim_end_matches(" ionized-zero-z0")
        ))
    }

    /// Resolve each cell's opening metal mass fraction with the supplied table.
    pub fn tabulated(uv: Background, table: CoolingTable) -> Result<Self, CosmicError> {
        Self::new(uv, table, Selection::Opening)
    }

    /// Matched H/He control. Track metals but omit their effect on rates.
    /// The caller specifies the full physical grid, including its cold/hot ends.
    pub fn primordial(uv: Background, axes: Axes) -> Result<Self, CosmicError> {
        let table = CoolingTable::primordial(axes, uv.identity(), |z| {
            uv.rates_at((1. + z).recip())
                .map_err(|_| IsmError::InvalidInput("tabulated UV epoch"))
        })
        .map_err(|_| CosmicError::Setup("failed primordial cooling grid"))?;
        Self::new(uv, table, Selection::Passive)
    }

    /// Atomic [C II] experiment with zero ionizing UV, 0 ≤ z ≤ 63.
    /// Exactly pristine gas retains the direct primordial model. Every
    /// positive Z is a carbon-12 mass fraction held singly ionized. Its
    /// gas must be optically thin, free of clouds and below the G3 density
    /// threshold. The caller must justify the column and fixed ionization.
    /// See [CoolingTable::cold_carbon] for the reaction model and limits.
    ///
    /// Unsupported enriched states, including after advection, enrichment
    /// or feedback, reject the step. No transition to a hot metal model.
    pub fn cold_carbon(uv: Background) -> Result<Self, CosmicError> {
        if uv.identity() != [0; 32] {
            return Err(CosmicError::Setup("atomic carbon requires zero UV"));
        }
        let table = CoolingTable::cold_carbon(Self::cold_carbon_axes())
            .map_err(|_| CosmicError::Setup("failed atomic carbon grid"))?;
        Self::new(uv, table, Selection::ColdCarbon)
    }

    /// Reproduce the grid used by [Self::cold_carbon]. Its upper density
    /// and the configured G3 threshold are independent bounds.
    pub fn cold_carbon_axes() -> Axes {
        let mut temperatures = (0..=76)
            .map(|i| 100. * libm::pow(1.04, f64::from(i)))
            .collect::<Vec<_>>();
        temperatures.push(2000.);
        Axes {
            densities: vec![1e-26, 1e-25, 1e-24, 1e-23, 1e-22, 2e-22],
            temperatures,
            redshifts: (0..=126).map(|i| f64::from(i) / 2.).collect(),
            metallicities: vec![0., 0.001, 0.002, 0.003],
        }
    }

    /// Only opening-Z tables query the advected abundance directly. Their
    /// validated metallicity axis is closed and always starts at zero.
    pub(super) fn opening_metal_limit(&self) -> Option<f64> {
        let grid = self.lookup.as_ref()?;
        if grid.selection != Selection::Opening {
            return None;
        }
        grid.table.axes().metallicities.last().copied()
    }

    pub(super) fn requires_atomic_gas(&self) -> bool {
        self.lookup
            .as_ref()
            .is_some_and(|t| t.selection == Selection::ColdCarbon)
    }

    /// Public, narrow control for continuations near z = 4. The two grids
    /// vary spatial density and temperature sampling, holding z nodes fixed.
    pub fn z4_control(uv: Background, fine: bool) -> Result<Self, CosmicError> {
        let scale = if fine { 2 } else { 1 };
        let axis = |min: i32, max: i32, per: i32| {
            let count = scale * per;
            (min * count..=max * count)
                .map(|i| libm::exp10(f64::from(i) / f64::from(count)))
                .collect::<Vec<_>>()
        };
        let axes = Axes {
            densities: axis(-34, -16, 8),
            temperatures: axis(-2, 10, 24),
            redshifts: (155..=160).map(|i| f64::from(i) / 40.).collect(),
            metallicities: vec![0.],
        };
        Self::primordial(uv, axes)
    }

    fn new(uv: Background, table: CoolingTable, selection: Selection) -> Result<Self, CosmicError> {
        if table.provenance().uv_identity != uv.identity() {
            return Err(CosmicError::Setup(
                "incompatible radiation and cooling table",
            ));
        }
        let z = &table.axes().redshifts;
        let first = (1. + z[z.len() - 1]).recip();
        let last = (1. + z[0]).recip();
        uv.rates_at(first)
            .map_err(|_| CosmicError::Setup("invalid cooling grid epoch"))?;
        if uv
            .dark_through()
            .is_some_and(|onset| first <= onset && onset < last)
        {
            return Err(CosmicError::Setup("cooling grid straddles the UV switch"));
        }
        let mut hash = Sha256::new();
        if selection == Selection::ColdCarbon {
            hash.update(b"C3tab002/pristine-direct/positive-Cplus/ordinary-only/no-shielding/ionized-zero-z0/");
        } else {
            hash.update(b"C3tab001/opening-Z/no-extrapolation/no-shielding/ionized-zero-z0/");
            hash.update([u8::from(selection == Selection::Passive)]);
        }
        hash.update(table.identity());
        let lookup = Lookup {
            table,
            selection,
            identity: hash.finalize().into(),
        };
        Ok(Self {
            uv,
            lookup: Some(Arc::new(lookup)),
            pressure: None,
        })
    }

    /// Unchanged direct histories carry no table prefix in their checkpoints.
    pub fn table_identity(&self) -> Option<[u8; 32]> {
        self.lookup.as_ref().map(|t| t.identity)
    }

    /// Only public identifiers. A restart regenerates or reloads the table.
    pub fn table_receipt(&self) -> Option<String> {
        let t = self.lookup.as_ref()?;
        let policy = match t.selection {
            Selection::Opening => "C3tab001 opening-Z",
            Selection::Passive => "C3tab001 passive-Z",
            Selection::ColdCarbon => "C3tab002 pristine-direct-positive-Cplus-ordinary-only",
        };
        let hex = |v: [u8; 32]| format!("{:x}", <sha2::digest::Output<Sha256>>::from(v));
        Some(format!(
            "{policy} {} {} {} no-extrapolation no-shielding ionized-zero-z0",
            hex(t.table.identity()),
            hex(self.uv.identity()),
            hex(t.identity)
        ))
    }

    pub(super) fn check(&self, a: f64) -> Result<(), CosmicError> {
        self.uv
            .rates_at(a)
            .map_err(|_| CosmicError::Setup("invalid starting UV epoch"))?;
        if let Some(t) = &self.lookup {
            t.table
                .bind(self.uv.identity(), a.recip() - 1., 0.)
                .map_err(|_| CosmicError::Setup("outside cooling table epochs"))?;
        }
        Ok(())
    }

    pub(super) fn epoch(&self, a: f64, hot: bool) -> Result<Epoch<'_>, CosmicError> {
        let z = a.recip() - 1.;
        if let Some(t) = &self.lookup
            && t.selection != Selection::ColdCarbon
        {
            return Ok(Epoch::Table(
                &t.table,
                self.uv.identity(),
                z,
                t.selection == Selection::Passive,
            ));
        }
        let rates = self
            .uv
            .rates_at(a)
            .map_err(|_| CosmicError::Setup("invalid UV epoch"))?;
        let direct = Primordial::new(rates, z)
            .map_err(|_| CosmicError::Setup("invalid radiation epoch"))?
            .with_cold_gas();
        let direct = if hot { direct.with_hot_gas() } else { direct };
        if let Some(t) = &self.lookup {
            self.check(a)?;
            return Ok(Epoch::Carbon(&t.table, z, direct));
        }
        Ok(Epoch::Direct(direct))
    }
}

pub(super) enum Epoch<'a> {
    Direct(Primordial),
    Table(&'a CoolingTable, [u8; 32], f64, bool),
    Carbon(&'a CoolingTable, f64, Primordial),
}

impl Epoch<'_> {
    pub(super) fn bind(&self, fraction: f64) -> Result<Model<'_>, IsmError> {
        match self {
            Self::Direct(model) => Ok(Model::Direct(*model)),
            Self::Carbon(_, _, model) if fraction == 0. => Ok(Model::Direct(*model)),
            Self::Carbon(table, z, _) => table
                .bind([0; 32], *z, fraction)
                .map(Model::Bound)
                .map_err(|_| IsmError::InvalidInput("unsupported carbon abundance")),
            Self::Table(table, uv, z, passive) => table
                .bind(*uv, *z, if *passive { 0. } else { fraction })
                .map(Model::Bound)
                .map_err(|_| IsmError::InvalidInput("unsupported cooling epoch or metallicity")),
        }
    }
}

pub(super) enum Model<'a> {
    Direct(Primordial),
    Bound(BoundCooling<'a>),
}

impl CoolingModel for Model<'_> {
    fn exchange(&self, density: f64, energy: f64) -> Result<Exchange, IsmError> {
        match self {
            Self::Direct(model) => model.exchange(density, energy),
            Self::Bound(model) => model.exchange(density, energy),
        }
    }

    fn energy(&self, density: f64, temperature: f64) -> Result<f64, IsmError> {
        match self {
            Self::Direct(model) => model.energy(density, temperature),
            Self::Bound(model) => model.energy(density, temperature),
        }
    }
}
