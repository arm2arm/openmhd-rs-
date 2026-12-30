//! Adapter for the synchronized wave while its state, cell catalogue and
//! output scatter are still global. Never build Cells or share graph rows.
use super::super::{FaceRows, Incidence, SharedSweeps3, UnionFace, ValidatedGeometry3};
use super::*;
use std::ops::Range;

pub(in crate::three_d::sweeps) fn balance(
    peers: Arc<dyn Peers>,
    own: Range<usize>,
    start: &ValidatedGeometry3,
    end: &ValidatedGeometry3,
    predictor: bool,
    union: Result<Vec<UnionFace>>,
) -> Result<SharedSweeps3> {
    let team = Team::new(peers);
    let mut union = team.vote(union.ok())?;
    let cells: Vec<_> = own
        .clone()
        .map(|i| Volume {
            id: start.cells()[i].generator.id,
            volumes: [start.cells()[i].volume, end.cells()[i].volume],
        })
        .collect();
    let mut contacts = Vec::new();
    let mut positions = Vec::new();
    let rows: Option<Vec<_>> = union
        .iter()
        .enumerate()
        .map(|(i, f)| {
            let FaceKey3::Interior { lo, hi, .. } = f.key else {
                return None;
            };
            if lo == hi {
                return Some(FaceRows::SelfImage);
            }
            if f.sweep.weight != 0. {
                positions.push(i);
                contacts.push(Contact {
                    key: f.key,
                    raw: f.sweep.raw,
                    weight: f.sweep.weight,
                });
            }
            let index = |id| start.cell_by_id(id).map(|c| c.index() as usize);
            Some(FaceRows::Pair(index(lo)?, index(hi)?))
        })
        .collect();
    let rows = team.vote(rows)?;
    let (balance, stats) = solve(&team, &cells, &contacts)?;
    for (j, correction) in positions.into_iter().zip(balance.corrections) {
        union[j].sweep.correction = correction;
    }
    let owners: Vec<_> = start.cells().iter().map(|c| c.generator.id).collect();
    if mhd_parallel::profile::active() {
        use mhd_parallel::profile::{capacity, metric};
        metric("tmp.full.sweep_ids", capacity(&owners));
        metric("tmp.local.edges", capacity(&contacts));
        metric("tmp.local.union_faces", capacity(&union));
        metric("tmp.local.sweep_volumes", capacity(&cells));
    }
    let corrections = union.iter().map(|f| f.sweep.correction).collect();
    let incidence = Incidence::new(rows, corrections, owners.len());
    let endpoint_faces = union.iter().map(|f| f.sources).collect();
    Ok(SharedSweeps3 {
        start_epoch: start.epoch(),
        end_epoch: end.epoch(),
        predictor,
        faces: union.into_iter().map(|f| (f.key, f.sweep)).collect(),
        owners,
        own: Some(own),
        incidence,
        endpoint_faces,
        components: balance.components,
        max_raw_relative_defect: balance.max_raw_relative_defect,
        max_corrected_relative_defect: balance.max_corrected_relative_defect,
        max_relative_face_correction: balance.max_relative_face_correction,
        owned_stats: Some(stats),
    })
}
