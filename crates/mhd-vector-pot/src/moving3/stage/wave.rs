//! Synchronized C02 compact averages. Fit the high and fallback traces on
//! the cell owner, solve on the left owner and deliver just the cut samples.
use super::super::owned::{
    WaveRates,
    wire::{Cut, Field},
};
use super::*;
use parallel::profile::{active, capacity, metric};
use std::collections::BTreeSet;

type Trace = [f64; 17]; // high average, limited primitive, minimum pressure ratio
type Flux = [f64; 16]; // area-weighted rates, EMF, B, speed, fallback count

fn tensor(a: [f64; 9]) -> Tensor3 {
    std::array::from_fn(|i| std::array::from_fn(|k| a[i * 3 + k]))
}
fn flat(a: Tensor3) -> [f64; 9] {
    std::array::from_fn(|k| a[k / 3][k % 3])
}

struct Slopes<'a> {
    start: usize,
    local: &'a [Tensor3],
    ghosts: BTreeMap<usize, Tensor3>,
}
impl std::ops::Index<usize> for Slopes<'_> {
    type Output = Tensor3;
    fn index(&self, i: usize) -> &Tensor3 {
        i.checked_sub(self.start)
            .and_then(|k| self.local.get(k))
            .unwrap_or_else(|| &self.ghosts[&i])
    }
}
impl<'a> Slopes<'a> {
    fn new(cut: &Cut<'_>, kind: u64, local: &'a [Tensor3], ring: &BTreeSet<usize>) -> Result<Self> {
        let rows: Vec<_> = local.iter().copied().map(flat).collect();
        let data = cut.field(kind, 0, &rows, ring.clone())?;
        let ghosts = ring
            .iter()
            .filter(|i| !cut.own.contains(i))
            .map(|&i| (i, tensor(data[i])))
            .collect();
        Ok(Self {
            start: cut.own.start,
            local,
            ghosts,
        })
    }
}

impl StageGeometry<'_> {
    /// Static curl and moving-curl derivative use distinct stencil sets.
    pub(in super::super) fn wave_curl(
        &self,
        cut: &Cut<'_>,
        a: &[Vec3],
        kind: u64,
    ) -> Result<Vec<Vec3>> {
        let op = self.magnetic.samples();
        let mesh = op.mesh();
        cut.batches(
            |i, want| {
                for &(j, _) in mesh.incidences(i) {
                    let f = mesh.endpoints_at(j);
                    for k in [f.left, f.right.ok_or("periodic face")?] {
                        want.extend(op.fit(k)?.owners.iter().copied());
                    }
                }
                Ok(())
            },
            |round, range, want| {
                let field = cut.field(kind, round, a, want)?;
                Ok(op.incident_samples(&range.collect::<Vec<_>>(), |i| field.get(i).copied())?)
            },
        )
    }

    fn derivative(&self, cut: &Cut<'_>, a: &[Vec3]) -> Result<Vec<Vec3>> {
        let row = |i| self.magnetic.wave_row(&self.epoch.support, i);
        cut.batches(
            |i, want| {
                want.extend(row(i)?.iter().map(|(&j, _)| j));
                Ok(())
            },
            |round, range, want| {
                let field = cut.field(4, round, a, want)?;
                range
                    .map(|i| {
                        let mut value = [0.; 3];
                        for (&j, &g) in row(i)?.iter() {
                            for (s, x) in value.iter_mut().zip(cross(g, field[j])) {
                                *s += x;
                            }
                        }
                        Ok(value)
                    })
                    .collect()
            },
        )
    }

    fn traces(
        &self,
        cut: &Cut<'_>,
        q: &Field<'_, [f64; 8]>,
        averages: &[[f64; 8]],
    ) -> Result<Vec<Vec<(usize, bool, Trace)>>> {
        let epoch = self.epoch;
        let g = epoch.support.geometry();
        let mesh = self.magnetic.samples().mesh();
        let fits = epoch
            .face_fits
            .as_ref()
            .ok_or("missing compact wave fits")?;
        cut.batches(
            |i, want| {
                want.extend(fits.fit(i, i)?.owners.iter().copied());
                want.extend(epoch.fits.fit(i)?.linear.owners.iter().copied());
                Ok(())
            },
            |round, range, want| {
                let avg = cut.field(1, round, averages, want)?;
                parallel::map(range.len(), |k| -> Result<_> {
                    let i = range.start + k;
                    let fit = fits.fit(i, i)?;
                    let linear = &epoch.fits.fit(i)?.linear;
                    let values: Vec<_> = fit.owners.iter().map(|&j| avg[j]).collect();
                    let mut poly = fit.fit.reconstruct(avg[i], &values)?;
                    let samples: Vec<_> = linear
                        .owners
                        .iter()
                        .map(|&j| (avg[j], fits.covariances[j]))
                        .collect();
                    poly.refit_gradient(&linear.fit, &samples)?;
                    let slope = fallback_slope(mesh, i, linear, q, None)?;
                    let pressure = q[i][4];
                    let ratio = linear.owners.iter().fold(1_f64, |r, &j| {
                        r.min(pressure.min(q[j][4]) / pressure.max(q[j][4]))
                    });
                    mesh.incidences(i)
                        .iter()
                        .map(|&(j, forward)| {
                            let (_, d, _) = side(mesh, i, j, forward);
                            let mut row = [0.; 17];
                            row[..8]
                                .copy_from_slice(&poly.average(d, g.local_face(j)?.covariance()?)?);
                            for m in 0..8 {
                                row[m + 8] = q[i][m] + dot(slope[m], d)
                            }
                            row[16] = ratio;
                            Ok((j, forward, row))
                        })
                        .collect()
                })
                .into_iter()
                .collect()
            },
        )
    }

    fn face_flux(
        &self,
        model: &Model3,
        velocity: &BTreeMap<CellId, Vec3>,
        j: usize,
        pair: [Trace; 2],
    ) -> Result<Flux> {
        let mesh = self.magnetic.samples().mesh();
        let g = self.epoch.support.geometry();
        let f = mesh.face_at(j);
        let wn = self
            .magnetic
            .rates
            .cells_and_faces()
            .face(g.face_ref(j)?)?
            .normal_speed;
        let high = pair.map(|t| {
            model
                .eos
                .recover(t[..5].try_into().unwrap(), t[5..8].try_into().unwrap())
        });
        let ([left, right], fallback) = match high {
            [Ok(l), Ok(r)] => ([l, r], 0.),
            _ => (pair.map(|t| primitive(t[8..16].try_into().unwrap())), 1.),
        };
        let w = axpy(
            [0.; 3],
            0.5,
            add(
                velocity[&mesh.cell_at(f.left).id],
                velocity[&mesh.cell_at(f.right.ok_or("periodic face")?).id],
            ),
        );
        let speed = axpy(w, wn - dot(w, f.normal), f.normal);
        let flux = riemann_with_pressure_blend(
            model.eos,
            left,
            right,
            f.normal,
            speed,
            FaceCompletion::SignalWeighted,
            pair[0][16].min(pair[1][16]).powi(3),
        )?;
        let target = axpy(
            flux.induction,
            dot(f.normal, flux.magnetic),
            model.reference_velocity,
        );
        let mut row = [0.; 16];
        row[..5].copy_from_slice(&flux.fluid.map(|x| f.area * x));
        row[5..8].copy_from_slice(&target.map(|x| f.area * x));
        row[8..11].copy_from_slice(&flux.electromotive);
        row[11..14].copy_from_slice(&flux.magnetic);
        row[14] = flux.max_speed;
        row[15] = fallback;
        Ok(row)
    }

    fn fluxes(
        &self,
        cut: &Cut<'_>,
        model: &Model3,
        velocity: &BTreeMap<CellId, Vec3>,
        traces: Vec<Vec<(usize, bool, Trace)>>,
    ) -> Result<(BTreeMap<FaceKey3, Flux>, [usize; 2])> {
        let g = self.epoch.support.geometry();
        if active() {
            metric("tmp.traces", traces.iter().map(capacity).sum());
        }
        let mut keys = BTreeSet::new();
        let mut left = Vec::new();
        let mut right = BTreeMap::new();
        for (j, forward, trace) in traces.into_iter().flatten() {
            let key = g.faces()[j].key;
            keys.insert(key);
            if forward {
                left.push((key, j, trace))
            } else {
                right.insert(key, trace);
            }
        }
        let keys: Vec<_> = keys.into_iter().collect();
        right.extend(cut.deliver(0x557101, &keys, false, &right)?);
        let local = parallel::map(left.len(), |k| -> Result<_> {
            let (key, j, t) = left[k];
            Ok((key, self.face_flux(model, velocity, j, [t, right[&key]])?))
        })
        .into_iter()
        .collect::<Result<BTreeMap<_, _>>>();
        let mut rows = cut.vote(local)?;
        if cut.stamp.stage == 5 {
            metric("endpoint_producers", rows.len());
        }
        metric("face_producers", rows.len());
        metric("incident_faces", keys.len());
        metric(
            "tmp.solutions_payload",
            keys.len() * size_of::<(FaceKey3, Flux)>(),
        );
        let mut counts = [rows.len() as i64, rows.values().map(|f| f[15] as i64).sum()];
        rows.extend(cut.deliver(0x557102, &keys, true, &rows)?);
        cut.peers.sum(&mut counts)?;
        if cut.stamp.stage == 5 {
            metric("endpoint_faces", counts[0] as usize);
        }
        Ok((rows, counts.map(|x| x as usize)))
    }

    pub(in super::super) fn wave_rates(
        &self,
        cut: &Cut<'_>,
        model: &Model3,
        velocity: &BTreeMap<CellId, Vec3>,
        state: &[CellState3],
        closure: &Closure,
    ) -> Result<WaveRates> {
        let op = self.magnetic.samples();
        let mesh = op.mesh();
        let g = self.epoch.support.geometry();
        let motion = self.magnetic.rates.cells_and_faces();
        let a: Vec<_> = state.iter().map(|s| s.potential).collect();
        let phi: Vec<_> = state.iter().map(|s| [s.phi]).collect();
        let q_data: Vec<_> = closure.gas.iter().copied().map(pack).collect();
        let averages: Vec<_> = cut
            .own
            .clone()
            .enumerate()
            .map(|(k, i)| {
                std::array::from_fn(|m| {
                    if m < 5 {
                        state[k].conserved[m] / mesh.cell_at(i).volume
                    } else {
                        closure.b[k][m - 5]
                    }
                })
            })
            .collect();
        metric("tmp.potential", capacity(&a));
        metric("tmp.scalar", capacity(&phi));
        metric("tmp.primitives", capacity(&q_data));
        let ring = cut.vote((|| -> Result<_> {
            let mut cells = BTreeSet::new();
            for i in cut.own.clone() {
                cells.extend(self.epoch.fits.fit(i)?.linear.owners.iter().copied())
            }
            Ok(cells)
        })())?;
        let q = cut.field(0, 0, &q_data, ring.clone())?;
        let (fluxes, counts) = noted("face flux", || {
            let traces = self.traces(cut, &q, &averages)?;
            self.fluxes(cut, model, velocity, traces)
        })?;
        let gradients = cut.batches(
            |i, want| {
                want.extend(op.fit(i)?.owners.iter().copied());
                Ok(())
            },
            |round, range, want| {
                let av = cut.field(2, round, &a, want.clone())?;
                let scalar = cut.field(3, round, &phi, want)?;
                parallel::map(range.len(), |k| -> Result<_> {
                    let fit = op.fit(range.start + k)?;
                    Ok((gradients(fit, &av)?, gradients(fit, &scalar)?[0]))
                })
                .into_iter()
                .collect()
            },
        )?;
        let (grad, scalar): (Vec<_>, Vec<_>) = gradients.into_iter().unzip();
        let av = cut.field(5, 0, &a, ring.clone())?;
        let ag = Slopes::new(cut, 6, &grad, &ring)?;
        let limited = parallel::map(cut.own.len(), |k| {
            limited_on_faces(mesh, cut.own.start + k, &av, &ag, true, None)
        });
        metric("tmp.gradients", capacity(&grad));
        metric("tmp.cleaning_gradient", capacity(&scalar));
        metric("tmp.limited", capacity(&limited));
        let donor = Slopes::new(cut, 7, &limited, &ring)?;
        let mut db = vec![[0.; 3]; state.len()];
        let mut face_flux = BTreeMap::new();
        for (&key, f) in &fluxes {
            let FaceKey3::Interior { lo, hi, .. } = key else {
                unreachable!()
            };
            let target = f[5..8].try_into().unwrap();
            face_flux.insert(key, f[..8].try_into().unwrap());
            if lo != hi {
                for (id, sign) in [(lo, -1.), (hi, 1.)] {
                    let i = cut.ordinal(id)?;
                    if cut.own.contains(&i) {
                        let row = &mut db[i - cut.own.start];
                        *row = axpy(*row, sign, target);
                    }
                }
            }
        }
        let rows = parallel::map(state.len(), |k| -> Result<_> {
            let i = k + cut.own.start;
            let c = mesh.cell_at(i);
            let kin = motion.cell(g.cell_ref(i)?)?;
            let u = closure.auxiliary.sample(c.centroid)?;
            let relative = sub(kin.centroid_velocity, u.value);
            let fit = self.epoch.fits.fit(i)?;
            let transport = fit.potential_transport(mesh, i, relative, &av, &donor)?;
            let radius = (3. * c.volume / (4. * std::f64::consts::PI)).cbrt();
            let (mut emf, mut area, mut wave, mut drift) = ([0.; 3], 0., 0., f64::INFINITY);
            for &(j, forward) in &fit.samples {
                let face = mesh.face_at(j);
                let f = &fluxes[&g.faces()[j].key];
                emf = axpy(
                    emf,
                    face.area,
                    sub(
                        f[8..11].try_into().unwrap(),
                        cross(u.value, f[11..14].try_into().unwrap()),
                    ),
                );
                area += face.area;
                wave += face.area * f[14];
                let (peer, _, _) = side(mesh, i, j, forward);
                let dw = sub(velocity[&c.id], velocity[&mesh.cell_at(peer).id]);
                drift = drift.min(radius / dot(dw, dw).sqrt());
            }
            let rate = RawPotentialRate3 {
                guide_cleaning: add(
                    scalar[k],
                    cross(sub(u.value, model.reference_velocity), model.mean_field),
                ),
                electromotive: emf.map(|x| x / area),
                distortion: std::array::from_fn(|m| {
                    (0..3).map(|j| u.jacobian[j][m] * a[k][j]).sum()
                }),
                relative_velocity: relative,
                transport,
            };
            let cs = (model.eos.gamma() * q[i][4] / q[i][0]).sqrt();
            let clean = crate::gauge::Cleaning::default();
            let limits = clean.bounds(cs, radius)?;
            let mut bound = limits
                .hyperbolic
                .min(limits.diffusive)
                .min(c.volume / wave)
                .min(fit.transport_time(relative))
                .min(drift);
            for m in 0..3 {
                bound = bound.min(1. / u.jacobian.iter().map(|row| row[m].abs()).sum::<f64>());
            }
            let chi = clean.rate(phi[k][0], (0..3).map(|m| grad[k][m][m]).sum(), cs, radius)?;
            let target =
                std::array::from_fn(|m| (db[k][m] - kin.volume_rate * closure.b[k][m]) / c.volume);
            Ok((rate.combine(transport), chi, target, 0.3 * bound))
        })
        .into_iter()
        .collect::<Result<Vec<_>>>();
        let rows = cut.vote(rows)?;
        let raw: Vec<_> = rows.iter().map(|r| r.0).collect();
        let chi = rows.iter().map(|r| r.1).collect();
        let geometric = self.derivative(cut, &a)?;
        let curl = self.wave_curl(cut, &raw, 8)?;
        metric("tmp.induction", capacity(&db));
        metric("tmp.derivative", capacity(&geometric));
        metric("tmp.raw_curl", capacity(&curl));
        metric("tmp.rate_rows", capacity(&rows));
        let defect: Vec<_> = rows
            .iter()
            .enumerate()
            .map(|(k, r)| sub(sub(r.2, geometric[k]), curl[k]))
            .collect();
        let mut bound = [-rows.iter().map(|r| r.3).fold(f64::INFINITY, f64::min)];
        cut.peers.most(&mut bound)?;
        let valid =
            bound[0].is_finite() && bound[0] < 0. && defect.iter().flatten().all(|v| v.is_finite());
        cut.vote(
            valid
                .then_some(())
                .ok_or_else(|| "invalid wave derivative".into()),
        )?;
        Ok(WaveRates {
            raw,
            chi,
            defect,
            averages,
            face_flux,
            counts,
            limit: -bound[0],
        })
    }
}

impl super::super::owned::OwnedWave3 {
    /// Independent cell LS, arithmetic-face and limited-face diagnostics.
    /// The caller can supply the numerical, analytic or difference field.
    pub fn divergences(&self, field: &[Vec3]) -> Result<crate::operators3::IndependentDivergence3> {
        use crate::operators3::{IndependentDivergence3, divergence_gradient, divergence_sums};
        let p = peers::current().ok_or("wave diagnostics outside peer scope")?;
        let (epoch, cut) = self.diagnostic_cut(&p)?;
        let mesh = epoch.magnetic.samples().mesh();
        let ring = cut.vote((|| -> Result<_> {
            if field.len() != cut.own.len() || field.iter().flatten().any(|x| !x.is_finite()) {
                return Err("invalid wave diagnostic field".into());
            }
            let mut ids = BTreeSet::new();
            for i in cut.own.clone() {
                ids.extend(epoch.fits.fit(i)?.linear.owners.iter().copied())
            }
            Ok(ids)
        })())?;
        let b = cut.field(15, 0, field, ring.clone())?;
        let local = cut.vote(
            cut.own
                .clone()
                .map(|i| -> Result<_> {
                    Ok(divergence_gradient(
                        mesh,
                        i,
                        &epoch.fits.fit(i)?.linear,
                        &b,
                    )?)
                })
                .collect::<Result<Vec<_>>>(),
        )?;
        let (traces, limited): (Vec<_>, Vec<_>) = local.into_iter().unzip();
        let slopes = Slopes::new(&cut, 16, &limited, &ring)?;
        let gradient = |i| {
            let trace = if cut.own.contains(&i) {
                traces[i - cut.own.start]
            } else {
                0.
            };
            (trace, slopes[i])
        };
        let rows =
            cut.vote(divergence_sums(mesh, &b, gradient, cut.own.clone()).map_err(Into::into))?;
        Ok(IndependentDivergence3::from_rows(rows))
    }
}
