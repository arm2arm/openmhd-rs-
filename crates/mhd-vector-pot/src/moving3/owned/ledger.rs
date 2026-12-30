//! Match SharedSweeps3::exchange_rows, keeping only incident face rows.
//! The sweep solver owns the volumes. The field owner owns the conversion
//! to integrated MHD fluxes, including zero-rate births and retirements.
use super::super::ledger::{FaceStageSample3, HeunFaceExchange3};
use super::*;

#[derive(Clone, Copy, Default)]
struct Sum(f64, f64);
impl Sum {
    fn add(&mut self, x: f64) {
        let s = self.0 + x;
        self.1 += if self.0.abs() >= x.abs() {
            (self.0 - s) + x
        } else {
            (x - s) + self.0
        };
        self.0 = s;
    }
    fn value(self) -> f64 {
        self.0 + self.1
    }
}

pub(super) struct Balance {
    pub delta: Vec<[f64; 8]>,
    pub exchanges: BTreeMap<FaceKey3, [f64; 8]>,
    pub correction: BTreeMap<FaceKey3, [f64; 8]>,
}

fn ends(key: FaceKey3) -> Result<[CellId; 2]> {
    match key {
        FaceKey3::Interior { lo, hi, .. } => Ok([lo, hi]),
        _ => Err("nonperiodic wave sweep".into()),
    }
}

impl Cut<'_> {
    pub(super) fn balance(
        &self,
        sweep: &SharedSweeps3,
        old: &WaveRates,
        new: Option<&WaveRates>,
        dt: f64,
    ) -> Result<Balance> {
        let mut keys = Vec::new();
        let mut produced = Vec::new();
        let mut needed = BTreeSet::new();
        for &key in sweep.faces().keys() {
            let [l, r] = ends(key)?;
            let (left, right) = (self.ordinal(l)?, self.ordinal(r)?);
            if self.own.contains(&left) {
                needed.insert(right);
                produced.push(key);
            }
            if self.own.contains(&left) || self.own.contains(&right) {
                keys.push(key)
            }
        }
        let a = self.field(9, 0, &old.averages, needed.clone())?;
        let b = new
            .map(|next| self.field(10, 0, &next.averages, needed))
            .transpose()?;
        let mut local = BTreeMap::new();
        let integrated = super::super::ledger::integrated_rows(
            produced.iter(),
            &old.face_flux,
            new.map(|n| &n.face_flux),
            dt,
        );
        for (key, flux) in produced.into_iter().zip(integrated) {
            let [l, r] = ends(key)?;
            let (i, j) = (self.ordinal(l)?, self.ordinal(r)?);
            let mut row = [0.; 16];
            row[..8].copy_from_slice(&flux);
            if i != j {
                let correction = sweep.faces()[&key].correction;
                for k in 0..8 {
                    let mean = if let Some(b) = &b {
                        0.25 * a[i][k] + 0.25 * a[j][k] + 0.25 * b[i][k] + 0.25 * b[j][k]
                    } else {
                        0.5 * a[i][k] + 0.5 * a[j][k]
                    };
                    row[k] = (-mean).mul_add(correction, flux[k]);
                    row[k + 8] = (-mean).mul_add(correction, 0.);
                }
            }
            local.insert(key, row);
        }
        local.extend(self.deliver(0x557103, &keys, true, &local)?);
        let mut sums = vec![[Sum::default(); 8]; self.own.len()];
        parallel::profile::metric("tmp.sums", parallel::profile::capacity(&sums));
        inventory::payload("tmp.integrated_payload", &local);
        let mut exchanges = BTreeMap::new();
        let mut correction = BTreeMap::new();
        for (key, row) in local {
            let [l, r] = ends(key)?;
            if l != r {
                for id in [l, r] {
                    let i = self.ordinal(id)?;
                    if self.own.contains(&i) {
                        for (s, x) in sums[i - self.own.start].iter_mut().zip(row) {
                            s.add(if id == l { -x } else { x });
                        }
                    }
                }
            }
            exchanges.insert(key, row[..8].try_into().unwrap());
            correction.insert(key, row[8..].try_into().unwrap());
        }
        Ok(Balance {
            exchanges,
            correction,
            delta: sums.into_iter().map(|s| s.map(Sum::value)).collect(),
        })
    }
}

pub(super) fn capture(
    old: (&Epoch, &WaveRates),
    end: (&Epoch, &WaveRates),
    predictor: (&SharedSweeps3, BTreeMap<FaceKey3, [f64; 8]>),
    corrector: (&SharedSweeps3, BTreeMap<FaceKey3, [f64; 8]>),
) -> Result<BTreeMap<FaceKey3, HeunFaceExchange3>> {
    let sample = |(epoch, rates): (&Epoch, &WaveRates), key: FaceKey3| -> Result<_> {
        let faces = epoch.support.geometry().faces();
        let found = faces.binary_search_by_key(&key, |f| f.key).ok();
        match (found, rates.face_flux.get(&key)) {
            (None, None) => Ok(FaceStageSample3::default()),
            (Some(j), Some(&rate)) => Ok(FaceStageSample3 {
                area: faces[j].area,
                rate,
            }),
            _ => Err("incorrect owner flux inventory".into()),
        }
    };
    if !predictor.1.keys().eq(corrector.1.keys()) {
        return Err("wave endpoint union mismatch".into());
    }
    corrector
        .1
        .into_iter()
        .map(|(key, gcl_exchange)| {
            let a = predictor.0.faces()[&key];
            let b = corrector.0.faces()[&key];
            Ok((
                key,
                HeunFaceExchange3 {
                    old: sample(old, key)?,
                    predictor: sample(end, key)?,
                    predictor_raw_swept_volume: a.raw,
                    predictor_swept_volume_correction: a.correction,
                    predictor_gcl_exchange: predictor.1[&key],
                    raw_swept_volume: b.raw,
                    swept_volume_correction: b.correction,
                    gcl_exchange,
                },
            ))
        })
        .collect()
}
