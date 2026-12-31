//! Synchronized, prescribed constant-velocity steps on #554 patches.
//! The high-ID rank knows the lifted displacement through its incidence.
//! Send that and its velocity to the low-ID producer, then return one flux.
use super::super::FaceSweep3;
use super::*;
use crate::three_d::{OwnedGeometry3, Vec3, advance, motion};
use mhd_parallel::layout::Layout;
use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug)]
pub struct OwnedFaceSweep3 {
    /// Indices into the start and end patches on this rank.
    pub endpoints: [Option<usize>; 2],
    pub producer: bool,
    pub sweep: FaceSweep3,
}

/// Incident key union for a single trial. Drop to roll back. Neither a
/// partition directory nor the temporary matrix survives the call.
pub struct OwnedSweeps3 {
    pub generations: [u64; 2],
    pub faces: BTreeMap<FaceKey3, OwnedFaceSweep3>,
    pub component: ComponentSweep3,
    pub max_raw_relative_defect: f64,
    pub max_corrected_relative_defect: f64,
    pub max_relative_face_correction: f64,
    pub stats: SweepStats3,
}

impl OwnedSweeps3 {
    /// Supply the velocities used by OwnedGeometry3::drift, in owned cell
    /// order. Both endpoints must use the same cut. All ranks participate.
    pub fn euler(
        start: &OwnedGeometry3,
        end: &OwnedGeometry3,
        velocity: &[Vec3],
        dt: f64,
        peers: Arc<dyn Peers>,
    ) -> Result<Self> {
        Self::build(start, end, velocity, dt, peers, false)
    }

    /// Trapezoidal quadrature of the same trajectory, including contacts
    /// present at just one endpoint.
    pub fn heun(
        start: &OwnedGeometry3,
        end: &OwnedGeometry3,
        velocity: &[Vec3],
        dt: f64,
        peers: Arc<dyn Peers>,
    ) -> Result<Self> {
        Self::build(start, end, velocity, dt, peers, true)
    }

    fn build(
        start: &OwnedGeometry3,
        end: &OwnedGeometry3,
        velocity: &[Vec3],
        dt: f64,
        peers: Arc<dyn Peers>,
        heun: bool,
    ) -> Result<Self> {
        let team = Team::new(peers);
        let mut stamp = mhd_io::Encoder::new();
        stamp.bytes(&start.certificate);
        stamp.bytes(&end.certificate);
        stamp.float(dt);
        stamp.boolean(heun);
        team.layout
            .agree(&stamp.finish())
            .map_err(SweepError3::Distribution)?;
        let area = start.domain().width.into_iter().fold(0., f64::max).powi(2);
        let valid = start.rank == team.peers.rank()
            && end.rank == start.rank
            && start.domain() == end.domain()
            && start.generation() < end.generation()
            && start.stats().owned == velocity.len()
            && end.stats().owned == velocity.len()
            && dt > 0.
            && dt.is_finite()
            && area > 0.
            && area.is_finite()
            && velocity.iter().flatten().all(|v| v.is_finite());
        team.vote(valid.then_some(()))?;
        let cells: Option<Vec<_>> = start
            .owned_cells()
            .zip(end.owned_cells())
            .zip(velocity)
            .map(|(((_, a), (_, b)), &v)| {
                let predicted = advance::drift(start.domain(), a.generator, v, dt).ok()?;
                (predicted == b.generator).then_some(Volume {
                    id: a.generator.id,
                    volumes: [a.volume, b.volume],
                })
            })
            .collect();
        let cells = team.vote(cells)?;
        let mut faces = BTreeMap::new();
        for (stage, mesh) in [start, end].into_iter().enumerate() {
            let flux = endpoint(&team, mesh, velocity, stage == 0 || heun)?;
            let fraction = if heun { 0.5 } else { 1. };
            for (j, (f, value)) in mesh.faces().iter().zip(flux).enumerate() {
                let entry = faces.entry(f.key).or_insert_with(|| OwnedFaceSweep3 {
                    endpoints: [None; 2],
                    producer: mesh.owners()[f.left as usize] == mesh.rank,
                    sweep: FaceSweep3 {
                        raw: 0.,
                        weight: 0.,
                        correction: 0.,
                    },
                });
                entry.endpoints[stage] = Some(j);
                if stage == 0 || heun {
                    entry.sweep.raw += dt * (fraction * value);
                    entry.sweep.weight += fraction * (f.area / area);
                }
            }
        }
        let valid = faces.values().all(|f| {
            let active = heun || f.endpoints[0].is_some();
            f.sweep.raw.is_finite()
                && f.sweep.weight.is_finite()
                && (!active || f.sweep.weight > 0.)
        });
        team.vote(valid.then_some(()))?;
        let contacts: Vec<_> = faces
            .iter()
            .filter_map(|(&key, f)| {
                let FaceKey3::Interior { lo, hi, .. } = key else {
                    return None;
                };
                (lo != hi && f.sweep.weight > 0.).then_some(Contact {
                    key,
                    raw: f.sweep.raw,
                    weight: f.sweep.weight,
                })
            })
            .collect();
        let (balance, stats) = solve(&team, &cells, &contacts)?;
        for (f, delta) in contacts.iter().zip(balance.corrections) {
            faces
                .get_mut(&f.key)
                .expect("incident contact")
                .sweep
                .correction = delta;
        }
        Ok(Self {
            generations: [start.generation(), end.generation()],
            faces,
            component: balance.components[0],
            max_raw_relative_defect: balance.max_raw_relative_defect,
            max_corrected_relative_defect: balance.max_corrected_relative_defect,
            max_relative_face_correction: balance.max_relative_face_correction,
            stats,
        })
    }
}

fn endpoint(
    team: &Team,
    mesh: &OwnedGeometry3,
    velocity: &[Vec3],
    evaluate: bool,
) -> Result<Vec<f64>> {
    let size = team.peers.size();
    let rank = team.peers.rank();
    let mut out = vec![vec![]; size];
    let mut accept = vec![vec![]; size];
    let mut speed = vec![None; mesh.cells().len()];
    let mut right = vec![None; mesh.faces().len()];
    for ((i, c), &v) in mesh.owned_cells().zip(velocity) {
        speed[i] = Some(v);
        for inc in c.incidences.iter().filter(|inc| inc.sign < 0) {
            right[inc.face as usize] = Some((v, inc.chart_translation.map(|x| -x)));
        }
    }
    let mut prepare = || {
        for (j, f) in mesh.faces().iter().enumerate() {
            let a = mesh.owners()[f.left as usize];
            let b = mesh.owners()[f.right? as usize];
            if a >= size || b >= size || (a != rank && b != rank) {
                return None;
            }
            if a != rank {
                out[a].extend(key_words(f.key)?);
                if evaluate {
                    let (v, d) = right[j]?;
                    out[a].extend(v);
                    out[a].extend(d);
                }
                accept[a].push(j);
            }
        }
        Some(())
    };
    team.vote(prepare())?;
    let messages = team.exchange(out, None)?;
    let mut messages: Vec<_> = messages.iter().map(|m| m.as_slice()).collect();
    let mut flux = vec![0.; mesh.faces().len()];
    let mut reply = vec![vec![]; size];
    let mut produce = || {
        for (j, f) in mesh.faces().iter().enumerate() {
            let Some(left) = speed[f.left as usize] else {
                continue;
            };
            let b = mesh.owners()[f.right? as usize];
            if b != rank {
                let (key, rest) = messages[b].split_at_checked(7)?;
                if !key
                    .iter()
                    .map(|x| x.to_bits())
                    .eq(key_words(f.key)?.map(f64::to_bits))
                {
                    return None;
                }
                messages[b] = rest;
                if evaluate {
                    let (data, rest) = rest.split_at_checked(6)?;
                    messages[b] = rest;
                    right[j] = Some((data[..3].try_into().ok()?, data[3..].try_into().ok()?));
                }
            }
            if evaluate {
                let (v, separation) = right[j]?;
                flux[j] = motion::face_rate(f, separation, Some((left, v)), [0.; 3])
                    .ok()?
                    .volume_flux;
                if b != rank {
                    reply[b].push(flux[j]);
                }
            }
        }
        messages.iter().all(|m| m.is_empty()).then_some(())
    };
    team.vote(produce())?;
    if evaluate {
        let counts: Vec<_> = accept.iter().map(Vec::len).collect();
        for (slots, values) in accept.into_iter().zip(team.exchange(reply, Some(&counts))?) {
            for (j, v) in slots.into_iter().zip(values) {
                flux[j] = v;
            }
        }
    }
    Ok(flux)
}
