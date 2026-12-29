//! Sparse matrix rows as entries in ascending order of their columns.
//!
//! The faces of a cell share most of their columns, and every fit lists its
//! samples in ascending order. So a merge of sorted lists adds the terms of a
//! face in one pass, where a map searches its tree for each term.
use std::collections::BTreeMap;

#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Row<V>(Vec<(usize, V)>);

impl<V> Default for Row<V> {
    fn default() -> Self {
        Self(Vec::new())
    }
}

impl<V> Row<V> {
    pub(crate) fn len(&self) -> usize {
        self.0.len()
    }
    pub(crate) fn is_empty(&self) -> bool {
        self.0.is_empty()
    }
    pub(crate) fn iter(&self) -> impl ExactSizeIterator<Item = (&usize, &V)> + Clone {
        self.0.iter().map(|(column, value)| (column, value))
    }
    pub(crate) fn values(&self) -> impl ExactSizeIterator<Item = &V> {
        self.0.iter().map(|entry| &entry.1)
    }
    /// Store a value and return the previous one of its column.
    pub(crate) fn insert(&mut self, column: usize, value: V) -> Option<V> {
        match self.0.binary_search_by_key(&column, |entry| entry.0) {
            Ok(k) => Some(std::mem::replace(&mut self.0[k].1, value)),
            Err(k) => {
                self.0.insert(k, (column, value));
                None
            }
        }
    }

    /// Call `add` on the value of each column in `terms`, which ascend. A
    /// missing column starts from zero, as in a map.
    pub(crate) fn merge<W>(
        &mut self,
        terms: impl Iterator<Item = (usize, W)> + Clone,
        mut add: impl FnMut(&mut V, W),
    ) where
        V: Default,
    {
        let mut at = 0;
        let mut missing = 0;
        for (column, _) in terms.clone() {
            while self.0.get(at).is_some_and(|entry| entry.0 < column) {
                at += 1;
            }
            missing += usize::from(self.0.get(at).is_none_or(|entry| entry.0 != column));
        }
        if missing > 0 {
            let mut old = std::mem::take(&mut self.0).into_iter().peekable();
            self.0 = Vec::with_capacity(old.len() + missing);
            for (column, _) in terms.clone() {
                while let Some(entry) = old.next_if(|entry| entry.0 <= column) {
                    self.0.push(entry);
                }
                if self.0.last().is_none_or(|entry| entry.0 != column) {
                    self.0.push((column, V::default()));
                }
            }
            self.0.extend(old);
        }
        let mut entries = self.0.iter_mut();
        let mut entry = entries.next();
        for (column, term) in terms {
            while entry.as_ref().is_some_and(|entry| entry.0 < column) {
                entry = entries.next();
            }
            if let Some(entry) = &mut entry {
                add(&mut entry.1, term);
            }
        }
    }
}

impl<V> FromIterator<(usize, V)> for Row<V> {
    /// Entries in any order. The last one of a column stays.
    fn from_iter<I: IntoIterator<Item = (usize, V)>>(entries: I) -> Self {
        let entries: Vec<_> = entries.into_iter().collect();
        if entries.is_sorted_by(|a, b| a.0 < b.0) {
            return Self(entries);
        }
        Self(BTreeMap::from_iter(entries).into_iter().collect())
    }
}

impl<V> From<BTreeMap<usize, V>> for Row<V> {
    fn from(map: BTreeMap<usize, V>) -> Self {
        Self(map.into_iter().collect())
    }
}

impl<V> IntoIterator for Row<V> {
    type Item = (usize, V);
    type IntoIter = std::vec::IntoIter<(usize, V)>;
    fn into_iter(self) -> Self::IntoIter {
        self.0.into_iter()
    }
}

/// The different columns of two lists in ascending order, and the place of each
/// entry of the lists among them.
pub(crate) fn union(lists: [&[usize]; 2]) -> (Vec<usize>, [Vec<usize>; 2]) {
    let mut columns = Vec::with_capacity(lists[0].len() + lists[1].len());
    if !lists.iter().all(|list| list.is_sorted()) {
        columns.extend(lists.iter().flat_map(|list| list.iter()));
        columns.sort_unstable();
        columns.dedup();
        let place = |column| columns.partition_point(|c| c < column);
        let places = lists.map(|list| list.iter().map(place).collect());
        return (columns, places);
    }
    let mut places = lists.map(|list| Vec::with_capacity(list.len()));
    let mut next = [0; 2];
    loop {
        let heads = [0, 1].map(|k| lists[k].get(next[k]).copied());
        let Some(column) = heads.into_iter().flatten().min() else {
            return (columns, places);
        };
        for k in 0..2 {
            while lists[k].get(next[k]) == Some(&column) {
                places[k].push(columns.len());
                next[k] += 1;
            }
        }
        columns.push(column);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn merged_terms_have_the_bits_of_a_map() {
        let term = |k: usize| ((k as f64) * 1.7).sin() * 10_f64.powi(k as i32 % 17 - 8);
        let mut map = BTreeMap::<usize, f64>::new();
        let mut row = Row::<f64>::default();
        for pass in 0..40_usize {
            let columns = (0..30).map(|k| (pass * 7) % 23 + 2 * k + pass % 2);
            let terms: Vec<_> = columns.map(|c| (c, term(31 * pass + c))).collect();
            for &(c, x) in &terms {
                *map.entry(c).or_default() += x;
            }
            row.merge(terms.iter().copied(), |sum, x| *sum += x);
            assert!(
                row.iter()
                    .map(|(c, v)| (*c, v.to_bits()))
                    .eq(map.iter().map(|(c, v)| (*c, v.to_bits())))
            );
        }
        row.merge(std::iter::empty::<(usize, f64)>(), |_, _| panic!());
        assert_eq!(row.len(), map.len());
        assert_eq!(row.insert(1000, 2.), None);
        assert_eq!(row.insert(1000, 3.), Some(2.));
        map.insert(1000, 3.);
        assert_eq!(Row::from(map.clone()), map.into_iter().collect());
    }

    #[test]
    fn a_union_places_every_entry() {
        for lists in [
            [&[1, 1, 4, 9][..], &[0, 4, 4, 5][..]],
            [&[][..], &[2, 3]],
            [&[5, 1, 5][..], &[3, 1]],
        ] {
            let (columns, places) = union(lists);
            assert!(columns.is_sorted_by(|a, b| a < b));
            for (list, places) in lists.iter().zip(&places) {
                assert!(list.iter().eq(places.iter().map(|&p| &columns[p])));
            }
            let all: std::collections::BTreeSet<_> = lists.concat().into_iter().collect();
            assert!(all.into_iter().eq(columns));
        }
    }
}
