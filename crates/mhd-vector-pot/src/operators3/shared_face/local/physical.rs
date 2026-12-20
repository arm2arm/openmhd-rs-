//! Physical curl on the exact owner-column cut. Each surface moment
//! represents one incident face. Transpose-only faces are absent here.
use super::*;
use std::num::NonZeroUsize;

#[derive(Clone, Copy)]
struct Location {
    jet: usize,
    target: usize,
}

/// Keep only indices in this immutable operator. Each invocation reads
/// fresh potential samples, including after a halo permutation or retry.
pub(super) struct Plan {
    by_fit: Box<[Location]>,
    sources: Box<[usize]>,
}

impl Plan {
    fn new(op: &SharedFaceCurl3, cut: &Cut) -> Result<Self, FitError3> {
        let missing = Location {
            jet: usize::MAX,
            target: usize::MAX,
        };
        let mut by_fit = vec![missing; op.fits.len()];
        for (k, &i) in cut.targets.iter().enumerate() {
            by_fit
                .get_mut(cut.slots[i])
                .ok_or(FitError3::InvalidSample)?
                .target = k;
        }
        let mut sources = Vec::new();
        for k in 0..op.moment_count() {
            let face = op.mesh.endpoints_at(op.moment_face(k));
            let right = face.right.ok_or(FitError3::UnsupportedBoundary)?;
            if face.left == right {
                continue;
            }
            let mut incident = false;
            for i in [face.left, right] {
                let location = by_fit
                    .get_mut(cut.slots[i])
                    .ok_or(FitError3::InvalidSample)?;
                incident |= location.target != usize::MAX;
                if location.jet == usize::MAX {
                    location.jet = sources.len();
                    sources.push(i);
                }
            }
            if !incident {
                return Err(FitError3::InvalidSample);
            }
        }
        Ok(Self {
            by_fit: by_fit.into_boxed_slice(),
            sources: sources.into_boxed_slice(),
        })
    }
}

impl SharedFaceCurl3 {
    /// Return the field and the number of reconstructed jets and non-self faces.
    /// Only topology indices are reused. Every call refits the current samples.
    pub(in super::super) fn ordered_field(
        &self,
        slots: &[usize],
        rows: &[Vec3],
    ) -> Result<(Vec<Vec3>, [usize; 2]), FitError3> {
        let cut = self
            .cut
            .as_ref()
            .filter(|c| c.owner_columns)
            .ok_or(FitError3::InvalidSample)?;
        let plan = cut
            .physical
            .get_or_init(|| Plan::new(self, cut))
            .as_ref()
            .map_err(|&e| e)?;
        let mut jets = Vec::with_capacity(plan.sources.len());
        parallel::visit_ordered(
            plan.sources.len(),
            NonZeroUsize::new(256).unwrap(),
            NonZeroUsize::MIN,
            |k| {
                let i = plan.sources[k];
                let fit = self.fit(i)?;
                // Read the three components at each periodic sample together.
                // Keep duplicate owners and the original image order.
                let mut values = Vec::with_capacity(fit.owners.len());
                for &p in &fit.owners {
                    let &slot = slots.get(p).ok_or(FitError3::InvalidSample)?;
                    values.push(*rows.get(slot).ok_or(FitError3::InvalidSample)?);
                }
                let recovered = fit.fit.apply_quadratic_vector(&values)?;
                Ok::<_, FitError3>(recovered.map(|jet| coefficients(&jet)))
            },
            |_, jet| {
                jets.push(jet?);
                Ok::<_, FitError3>(())
            },
        )?;
        let location = |i: usize| plan.by_fit[cut.slots[i]];
        let mut field = vec![[0.; 3]; cut.targets.len()];
        let mut evaluations = 0;
        parallel::visit_ordered(
            self.moment_count(),
            NonZeroUsize::new(1024).unwrap(),
            NonZeroUsize::new(16).unwrap(),
            |k| {
                let f = self.mesh.face_at(self.moment_face(k));
                let right = f.right.expect("validated periodic face");
                if f.left == right {
                    return None;
                }
                let a = self.face_value(&f, &self.covariances[k], |i| jets[location(i).jet]);
                let flux = cross(f.normal.map(|n| n * f.area), a);
                Some((location(f.left).target, location(right).target, flux))
            },
            |_, result| {
                // In the reference, each cell visits its incident faces in
                // increasing ordinal order. Keep the two signed operations.
                if let Some((l, r, flux)) = result {
                    evaluations += 1;
                    if l != usize::MAX {
                        for (v, x) in field[l].iter_mut().zip(flux) {
                            *v += x;
                        }
                    }
                    if r != usize::MAX {
                        for (v, x) in field[r].iter_mut().zip(flux) {
                            *v -= x;
                        }
                    }
                }
                Ok::<_, FitError3>(())
            },
        )?;
        for (v, &i) in field.iter_mut().zip(&cut.targets) {
            *v = v.map(|x| x / self.mesh.cells()[i].volume);
        }
        if !finite(&field) {
            return Err(FitError3::NonFinite);
        }
        Ok((field, [jets.len(), evaluations]))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::three_d::{
        Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, fit::SampleKey3,
    };
    use std::collections::BTreeSet;

    fn bits(rows: &[Vec3]) -> Vec<[u64; 3]> {
        rows.iter().map(|v| v.map(f64::to_bits)).collect()
    }

    fn fixture(side: usize, irregular: bool, cuts: &[Vec<usize>]) -> Result<(), FitError3> {
        let n = side.pow(3);
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = (0..n)
            .map(|i| {
                let mut position = [i % side, i / side % side, i / (side * side)]
                    .map(|x| (x as f64 + 0.5) / side as f64);
                if irregular {
                    for (k, x) in position.iter_mut().enumerate() {
                        *x += 0.027 * (123.456 * (i as f64 + 1.) + 34.567 * k as f64).sin();
                    }
                }
                Generator3 {
                    id: SampleKey3::from_words(91, i as u64, Image3::ZERO).owner,
                    position,
                    winding: Image3::ZERO,
                }
            })
            .collect::<Vec<_>>();
        let supported = if irregular || side < 4 {
            HalfSpaceOracle3::build_supported_periodic(domain, &sites).unwrap()
        } else {
            HalfSpaceOracle3::try_supported_product(domain, &sites)
                .unwrap()
                .unwrap()
        };
        let geometry = supported.geometry();
        let full = SharedFaceCurl3::from_validated(geometry)?;
        for ids in cuts {
            let mut incident = BTreeSet::new();
            let mut active = BTreeSet::new();
            let mut sources = BTreeSet::new();
            let mut visits = 0;
            for &i in ids {
                for &(j, _) in full.mesh.incidences(i) {
                    incident.insert(j);
                    let f = full.mesh.endpoints_at(j);
                    let right = f.right.unwrap();
                    if f.left != right {
                        active.insert(j);
                        sources.extend([f.left, right]);
                        visits += 1;
                    }
                }
            }
            let faces: Vec<_> = incident.into_iter().collect();
            let op = SharedFaceCurl3::for_cells(
                full.mesh.clone(),
                geometry,
                &full,
                ids,
                &[],
                Some(&faces),
                true,
            )?;
            let wanted = sources
                .iter()
                .flat_map(|&i| full.fit(i).unwrap().owners.iter().copied())
                .collect::<BTreeSet<_>>();
            let mut order: Vec<_> = wanted.into_iter().collect();
            for turn in 0..2 {
                let samples: Vec<Vec3> = (0..n)
                    .map(|i| {
                        let x = i as f64 + 0.25;
                        if turn == 0 {
                            [x.sin(), x.cos(), -0.]
                        } else {
                            [0.125 * x, (2. * x).sin(), x.cos()]
                        }
                    })
                    .collect();
                order.reverse();
                let mut slots = vec![usize::MAX; n];
                let rows = order
                    .iter()
                    .enumerate()
                    .map(|(k, &i)| {
                        slots[i] = k;
                        samples[i]
                    })
                    .collect::<Vec<_>>();
                let reference = full.apply(&samples)?;
                let expected = bits(&ids.iter().map(|&i| reference[i]).collect::<Vec<_>>());
                assert_eq!(bits(&op.incident_field(ids, &slots, &rows)?), expected);
                let (field, counts) =
                    parallel::with_threads(2, || op.ordered_field(&slots, &rows)).unwrap()?;
                assert_eq!(counts, [sources.len(), active.len()]);
                assert_eq!(bits(&field), expected);
                assert_eq!(bits(&op.partial_field(ids, &slots, &rows)?), expected);
                if n > 1 && ids.len() == n {
                    assert_eq!(visits, 2 * counts[1]);
                    assert!(visits > 0);
                }
                if !rows.is_empty() {
                    let mut bad = rows.clone();
                    bad[0][1] = f64::NAN;
                    for (map, data) in [
                        (&slots[..], &bad[..]),
                        (&slots[..], &rows[1..]),
                        (&[][..], &rows[..]),
                    ] {
                        assert_eq!(
                            op.partial_field(ids, map, data),
                            Err(FitError3::InvalidSample)
                        );
                    }
                    // After a rejected sample the same cut must still be usable.
                    assert_eq!(bits(&op.partial_field(ids, &slots, &rows)?), expected);
                }
                if ids.len() > 1 {
                    let subset = [ids[ids.len() - 1], ids[0]];
                    assert_eq!(
                        bits(&op.partial_field(&subset, &slots, &rows)?),
                        vec![*expected.last().unwrap(), expected[0]]
                    );
                }
                if side == 8
                    && turn == 1
                    && std::env::var_os("OPENMHD_MEASURE_OWNER_CURL").is_some()
                {
                    let plan = op
                        .cut
                        .as_ref()
                        .unwrap()
                        .physical
                        .get()
                        .unwrap()
                        .as_ref()
                        .unwrap();
                    let bytes = std::mem::size_of_val(plan.by_fit.as_ref())
                        + std::mem::size_of_val(plan.sources.as_ref());
                    eprintln!(
                        "CURLWORK {} {} {} {} {}",
                        ids.len(),
                        visits,
                        counts[1],
                        counts[0],
                        bytes
                    );
                    measure(&op, ids, &slots, &rows, &expected)?;
                }
            }
        }
        Ok(())
    }

    fn measure(
        op: &SharedFaceCurl3,
        ids: &[usize],
        slots: &[usize],
        rows: &[Vec3],
        expected: &[[u64; 3]],
    ) -> Result<(), FitError3> {
        use std::{hint::black_box, time::Instant};
        for threads in [1, 2] {
            parallel::with_threads(threads, || {
                let run = |ordered| {
                    if ordered {
                        op.partial_field(ids, slots, black_box(rows))
                    } else {
                        op.incident_field(ids, slots, black_box(rows))
                    }
                };
                for mode in [false, true] {
                    assert_eq!(bits(&run(mode)?), expected);
                }
                for round in 0..8 {
                    for ordered in [round % 2 == 1, round % 2 == 0] {
                        let start = Instant::now();
                        for _ in 0..8 {
                            black_box(run(ordered)?);
                        }
                        let elapsed = start.elapsed().as_nanos();
                        eprintln!(
                            "CURLPAIR {} {threads} {round} {} 8 {elapsed}",
                            ids.len(),
                            usize::from(ordered)
                        );
                    }
                }
                Ok::<_, FitError3>(())
            })
            .unwrap()?;
        }
        Ok(())
    }

    #[test]
    fn exact_owner_curl_matches_signed_incidence_order_on_periodic_images() -> Result<(), FitError3>
    {
        fixture(1, false, &[vec![], vec![0]])?;
        fixture(2, false, &[vec![1, 3, 7], (0..8).collect()])?;
        fixture(
            4,
            true,
            &[vec![], vec![0], vec![0, 1, 7, 31, 53], (0..64).collect()],
        )
    }

    #[test]
    fn exact_owner_curl_crosses_jet_and_face_batches() -> Result<(), FitError3> {
        fixture(
            8,
            false,
            &[(0..512).step_by(8).collect(), (0..512).collect()],
        )
    }
}
