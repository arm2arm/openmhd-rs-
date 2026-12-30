//! Opt-in thermal physics for source-enabled expanding volumes.
//! Table lookup replaces the direct rates for the entire G3 solve, including
//! its phase decisions and trial steps. No extrapolation or fallback.
use super::{Background, CosmicError};
use galaxy_ism::{
    IsmError,
    cooling::{CoolingModel, Exchange, Primordial},
    cooling_table::{Axes, BoundCooling, CoolingTable},
};
use sha2::{Digest, Sha256};
use std::sync::Arc;

/// Immutable source configuration. Direct primordial cooling is the default.
#[derive(Clone, Default)]
pub struct ThermalHistory {
    pub(super) uv: Background,
    lookup: Option<Arc<Lookup>>,
}

struct Lookup {
    table: CoolingTable,
    passive: bool,
    identity: [u8; 32],
}

impl From<Background> for ThermalHistory {
    fn from(uv: Background) -> Self {
        Self { uv, lookup: None }
    }
}

impl ThermalHistory {
    /// Resolve each cell's opening metal mass fraction with the supplied table.
    pub fn tabulated(uv: Background, table: CoolingTable) -> Result<Self, CosmicError> {
        Self::new(uv, table, false)
    }

    /// Matched H/He control. Track metals but omit their effect on rates.
    /// The caller specifies the full physical grid, including its cold/hot ends.
    pub fn primordial(uv: Background, axes: Axes) -> Result<Self, CosmicError> {
        let table = CoolingTable::primordial(axes, uv.identity(), |z| {
            uv.rates_at((1. + z).recip())
                .map_err(|_| IsmError::InvalidInput("tabulated UV epoch"))
        })
        .map_err(|_| CosmicError::Setup("failed primordial cooling grid"))?;
        Self::new(uv, table, true)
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

    fn new(uv: Background, table: CoolingTable, passive: bool) -> Result<Self, CosmicError> {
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
        hash.update(b"C3tab001/opening-Z/no-extrapolation/no-shielding/ionized-zero-z0/");
        hash.update([u8::from(passive)]);
        hash.update(table.identity());
        let lookup = Lookup {
            table,
            passive,
            identity: hash.finalize().into(),
        };
        Ok(Self {
            uv,
            lookup: Some(Arc::new(lookup)),
        })
    }

    /// Unchanged direct histories carry no table prefix in their checkpoints.
    pub fn table_identity(&self) -> Option<[u8; 32]> {
        self.lookup.as_ref().map(|t| t.identity)
    }

    /// Only public identifiers. A restart regenerates or reloads the table.
    pub fn table_receipt(&self) -> Option<String> {
        let t = self.lookup.as_ref()?;
        let metal = if t.passive { "passive-Z" } else { "opening-Z" };
        let hex = |v: [u8; 32]| format!("{:x}", <sha2::digest::Output<Sha256>>::from(v));
        Some(format!(
            "C3tab001 {metal} {} {} {} no-extrapolation no-shielding ionized-zero-z0",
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
        if let Some(t) = &self.lookup {
            return Ok(Epoch::Table(&t.table, self.uv.identity(), z, t.passive));
        }
        let rates = self
            .uv
            .rates_at(a)
            .map_err(|_| CosmicError::Setup("invalid UV epoch"))?;
        let direct = Primordial::new(rates, z)
            .map_err(|_| CosmicError::Setup("invalid radiation epoch"))?
            .with_cold_gas();
        Ok(Epoch::Direct(if hot {
            direct.with_hot_gas()
        } else {
            direct
        }))
    }
}

pub(super) enum Epoch<'a> {
    Direct(Primordial),
    Table(&'a CoolingTable, [u8; 32], f64, bool),
}

impl Epoch<'_> {
    pub(super) fn bind(&self, fraction: f64) -> Result<Model<'_>, IsmError> {
        match self {
            Self::Direct(model) => Ok(Model::Direct(*model)),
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
