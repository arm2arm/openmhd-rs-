//! Arrays that a box keeps from stage to stage.
//!
//! A stage needs about ten arrays with a row for each cell or face. Giving their memory
//! back and asking for new pages took a box of 512² cells on 48 cores longer than most
//! of the work on them, because one thread has to do it.
use super::{GRAIN, Sum, parallel};
use std::{
    any::Any,
    fmt,
    num::NonZeroUsize,
    ops::{Deref, DerefMut, Range},
    sync::{Arc, Mutex},
};

/// The arrays not in use. Clones share them.
#[derive(Clone, Default)]
pub(super) struct Store(Arc<Mutex<Vec<Box<dyn Any + Send>>>>);

/// An array that returns to its store.
pub(super) struct Kept<T: Send + 'static> {
    values: Vec<T>,
    store: Store,
}

impl Store {
    /// An array of this length with old values, if there is one.
    fn find<T: Send + 'static>(&self, len: usize) -> Option<Vec<T>> {
        let mut free = self.0.lock().unwrap_or_else(|broken| broken.into_inner());
        let fits = |any: &Box<dyn Any + Send>| {
            let values = any.downcast_ref::<Vec<T>>();
            values.is_some_and(|values| values.len() == len)
        };
        let at = free.iter().position(fits)?;
        free.swap_remove(at).downcast().ok().map(|values| *values)
    }

    pub fn keep<T: Send + 'static>(&self, values: Vec<T>) -> Kept<T> {
        let store = self.clone();
        Kept { values, store }
    }

    /// As [`parallel::map_indexed`].
    pub fn map<T: Send + 'static>(
        &self,
        len: usize,
        work: impl Fn(usize) -> T + Sync + Send,
    ) -> Kept<T> {
        self.keep(match self.find(len) {
            Some(mut values) => {
                parallel::fill_indexed(&mut values, GRAIN, work);
                values
            }
            None => parallel::map_indexed(len, GRAIN, work),
        })
    }

    /// An array that `work` fills in blocks, and what it returns for each of them.
    /// `spare` is the first value of new memory.
    pub fn blocks<T: Copy + Send + Sync + 'static, S: Send>(
        &self,
        len: usize,
        block: NonZeroUsize,
        spare: T,
        work: impl Fn(usize, &mut [T]) -> S + Sync + Send,
    ) -> (Kept<T>, Vec<S>) {
        let new = || parallel::map_indexed(len, GRAIN, |_| spare);
        let mut values = self.find(len).unwrap_or_else(new);
        let found = parallel::update_blocks(&mut values, block, work);
        (self.keep(values), found)
    }
}

impl fmt::Debug for Store {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        out.write_str("Store")
    }
}

impl<T: Send + 'static> Kept<T> {
    /// Takes the array out of the store for good.
    pub fn into_vec(mut self) -> Vec<T> {
        std::mem::take(&mut self.values)
    }
}

#[cfg(test)]
impl<T: Send + 'static> From<Vec<T>> for Kept<T> {
    fn from(values: Vec<T>) -> Self {
        Store::default().keep(values)
    }
}

impl<T: Send + 'static> Drop for Kept<T> {
    fn drop(&mut self) {
        if !self.values.is_empty() {
            let values = Box::new(std::mem::take(&mut self.values));
            let free = self.store.0.lock();
            free.unwrap_or_else(|broken| broken.into_inner())
                .push(values);
        }
    }
}

impl<T: Send + 'static> Deref for Kept<T> {
    type Target = [T];
    fn deref(&self) -> &[T] {
        &self.values
    }
}

impl<T: Send + 'static> DerefMut for Kept<T> {
    fn deref_mut(&mut self) -> &mut [T] {
        &mut self.values
    }
}

const BLOCK: usize = 2048;

/// The results of `work` for blocks of fixed length, which do not depend on the team.
pub(super) fn in_blocks<T: Send>(
    len: usize,
    work: impl Fn(Range<usize>) -> T + Sync + Send,
) -> Vec<T> {
    parallel::map_indexed(len.div_ceil(BLOCK), NonZeroUsize::MIN, |k| {
        work(k * BLOCK..len.min((k + 1) * BLOCK))
    })
}

/// Sums of the blocks first and then of all, each with [`Sum`].
pub(super) fn sums<const N: usize>(
    len: usize,
    term: impl Fn(usize) -> [f64; N] + Sync + Send,
) -> [f64; N] {
    let add = |mut sums: [Sum; N], row: [f64; N]| {
        for (sum, value) in sums.iter_mut().zip(row) {
            sum.add(value);
        }
        sums
    };
    let block = |range: Range<usize>| {
        let sums = range.map(&term).fold([Sum::default(); N], add);
        sums.map(Sum::total)
    };
    let blocks = in_blocks(len, block);
    blocks
        .into_iter()
        .fold([Sum::default(); N], add)
        .map(Sum::total)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arrays_return_and_are_used_again() {
        let store = Store::default();
        let shelf = || store.0.lock().unwrap().len();
        let first = store.map(5000, |i| i as f64);
        let place = first.as_ptr();
        // It is in use, so this is another one.
        let second = store.map(5000, |_| 0.0);
        assert_ne!(second.as_ptr(), place);
        drop(first);
        assert_eq!(shelf(), 1);
        // The type and the length must fit.
        let other = store.map(5000, |i| i as u64);
        let short = store.map(4999, |_| 0.0);
        assert_eq!(shelf(), 1);
        let third = store.map(5000, |i| 2.0 * i as f64);
        assert_eq!(shelf(), 0);
        assert_eq!(third.as_ptr(), place);
        assert!(third.iter().enumerate().all(|(i, x)| *x == 2.0 * i as f64));
        // An array that leaves does not come back.
        assert_eq!(third.into_vec().len(), 5000);
        assert_eq!(shelf(), 0);
        drop((second, other, short));
        assert_eq!(shelf(), 3);
    }

    #[test]
    fn sums_do_not_depend_on_the_team() {
        let term = |i: usize| {
            let x = (i as f64 * 0.7).sin() * 10_f64.powi(i as i32 % 13);
            [x, -x, 1.0]
        };
        let one = sums(10_001, term);
        assert_eq!(one[0], -one[1]);
        assert_eq!(one[2], 10_001.0);
        let exact = (0..10_001)
            .map(|i| term(i)[0])
            .fold(Sum::default(), |mut sum, x| {
                sum.add(x);
                sum
            });
        assert!((one[0] - exact.total()).abs() < 1e-3, "{one:?}");
        for threads in [2, 5] {
            let team = parallel::with_threads(threads, || sums(10_001, term));
            assert_eq!(team.unwrap(), one);
        }
    }
}
