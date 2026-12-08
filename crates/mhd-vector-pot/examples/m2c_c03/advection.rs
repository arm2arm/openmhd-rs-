//! The F02 compact fields as the C03 coupled field-advection fixture.
//!
//! The registered sphere and `tube_z` potentials (amplitude 1e-3, zero imposed
//! field) sit in uniform gas with density and pressure one that moves with the
//! F02 flow. The initial potential seed is the point potential at the cell
//! centroid. The projection target is read from the independent F02 interval
//! evaluator (`benchmarks/m2/c03/f02_targets.py`) rather than recomputed here.
use mhd_core::dot;
use mhd_vector_pot::moving3::Result;
use moving_mesh::three_d::{Vec3, operator_mesh::CellId};
use std::collections::BTreeMap;
use std::path::Path;

pub const AMPLITUDE: f64 = 1e-3;
pub const FLOW: Vec3 = [1., 0.5, -0.25];
const SPHERE_RADIUS: f64 = 0.2;
const TUBE_RADIUS: f64 = 0.3;
const TARGET_SCHEMA: &str = "openmhd-c03-f02-targets-v1";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AdvectedField {
    Sphere,
    TubeZ,
}

impl AdvectedField {
    pub fn select(name: &str) -> Result<Self> {
        match name {
            "c03-field-advection-v1:sphere" => Ok(Self::Sphere),
            "c03-field-advection-v1:tube_z" => Ok(Self::TubeZ),
            _ => Err(concat!(
                "expected periodic-blast-v1, periodic-orszag-tang-v1, ",
                "c03-field-advection-v1:sphere or c03-field-advection-v1:tube_z"
            )
            .into()),
        }
    }

    fn label(self) -> &'static str {
        match self {
            Self::Sphere => "sphere",
            Self::TubeZ => "tube_z",
        }
    }

    /// The registered F02 point potential at time zero.
    pub fn potential(self, position: Vec3) -> Vec3 {
        // Nearest periodic displacement from the initial centre (1/2, 1/2, 1/2).
        let d = position.map(|x| {
            let v = x - 0.5;
            v - (v + 0.5).floor()
        });
        match self {
            Self::Sphere => {
                let s = dot(d, d) / (SPHERE_RADIUS * SPHERE_RADIUS);
                if s >= 1. {
                    return [0.; 3];
                }
                let amplitude = AMPLITUDE * (1. - s).powi(4);
                let norm = 14_f64.sqrt();
                [1., 2., 3.].map(|e| amplitude * (e / norm))
            }
            Self::TubeZ => {
                let squared = d[0] * d[0] + d[1] * d[1];
                if squared >= TUBE_RADIUS * TUBE_RADIUS {
                    return [0.; 3];
                }
                // The rationalized form of R - r used by the F02 point evaluator.
                let amplitude = AMPLITUDE * (TUBE_RADIUS * TUBE_RADIUS - squared)
                    / (TUBE_RADIUS + squared.sqrt());
                [0., 0., amplitude]
            }
        }
    }
}

/// Midpoints of the independent F02 cell-average intervals on the initial cells.
pub struct Targets {
    pub field: AdvectedField,
    pub n: u32,
    pub digest: [u8; 32],
    values: BTreeMap<CellId, Vec3>,
}

impl Targets {
    pub fn read(path: &Path) -> Result<Self> {
        let bytes = std::fs::read(path)?;
        let digest = mhd_io::digest(&[&bytes]);
        let text = std::str::from_utf8(&bytes)?;
        if !text.ends_with('\n') {
            return Err("incomplete F02 target file".into());
        }
        let mut lines = text.lines();
        let header: Vec<_> = lines.next().unwrap_or_default().split(' ').collect();
        let [schema, field, side] = header.as_slice() else {
            return Err("expected the F02 target header".into());
        };
        let field = AdvectedField::select(&format!("c03-field-advection-v1:{field}"))?;
        let n: u32 = side.parse()?;
        if *schema != TARGET_SCHEMA || ![8, 16, 32, 64].contains(&n) {
            return Err("unsupported F02 target schema or mesh".into());
        }
        let count = n.pow(3);
        let mut values = BTreeMap::new();
        for i in 0..count {
            let row: Vec<_> = lines.next().unwrap_or_default().split(' ').collect();
            let entity = format!("{:016x}{i:016x}", 303_u64);
            let [tag, owner, x, y, z] = row.as_slice() else {
                return Err("expected one F02 target per Cartesian cell".into());
            };
            if *tag != "CELL" || *owner != entity {
                return Err("F02 targets must list the canonical cells in order".into());
            }
            let mut target = [0.; 3];
            for (value, word) in target.iter_mut().zip([x, y, z]) {
                // Only the canonical lowercase form, as the Python writer emits.
                if word.len() != 16 || !word.bytes().all(|c| matches!(c, b'0'..=b'9' | b'a'..=b'f'))
                {
                    return Err("F02 targets are 16-digit binary64 words".into());
                }
                *value = f64::from_bits(u64::from_str_radix(word, 16)?);
                if !value.is_finite() {
                    return Err("nonfinite F02 target".into());
                }
            }
            values.insert(CellId::new(entity.parse()?), target);
        }
        if lines.next() != Some(format!("END {count}").as_str()) || lines.next().is_some() {
            return Err("F02 target inventory must close after the last cell".into());
        }
        Ok(Self {
            field,
            n,
            digest,
            values,
        })
    }

    pub fn check(&self, field: Option<AdvectedField>, n: u32) -> Result<()> {
        if field != Some(self.field) || n != self.n {
            return Err("the F02 targets belong to a different field or mesh".into());
        }
        Ok(())
    }

    pub fn get(&self, id: CellId) -> Result<Vec3> {
        self.values
            .get(&id)
            .copied()
            .ok_or_else(|| "missing F02 target".into())
    }

    /// The target digest recorded in headers and checkpoint identities.
    pub fn label(targets: Option<&Self>) -> String {
        match targets {
            None => String::from("-"),
            Some(t) => t
                .digest
                .iter()
                .fold(format!("{}:", t.field.label()), |mut text, b| {
                    text.push_str(&format!("{b:02x}"));
                    text
                }),
        }
    }
}
