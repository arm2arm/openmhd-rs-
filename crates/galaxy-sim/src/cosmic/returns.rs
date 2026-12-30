//! Validate every force returned from a TreePM partition before using it.
//! One bad row must stop the whole solve, including peers with no local rows.

use super::{Vec3, peers, range};

pub(super) struct Catalogue<'a> {
    pub bounds: &'a [usize],
    pub dark: usize,
    pub stars: usize,
    pub hole: bool,
}

pub(super) struct Forces {
    pub pull: Vec<Vec3>,
    pub loads: Vec<(usize, f64)>,
}

impl Catalogue<'_> {
    /// Each peer supplies its own evaluation status, including a failed
    /// local field computation which sends no rows. Validate all returns
    /// before the common vote and any subsequent sink broadcast.
    pub fn receive(
        &self,
        rank: usize,
        rows: &[Vec<f64>],
        count: usize,
        field_ok: bool,
    ) -> Result<Forces, String> {
        let size = self.bounds.len() - 1;
        let cells = self.bounds[size];
        let gas = self.bounds[rank]..self.bounds[rank + 1];
        let dark = range(rank, size, self.dark);
        let star_start = cells + self.dark;
        let hole = star_start + self.stars;
        let place = |id: usize| {
            if id < cells {
                gas.contains(&id).then(|| id - gas.start)
            } else if id < star_start {
                let k = id - cells;
                dark.contains(&k).then(|| gas.len() + (k - dark.start))
            } else if id < hole {
                let k = id - star_start;
                (k % size == rank).then(|| gas.len() + dark.len() + k / size)
            } else {
                (id == hole && self.hole && rank == 0)
                    .then(|| gas.len() + dark.len() + self.stars.div_ceil(size))
            }
        };
        let mut pull = vec![[f64::NAN; 3]; count];
        let mut loads = vec![(0, 0.0); count];
        let mut found = 0;
        let valid = field_ok
            && rows.len() == size
            && rows.iter().enumerate().all(|(source, words)| {
                let (rows, tail) = words.as_chunks::<5>();
                tail.is_empty()
                    && rows.iter().all(|&[name, x, y, z, work]| {
                        let id = name as usize;
                        if name != id as f64
                            || ![x, y, z].iter().all(|v| v.is_finite())
                            || !(0.0..1e18).contains(&work)
                        {
                            return false;
                        }
                        let Some(i) = place(id).filter(|&i| i < count) else {
                            return false;
                        };
                        // Finite accelerations leave NaN available as the empty marker.
                        if !pull[i][0].is_nan() {
                            return false;
                        }
                        pull[i] = [x, y, z];
                        loads[i] = (source, work);
                        found += 1;
                        true
                    })
            });
        if !peers::agree(valid && found == count) {
            return Err("invalid or incomplete TreePM force returns".into());
        }
        Ok(Forces { pull, loads })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_parallel::peers::local;

    #[test]
    fn one_bad_return_rejects_all_owners_before_the_sink_broadcast() {
        let catalog = Catalogue {
            bounds: &[0, 2, 4],
            dark: 4,
            stars: 3,
            hole: true,
        };
        local::run(2, |rank| {
            let names: &[usize] = if rank == 0 {
                &[0, 1, 4, 5, 8, 10, 11]
            } else {
                &[2, 3, 6, 7, 9]
            };
            let mut rows = vec![vec![], vec![]];
            for (i, &id) in names.iter().enumerate() {
                rows[i % 2].extend([id as f64, id as f64 + 0.25, -1.0, 2.0, 1.0 + id as f64]);
            }
            let check = |rows: &[Vec<f64>], good| catalog.receive(rank, rows, names.len(), good);
            // Change only rank zero's message. The other rank still receives
            // exactly its expected rows and must join every rejection.
            for (index, bad) in [
                (0, 1.0), // duplicate ID plus one missing
                (0, 2.0), // another rank's gas, alias of local dark slot 0
                (0, 6.0), // another rank's dark particle
                (0, 9.0), // another rank's star
                (0, 12.0),
                (0, -0.5),
                (0, 0.25),
                (0, f64::NAN),
                (0, f64::INFINITY),
                (1, f64::NAN),
                (2, f64::INFINITY),
                (3, f64::NEG_INFINITY),
                (4, -1.0),
                (4, 1e18),
                (4, f64::NAN),
            ] {
                let mut changed = rows.clone();
                if rank == 0 {
                    changed[0][index] = bad;
                }
                assert!(check(&changed, true).is_err());
            }
            for removed in [1, 5] {
                let mut short = rows.clone();
                if rank == 0 {
                    let n = short[0].len();
                    short[0].truncate(n - removed);
                }
                assert!(check(&short, true).is_err());
            }
            let mut tail = rows.clone();
            if rank == 0 {
                tail[1].push(0.0);
            }
            assert!(check(&tail, true).is_err());
            assert!(check(&rows, rank != 0).is_err());
            let accepted = check(&rows, true).unwrap();
            for (i, &id) in names.iter().enumerate() {
                assert_eq!(accepted.pull[i], [id as f64 + 0.25, -1.0, 2.0]);
                assert_eq!(accepted.loads[i], (i % 2, 1.0 + id as f64));
            }
        });
    }

    #[test]
    fn empty_owner_accepts_only_empty_force_rows() {
        let catalog = Catalogue {
            bounds: &[0, 0, 1],
            dark: 0,
            stars: 0,
            hole: false,
        };
        local::run(2, |rank| {
            let mut rows = vec![vec![], vec![]];
            if rank == 1 {
                rows[0] = vec![0.0, 1.0, 2.0, 3.0, 0.0];
            }
            assert_eq!(
                catalog.receive(rank, &rows, rank, true).unwrap().pull.len(),
                rank
            );
            if rank == 0 {
                rows[0] = vec![1.0, 1.0, 2.0, 3.0, 0.0];
            }
            assert!(catalog.receive(rank, &rows, rank, true).is_err());
        });
    }
}
