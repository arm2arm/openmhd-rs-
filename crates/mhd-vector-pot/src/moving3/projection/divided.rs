//! Curl rows and columns divided among the peers of one lattice solve.
//!
//! Each process assembles the rows of its own cells and receives the entries
//! of its own columns from the processes that hold their rows. Only the
//! diagonal is stored everywhere. All coefficients have the bits of the
//! complete matrix, and columns list their rows in the same ascending order.
use super::*;
use parallel::peers::{self, Peers};
use std::borrow::Cow;

/// Numbers per sent entry: row, column and three weights.
const ENTRY: usize = 5;

type Entries = Vec<(usize, Vec3)>;
/// A held row, or the copy of a foreign one.
pub(super) type RowView<'a> = Cow<'a, [(usize, Vec3)]>;

/// Indices relative to a block, sorted within each dependency class.
pub(super) struct Rows {
    pub(super) interior: Vec<usize>,
    pub(super) boundary: Vec<usize>,
}

impl ScreenedCurl {
    /// Classify each row separately, including structural zero weights.
    /// Two rows in the same plane can depend on different peers.
    pub(super) fn row_plan(&self, block: Range<usize>, own: &Range<usize>) -> Rows {
        let (interior, boundary) = (0..block.len()).partition(|&k| {
            self.rows[block.start + k]
                .iter()
                .all(|(j, _)| own.contains(j))
        });
        Rows { interior, boundary }
    }

    /// The part of one process. `mine` holds the area-weighted rows of the
    /// cells in `own`, or `None` after an error. If one process had an error,
    /// every process gets `None`.
    pub(super) fn divide(
        peers: &dyn Peers,
        volumes: &[f64],
        own: Range<usize>,
        mine: Option<Vec<Row<Vec3>>>,
        method: InductionCorrection3,
        width: Vec3,
    ) -> Result<Option<Self>> {
        let good = peers::agree(mine.is_some());
        let Some(mine) = mine.filter(|_| good) else {
            return Ok(None);
        };
        let (count, rank, size) = (volumes.len(), peers.rank(), peers.size());
        let scaled = parallel::map_indexed(own.len(), CELL_GRAIN, |k| -> Entries {
            let v = volumes[own.start + k];
            let row = mine[k].iter();
            row.map(|(&j, w)| (j, w.map(|x| x / v))).collect()
        });
        parallel::discard(mine);
        let mut rows = vec![Vec::new(); own.start];
        rows.extend(scaled);
        rows.resize(count, Vec::new());

        let cells = |r| team::own_cells(count, method, r, size).unwrap_or_default();
        let sent = parallel::map_indexed(size, NonZeroUsize::MIN, |r| {
            let (wanted, mut message) = (cells(r), Vec::new());
            for i in own.clone().filter(|_| r != rank) {
                let row = &rows[i];
                let from = row.partition_point(|e| e.0 < wanted.start);
                for &(j, [a, b, c]) in row[from..].iter().take_while(|e| e.0 < wanted.end) {
                    message.extend([i as f64, j as f64, a, b, c]);
                }
            }
            message
        });
        let found = peers::timed(Some(peers), "matrix messages", || {
            peers::exchange_sized(peers, sent)
        })?;
        // Processes hold ascending ranges of rows, so that their entries
        // follow each other in the order of the ranks.
        let place = |columns: &mut [Entries], messages: &[Vec<f64>]| {
            for entry in messages.iter().flat_map(|m| m.as_chunks::<ENTRY>().0) {
                let weight = [entry[2], entry[3], entry[4]];
                columns[entry[1] as usize].push((entry[0] as usize, weight));
            }
        };
        let mut transpose = vec![Vec::new(); count];
        place(&mut transpose, &found[..rank]);
        let middle = columns_of(&rows, &|j| own.contains(&j));
        for (column, part) in transpose.iter_mut().zip(middle) {
            if column.is_empty() {
                *column = part;
            } else {
                column.extend(part);
            }
        }
        place(&mut transpose, &found[rank + 1..]);

        let diagonal = parallel::map_indexed(own.len(), CELL_GRAIN, |k| {
            column_size(&transpose[own.start + k], volumes)
        });
        let all = peers::share(peers, diagonal.into_flattened())?.concat();
        let diagonal: Vec<Vec3> = all
            .as_chunks::<3>()
            .0
            .iter()
            .map(|v| [v[0], v[1], v[2]])
            .collect();
        if diagonal.len() != count {
            return Err("incomplete diagonal of a divided matrix".into());
        }
        let mut part =
            Self::with_screen(volumes.to_vec(), rows, transpose, diagonal, method, width)?;
        part.divided = Some(own);
        Ok(Some(part))
    }

    /// The rows of `cells`, also on a process that holds only a part. `None`
    /// after an incomplete message.
    pub(super) fn selected_rows(
        &self,
        cells: &[usize],
        peers: Option<&dyn Peers>,
    ) -> Option<Vec<RowView<'_>>> {
        let Some(own) = &self.divided else {
            return Some(cells.iter().map(|&i| self.rows[i][..].into()).collect());
        };
        let mut message = Vec::new();
        for (k, &i) in cells.iter().enumerate().filter(|(_, i)| own.contains(i)) {
            for &(j, [a, b, c]) in &self.rows[i] {
                message.extend([k as f64, j as f64, a, b, c]);
            }
        }
        let mut rows = vec![Vec::new(); cells.len()];
        for message in peers::share(peers?, message).ok()? {
            for entry in message.as_chunks::<ENTRY>().0 {
                let weight = [entry[2], entry[3], entry[4]];
                rows[entry[0] as usize].push((entry[1] as usize, weight));
            }
        }
        Some(rows.into_iter().map(Cow::Owned).collect())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn peers_hold_their_parts_of_the_complete_matrix() {
        let method = InductionCorrection3::MeshScaledResidualLattice;
        let op = lattice::tests::displaced(6);
        let full = ScreenedCurl::new(&op, method).unwrap();
        assert!(full.divided.is_none());
        let picked = [215, 0, 77, 100];
        // More peers than planes leave some without cells.
        for size in [2, 5, 8] {
            let parts = peers::local::run(size, |_| {
                let part = ScreenedCurl::new(&op, method).unwrap();
                let peers = peers::current();
                let rows = part.selected_rows(&picked, peers.as_deref()).unwrap();
                for (row, &i) in rows.iter().zip(&picked) {
                    assert_eq!(row[..], full.rows[i][..]);
                }
                part
            });
            let mut next = 0;
            for part in &parts {
                let own = part.divided.clone().unwrap();
                assert_eq!(own.start, next);
                next = own.end;
                assert_eq!(part.diagonal, full.diagonal);
                assert_eq!(part.screen_scales, full.screen_scales);
                for i in 0..216 {
                    let held = own.contains(&i);
                    for (part, full) in
                        [(&part.rows, &full.rows), (&part.transpose, &full.transpose)]
                    {
                        assert_eq!(part[i][..], full[i][..if held { full[i].len() } else { 0 }]);
                    }
                }
                // Alone, a part must not act as the complete matrix.
                assert!(part.correction(&[[0.; 3]; 216], 1.).is_err());
                assert!(part.curl_free_part(&[[0.; 3]; 216], 1.).is_err());
            }
            assert_eq!(next, 216);
        }
    }

    /// Other methods and equal volumes, which may have a direct Fourier
    /// solve, keep the complete matrix.
    #[test]
    fn unsuited_matrices_stay_complete() {
        let op = lattice::tests::displaced(6);
        let regular = lattice::tests::regular(6);
        let lattice = InductionCorrection3::MeshScaledResidualLattice;
        for (op, method) in [
            (&op, InductionCorrection3::MeshScaledResidual),
            (&regular, lattice),
        ] {
            let full = ScreenedCurl::new(op, method).unwrap();
            for part in peers::local::run(3, |_| ScreenedCurl::new(op, method).unwrap()) {
                assert!(part.divided.is_none());
                assert_eq!(part.rows, full.rows);
                assert_eq!(part.transpose, full.transpose);
            }
        }
    }
}
