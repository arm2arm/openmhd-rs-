//! A face tensor is already present on both incidence owners. The only
//! additional consumer on this path is the unique flux producer. Derive
//! both schedules independently from the common face order. Return each
//! nonempty packet's digest to its author before using any imported value.
use super::*;

pub(in super::super) type Producers<'a> =
    dyn Fn(&ValidatedGeometry3) -> Wire<Vec<usize>> + Sync + 'a;

/// Emit one producer per face in the same canonical order as the dense map.
/// The callback runs on the rank team and does no communication.
pub(in super::super) type Stream<'a> =
    dyn Fn(&ValidatedGeometry3, &mut dyn FnMut(usize)) -> Wire<()> + Sync + 'a;

#[derive(Clone, Copy)]
pub(in super::super) enum Assignment<'a> {
    Rows(&'a Producers<'a>),
    Stream(&'a Stream<'a>),
    Compact(&'a Stream<'a>),
}

const TENSORS: u64 = 0x564f_524f_434c_000a;

struct Plan {
    rank: usize,
    generation: [u8; 32],
    send: Vec<Vec<usize>>,
    receive: Vec<Vec<usize>>,
}

impl Plan {
    fn stream<'a>(
        mut faces: impl ExactSizeIterator<Item = (usize, Option<usize>, Option<&'a SharedFace3>)>,
        cut: SupportCut<'_>,
        epoch: [u8; 32],
        size: usize,
        assign: impl FnOnce(&mut dyn FnMut(usize)) -> Wire<()>,
    ) -> Wire<Self> {
        if cut.rank >= size || cut.owners.iter().any(|&r| r >= size) {
            return Err("invalid flux moment inventory".into());
        }
        let mut send = vec![vec![]; size];
        let mut receive = vec![vec![]; size];
        let mut generation = digest(&[b"face-moment-jobs-v1", &epoch]);
        let mut labels = Encoder::new();
        let n = faces.len();
        let mut count = 0;
        // An emitter has no control over validation. Even an ignored extra
        // or invalid producer must poison this attempt before agreement.
        let mut push = |dest: usize| -> Wire<()> {
            let j = count;
            let (left, right, row) = faces.next().ok_or("too many flux producers")?;
            let a = *cut.owners.get(left).ok_or("moment left owner")?;
            let b = *cut
                .owners
                .get(right.ok_or("moment boundary")?)
                .ok_or("moment right owner")?;
            let incident = a == cut.rank || b == cut.rank;
            if dest >= size
                || incident != row.is_some_and(|f| f.detail.is_some())
                || incident != row.is_some_and(|f| f.checked_polygon().is_ok())
            {
                return Err("inconsistent flux moment ownership".into());
            }
            labels.usize(dest);
            if dest != a && dest != b {
                if cut.rank == a {
                    send[dest].push(j);
                }
                if cut.rank == dest {
                    receive[a].push(j);
                }
            }

            count += 1;
            if count % TILE == 0 || count == n {
                let tile = std::mem::take(&mut labels);
                generation = digest(&[&generation, &tile.finish()]);
            }
            Ok(())
        };
        let mut checked = Ok(());
        assign(&mut |dest| {
            if checked.is_ok() {
                checked = push(dest);
            }
        })?;
        checked?;
        if count != n {
            return Err("missing flux producers".into());
        }
        Ok(Self {
            rank: cut.rank,
            generation,
            send,
            receive,
        })
    }

    fn pack<'a>(&self, local: impl Fn(usize) -> Wire<&'a SharedFace3>) -> Wire<Vec<Vec<u8>>> {
        self.send
            .iter()
            .enumerate()
            .map(|(dest, ordinals)| {
                if ordinals.is_empty() {
                    return Ok(vec![]);
                }
                let mut w = Encoder::new();
                w.bytes(&self.generation);
                w.usize(self.rank);
                w.usize(dest);
                w.usize(ordinals.len());
                for &j in ordinals {
                    w.usize(j);
                    incident::write_tensor(&mut w, &mesh(local(j)?.covariance())?);
                }
                Ok(seal(TENSORS, &w.finish()))
            })
            .collect()
    }

    fn read(&self, packets: &[Vec<u8>]) -> Wire<Vec<(usize, Tensor3)>> {
        if packets.len() != self.receive.len() {
            return Err("flux moment peer count".into());
        }
        let mut tensors = Vec::new();
        for (source, (packet, expected)) in packets.iter().zip(&self.receive).enumerate() {
            if expected.is_empty() {
                if !packet.is_empty() {
                    return Err("unsolicited flux moments".into());
                }
                continue;
            }
            let mut d = Decoder::new(unseal(packet, TENSORS)?);
            if d.bytes()? != self.generation
                || d.usize()? != source
                || d.usize()? != self.rank
                || d.usize()? != expected.len()
            {
                return Err("misrouted or stale flux moments".into());
            }
            for &j in expected {
                if d.usize()? != j {
                    return Err("wrong flux moment ordinal".into());
                }
                tensors.push((j, incident::read_tensor(&mut d)?));
            }
            d.finish()?;
        }
        Ok(tensors)
    }
}

fn receipts(packets: &[Vec<u8>]) -> Vec<Vec<u8>> {
    packets
        .iter()
        .map(|p| {
            if p.is_empty() {
                vec![]
            } else {
                digest(&[p]).to_vec()
            }
        })
        .collect()
}

pub(in super::super) fn complete(
    geometry: &mut ValidatedGeometry3,
    cut: SupportCut<'_>,
    jobs: Assignment<'_>,
    generation: [u8; 32],
    layout: &dyn Exchange,
    team: Option<&RankTeam>,
) -> Wire<[usize; 4]> {
    let size = layout.rank_count().get();
    let plan = agree(
        layout,
        on_team(team, || {
            let faces = geometry
                .face_endpoints()
                .enumerate()
                .map(|(j, e)| (e.left, e.right, geometry.local_face(j).ok()));
            Plan::stream(faces, cut, generation, size, |emit| match jobs {
                Assignment::Rows(assign) => {
                    assign(geometry)?.into_iter().for_each(emit);
                    Ok(())
                }
                Assignment::Stream(assign) | Assignment::Compact(assign) => assign(geometry, emit),
            })
        }),
    )?;
    layout.agree_bytes(&plan.generation)?;
    let sent = agree(
        layout,
        on_team(team, || plan.pack(|j| mesh(geometry.local_face(j)))),
    )?;
    let received = agree(layout, layout.direct_messages(&sent))?;
    let imported = agree(layout, on_team(team, || plan.read(&received)))?;
    let returned = agree(layout, layout.direct_messages(&receipts(&received)))?;
    let projections = agree(
        layout,
        if returned == receipts(&sent) {
            mesh(geometry.prepare_tensors(&imported))
        } else {
            Err("flux moment receipt mismatch".into())
        },
    )?;
    let bytes = 16 * (size - 1)
        + received
            .iter()
            .chain(&returned)
            .map(Vec::len)
            .sum::<usize>();
    let count = imported.len();
    geometry.install_tensors(imported, projections);
    let resident = geometry.faces.iter().filter(|f| f.detail.is_some()).count();
    Ok([resident, plan.send.iter().map(Vec::len).sum(), count, bytes])
}

#[cfg(test)]
mod tests {
    use super::super::super::tests::fixture;
    use super::*;

    fn rows(
        faces: &[SharedFace3],
    ) -> impl ExactSizeIterator<Item = (usize, Option<usize>, Option<&SharedFace3>)> {
        faces
            .iter()
            .map(|f| (f.left as usize, f.right.map(|k| k as usize), Some(f)))
    }

    impl Plan {
        fn build(
            faces: &[SharedFace3],
            cut: SupportCut<'_>,
            jobs: &[usize],
            epoch: [u8; 32],
            size: usize,
        ) -> Wire<Self> {
            Self::stream(rows(faces), cut, epoch, size, |emit| {
                jobs.iter().copied().for_each(emit);
                Ok(())
            })
        }
    }

    #[test]
    fn streamed_tensor_jobs_preserve_tiled_signatures_and_reject_bad_streams() -> Wire<()> {
        let (domain, sites) = fixture();
        let g = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let faces = g.geometry().faces();
        let owners = vec![0; sites.len()];
        let cut = SupportCut {
            rank: 0,
            owners: &owners,
        };
        for n in [TILE - 1, TILE, TILE + 1, 2 * TILE + 17] {
            let repeated: Vec<_> = faces.iter().cycle().take(n).cloned().collect();
            let labels: Vec<_> = (0..n).map(|j| (j * 7 + 1) % 96).collect();
            // All sites belong to rank zero. Compare with the original
            // complete 512-label tiles including a final partial tile.
            let mut generation = digest(&[b"face-moment-jobs-v1", &[42; 32]]);
            for tile in labels.chunks(TILE) {
                let mut packet = Encoder::new();
                for &r in tile {
                    packet.usize(r);
                }
                generation = digest(&[&generation, &packet.finish()]);
            }
            let mut send = vec![vec![]; 96];
            for (j, &r) in labels.iter().enumerate() {
                if r != 0 {
                    send[r].push(j);
                }
            }
            let old = Plan {
                rank: 0,
                generation,
                send,
                receive: vec![vec![]; 96],
            };
            let build = |owners: &[usize]| {
                Plan::stream(rows(&repeated), cut, [42; 32], 96, |emit| {
                    owners.iter().copied().for_each(emit);
                    Ok(())
                })
            };
            let streamed = build(&labels)?;
            assert_eq!(streamed.generation, old.generation);
            assert_eq!(streamed.send, old.send);
            assert_eq!(streamed.receive, old.receive);
            assert_eq!(
                streamed.pack(|j| Ok(&repeated[j]))?,
                old.pack(|j| Ok(&repeated[j]))?
            );
            assert!(build(&labels[1..]).is_err());
            let mut invalid = labels.clone();
            invalid.push(0);
            assert!(build(&invalid).is_err());
            invalid.pop();
            invalid[n / 2] = 96;
            assert!(build(&invalid).is_err());
            assert!(
                Plan::stream(rows(&repeated), cut, [42; 32], 96, |emit| {
                    labels.iter().copied().for_each(emit);
                    Err("failed after emission".into())
                })
                .is_err()
            );
            let remote: Vec<_> = repeated
                .iter()
                .cloned()
                .map(|mut f| {
                    f.detail = None;
                    f.polygon.clear();
                    f
                })
                .collect();
            let receiver = SupportCut { rank: 65, ..cut };
            let peer = Plan::stream(rows(&remote), receiver, [42; 32], 96, |emit| {
                labels.iter().copied().for_each(emit);
                Ok(())
            })?;
            assert_eq!(peer.receive[0], streamed.send[65]);
            assert_eq!(peer.generation, streamed.generation);
            assert!(
                Plan::stream(rows(&remote), cut, [42; 32], 96, |emit| {
                    labels.iter().copied().for_each(emit);
                    Ok(())
                })
                .is_err()
            );
        }
        Ok(())
    }

    #[test]
    fn flux_receiver_checks_every_ordinal_and_owner_generation() -> Wire<()> {
        let (domain, sites) = fixture();
        let g = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let faces = g.geometry().faces();
        let n = faces.len();
        let owners = vec![0; sites.len()];
        let jobs = vec![1; n];
        let cut = SupportCut {
            rank: 0,
            owners: &owners,
        };
        let producer = Plan::build(faces, cut, &jobs, [43; 32], 3)?;
        let mut remote = faces.to_vec();
        for f in &mut remote {
            f.detail = None;
            f.polygon.clear();
        }
        let other = SupportCut { rank: 1, ..cut };
        let consumer = Plan::build(&remote, other, &jobs, [43; 32], 3)?;
        let packets = producer.pack(|j| Ok(&faces[j]))?;
        let mut wire = vec![packets[1].clone(), vec![], vec![]];
        let imported = consumer.read(&wire)?;
        assert_eq!(imported.len(), n);
        for (j, t) in imported {
            assert_eq!(
                mesh(faces[j].covariance())?.map(|r| r.map(f64::to_bits)),
                t.map(|r| r.map(f64::to_bits))
            );
            assert!(remote[j].covariance().is_err());
            assert!(remote[j].same_surface(&faces[j]));
            assert!(!remote[j].same_metrics(&faces[j]));
        }
        let idle = Plan::build(&remote, SupportCut { rank: 2, ..cut }, &jobs, [43; 32], 3)?;
        assert!(idle.read(&wire).is_err());
        assert!(idle.read(&[vec![], vec![], vec![]])?.is_empty());
        assert!(Plan::build(faces, cut, &jobs[1..], [43; 32], 3).is_err());
        assert!(Plan::build(faces, cut, &vec![3; n], [43; 32], 3).is_err());
        assert!(Plan::build(&remote, cut, &jobs, [43; 32], 3).is_err());
        assert!(
            Plan::build(&remote, other, &jobs, [44; 32], 3)?
                .read(&wire)
                .is_err()
        );
        assert!(consumer.read(&wire[..2]).is_err());
        let mut wrong = unseal(&wire[0], TENSORS)?.to_vec();
        // Eight-byte length and 32-byte generation, then source, target and count.
        wrong[64..72].copy_from_slice(&1u64.to_le_bytes());
        let altered = seal(TENSORS, &wrong);
        assert_ne!(
            receipts(&wire),
            receipts(&[altered.clone(), vec![], vec![]])
        );
        wire[0] = altered;
        assert!(consumer.read(&wire).is_err());
        wire[0].clear();
        assert!(consumer.read(&wire).is_err());
        Ok(())
    }
}
