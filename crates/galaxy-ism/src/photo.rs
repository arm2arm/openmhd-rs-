//! Photoionization and photoheating by the ultraviolet background.
//!
//! The selected history is `fg20_treecool_eff_default.dat` of Faucher-Giguère
//! (2020). Its licence for redistribution is not verified, so the table is not
//! in this repository. The caller reads the file from a private place, and
//! [`UvTable::fg20`] accepts only the registered bytes. Neither the table nor
//! its rates implement `Debug`, so that they cannot reach a log by accident.

use libm::{exp10, log1p, log10, nextafter};
use sha2::{Digest, Sha256};

const FG20_BYTES: usize = 15_210;
const FG20_ROWS: usize = 195;
const FG20_STEPS_PER_UNIT: f64 = 200.0;
/// SHA-256 of the file, c6e6030be92c6965...
const FG20_SHA256: [u8; 32] = [
    0xc6, 0xe6, 0x03, 0x0b, 0xe9, 0x2c, 0x69, 0x65, 0xc0, 0x19, 0xc5, 0x39, 0x15, 0xf3, 0x16, 0x61,
    0x78, 0x2e, 0xb2, 0xca, 0xfe, 0xd0, 0x58, 0xcf, 0x96, 0x72, 0xb7, 0xef, 0xef, 0xc2, 0x4a, 0xaa,
];

/// Rates per atom for H I, He I and He II.
#[derive(Clone, Copy)]
pub struct PhotoRates {
    /// Ionizations per second.
    pub ionization: [f64; 3],
    /// Heating, erg per second.
    pub heating: [f64; 3],
}

impl PhotoRates {
    /// No ultraviolet background.
    pub const ZERO: Self = Self {
        ionization: [0.0; 3],
        heating: [0.0; 3],
    };

    /// Whether every rate is finite and not negative.
    pub fn is_valid(&self) -> bool {
        self.ionization
            .iter()
            .chain(&self.heating)
            .all(|rate| rate.is_finite() && *rate >= 0.0)
    }
}

/// Reasons for which a table or a query is refused. Records count from one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum UvError {
    /// The bytes are not the registered table.
    WrongTable,
    /// The bytes are not plain ASCII text.
    NotText,
    /// The table has the wrong number of rows.
    RowCount(usize),
    /// A row does not have seven columns.
    ColumnCount { record: usize },
    /// A row holds something else than a finite number.
    NotANumber { record: usize },
    /// The axis value of a row is not the registered one.
    Axis { record: usize },
    /// A rate is zero or negative.
    Rate { record: usize },
    /// The query lies outside the table.
    OutOfRange,
    /// The query is not a number.
    InvalidQuery,
}

impl std::fmt::Display for UvError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(formatter, "ultraviolet table: {self:?}")
    }
}

impl std::error::Error for UvError {}

/// Rates at a query and whether the query was one rounding step above the table.
pub struct UvSample {
    pub rates: PhotoRates,
    pub endpoint_rounded: bool,
}

/// Six rates on a uniform axis of `log10(1 + z)`.
pub struct UvTable {
    axis: Vec<f64>,
    rows: Vec<[f64; 6]>,
    last_redshift: f64,
}

impl UvTable {
    pub(crate) fn knots(&self) -> &[f64] {
        &self.axis
    }

    /// Reads the registered table of Faucher-Giguère (2020).
    pub fn fg20(bytes: &[u8]) -> Result<Self, UvError> {
        if bytes.len() != FG20_BYTES || Sha256::digest(bytes)[..] != FG20_SHA256 {
            return Err(UvError::WrongTable);
        }
        Self::parse(bytes, FG20_ROWS, FG20_STEPS_PER_UNIT)
    }

    /// Reads a made-up table for tests. It must not hold physical rates.
    pub fn synthetic(bytes: &[u8], rows: usize, steps_per_unit: f64) -> Result<Self, UvError> {
        Self::parse(bytes, rows, steps_per_unit)
    }

    fn parse(bytes: &[u8], expected: usize, steps_per_unit: f64) -> Result<Self, UvError> {
        if !bytes.is_ascii() {
            return Err(UvError::NotText);
        }
        let text = std::str::from_utf8(bytes).map_err(|_| UvError::NotText)?;
        let records: Vec<&str> = text
            .lines()
            .filter(|line| !line.trim().is_empty())
            .collect();
        if records.len() != expected || expected < 2 {
            return Err(UvError::RowCount(records.len()));
        }
        let (mut axis, mut rows) = (Vec::with_capacity(expected), Vec::with_capacity(expected));
        for (index, line) in records.iter().enumerate() {
            let record = index + 1;
            let mut values = [0.0; 7];
            let mut count = 0;
            for token in line.split_ascii_whitespace() {
                let value = token.parse::<f64>().ok().filter(|value| value.is_finite());
                let value = value.ok_or(UvError::NotANumber { record })?;
                if count < 7 {
                    values[count] = value;
                }
                count += 1;
            }
            if count != 7 {
                return Err(UvError::ColumnCount { record });
            }
            if values[0] != index as f64 / steps_per_unit {
                return Err(UvError::Axis { record });
            }
            if values[1..].iter().any(|rate| *rate <= 0.0) {
                return Err(UvError::Rate { record });
            }
            axis.push(values[0]);
            rows.push(std::array::from_fn(|column| values[column + 1]));
        }
        let last_redshift = exp10(axis[expected - 1]) - 1.0;
        Ok(Self {
            axis,
            rows,
            last_redshift,
        })
    }

    /// The rates of one row, exactly as printed.
    pub fn node(&self, index: usize) -> Result<PhotoRates, UvError> {
        self.rows.get(index).map(rates).ok_or(UvError::OutOfRange)
    }

    /// The largest redshift of the table.
    pub fn last_redshift(&self) -> f64 {
        self.last_redshift
    }

    /// Rates at `q = log10(1 + z)`: linear interpolation of `log10(rate)`.
    pub fn at_axis(&self, q: f64) -> Result<UvSample, UvError> {
        if !q.is_finite() {
            return Err(UvError::InvalidQuery);
        }
        let last = self.axis.len() - 1;
        let end = self.axis[last];
        if q < 0.0 || q > above(end) {
            return Err(UvError::OutOfRange);
        }
        if q > end {
            return Ok(UvSample {
                rates: rates(&self.rows[last]),
                endpoint_rounded: true,
            });
        }
        let upper = self.axis.partition_point(|node| *node < q);
        if self.axis[upper] == q {
            return Ok(UvSample {
                rates: rates(&self.rows[upper]),
                endpoint_rounded: false,
            });
        }
        let (left, right) = (upper - 1, upper);
        let weight = (q - self.axis[left]) / (self.axis[right] - self.axis[left]);
        let row = std::array::from_fn(|column| {
            let (a, b) = (
                log10(self.rows[left][column]),
                log10(self.rows[right][column]),
            );
            exp10(a + weight * (b - a))
        });
        Ok(UvSample {
            rates: rates(&row),
            endpoint_rounded: false,
        })
    }

    /// Rates at a redshift.
    pub fn at_redshift(&self, redshift: f64) -> Result<UvSample, UvError> {
        if !redshift.is_finite() {
            return Err(UvError::InvalidQuery);
        }
        if redshift < 0.0 || redshift > above(self.last_redshift) {
            return Err(UvError::OutOfRange);
        }
        let end = self.axis[self.axis.len() - 1];
        if redshift >= self.last_redshift {
            let mut sample = self.at_axis(end)?;
            sample.endpoint_rounded = redshift > self.last_redshift;
            return Ok(sample);
        }
        self.at_axis(log1p(redshift) / std::f64::consts::LN_10)
    }
}

/// The next larger floating-point number.
fn above(value: f64) -> f64 {
    nextafter(value, f64::INFINITY)
}

fn rates(row: &[f64; 6]) -> PhotoRates {
    PhotoRates {
        ionization: [row[0], row[1], row[2]],
        heating: [row[3], row[4], row[5]],
    }
}

#[cfg(test)]
mod tests {
    use super::{UvError, UvTable, above};

    fn below(value: f64) -> f64 {
        libm::nextafter(value, f64::NEG_INFINITY)
    }

    const TABLE: &str = "0.0 1 2 3 4 5 6\n0.5 10 20 30 40 50 60\n1.0 100 200 300 400 500 600\n";

    fn table(text: &str) -> Result<UvTable, UvError> {
        UvTable::synthetic(text.as_bytes(), 3, 2.0)
    }

    fn close(value: f64, expected: f64) {
        assert!((value / expected - 1.0).abs() < 1e-12, "{value} {expected}");
    }

    #[test]
    fn nodes_are_exact_and_midpoints_follow_the_power_law() {
        let table = table(TABLE).ok().unwrap();
        for (index, scale) in [1.0, 10.0, 100.0].into_iter().enumerate() {
            let node = table.node(index).ok().unwrap();
            let same = table.at_axis(index as f64 / 2.0).ok().unwrap();
            assert!(!same.endpoint_rounded);
            for column in 0..3 {
                assert_eq!(node.ionization[column], scale * (column + 1) as f64);
                assert_eq!(node.heating[column], scale * (column + 4) as f64);
                assert_eq!(same.rates.heating[column], node.heating[column]);
            }
        }
        for (q, scale) in [(0.25, 10.0_f64.sqrt()), (0.75, 1000.0_f64.sqrt())] {
            let sample = table.at_axis(q).ok().unwrap().rates;
            let redshift = table
                .at_redshift(10.0_f64.powf(q) - 1.0)
                .ok()
                .unwrap()
                .rates;
            for column in 0..3 {
                close(sample.ionization[column], scale * (column + 1) as f64);
                close(sample.heating[column], scale * (column + 4) as f64);
                close(redshift.heating[column], scale * (column + 4) as f64);
            }
        }
    }

    #[test]
    fn the_ends_of_the_table_are_exact_and_narrow() {
        let table = table(TABLE).ok().unwrap();
        assert_eq!(table.last_redshift(), 9.0);
        for zero in [0.0, -0.0] {
            assert_eq!(table.at_axis(zero).ok().unwrap().rates.ionization[0], 1.0);
            assert_eq!(
                table.at_redshift(zero).ok().unwrap().rates.ionization[0],
                1.0
            );
        }
        for (sample, rounded) in [
            (table.at_axis(1.0), false),
            (table.at_axis(above(1.0)), true),
            (table.at_redshift(9.0), false),
            (table.at_redshift(above(9.0)), true),
        ] {
            let sample = sample.ok().unwrap();
            assert_eq!(sample.endpoint_rounded, rounded);
            assert_eq!(sample.rates.ionization[0], 100.0);
        }
        assert!(table.at_axis(below(1.0)).ok().unwrap().rates.ionization[0] <= 100.0);
        let outside = [above(above(1.0)), below(0.0), -1.0];
        for q in outside {
            assert_eq!(table.at_axis(q).err(), Some(UvError::OutOfRange));
        }
        for z in [above(above(9.0)), below(0.0)] {
            assert_eq!(table.at_redshift(z).err(), Some(UvError::OutOfRange));
        }
        for bad in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
            assert_eq!(table.at_axis(bad).err(), Some(UvError::InvalidQuery));
            assert_eq!(table.at_redshift(bad).err(), Some(UvError::InvalidQuery));
        }
        assert_eq!(table.node(3).err(), Some(UvError::OutOfRange));
    }

    #[test]
    fn malformed_tables_are_refused() {
        let cases = [
            (
                TABLE.replace("0.0 1", "# header\n0.0 1"),
                UvError::RowCount(4),
            ),
            (
                TABLE.replace("1.0 100 200 300 400 500 600\n", ""),
                UvError::RowCount(2),
            ),
            (TABLE.replace(" 60", ""), UvError::ColumnCount { record: 2 }),
            (
                TABLE.replace(" 60", " 60 70"),
                UvError::ColumnCount { record: 2 },
            ),
            (TABLE.replace("0.5 ", "0.0 "), UvError::Axis { record: 2 }),
            (
                TABLE.replace("1.0 100", "0.5 100"),
                UvError::Axis { record: 3 },
            ),
            (TABLE.replace(" 60", " 0"), UvError::Rate { record: 2 }),
            (TABLE.replace(" 60", " -1"), UvError::Rate { record: 2 }),
            (
                TABLE.replace(" 60", " NaN"),
                UvError::NotANumber { record: 2 },
            ),
            (
                TABLE.replace(" 60", " inf"),
                UvError::NotANumber { record: 2 },
            ),
            (
                TABLE.replace(" 60", " six"),
                UvError::NotANumber { record: 2 },
            ),
            (format!("\u{feff}{TABLE}"), UvError::NotText),
        ];
        for (text, expected) in cases {
            assert_eq!(table(&text).err(), Some(expected), "{text}");
        }
        assert_eq!(
            UvTable::fg20(TABLE.as_bytes()).err(),
            Some(UvError::WrongTable)
        );
        assert_eq!(
            UvTable::fg20(&[b' '; 15_210]).err(),
            Some(UvError::WrongTable)
        );
    }
}
