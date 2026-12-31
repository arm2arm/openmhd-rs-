//! Each writer has one contiguous run per species. Split runs into small
//! checksummed pages so changing ownership never forces a reader to fetch
//! another process's entire run. The old layout is used only for indexing.
use super::{BAD, Error, Output};
use sha2::{Digest, Sha256};
use std::io::{Read, Seek, SeekFrom, Write};
use std::ops::Range;

const ROWS: usize = 256;
const HASH: usize = 32;
// A batch never crosses a writer or species boundary. Even at 120 bytes
// per row the entire buffer, including the 32 digests, fits below 1 MiB.
const BATCH: usize = 32;

#[cfg(test)]
mod transfers;

#[derive(Clone, Copy)]
enum Order {
    Gas { wind: bool },
    Field,
    Dark,
    Births,
}

/// A constant-size index. The file's writer count is data, never an
/// allocation request. Gas ranges start at multiples of 1,024. The other
/// two tables spread their extra rows over the ranks in different orders.
pub(super) struct Table {
    width: usize,
    count: usize,
    writers: usize,
    order: Order,
    start: u64,
}

impl Table {
    fn new(order: Order, count: usize, writers: usize, next: &mut u64) -> Self {
        let width = match order {
            Order::Dark => 7 * 8,
            Order::Field => 4 * 8,
            Order::Gas { wind: true } => 15 * 8,
            _ => 14 * 8,
        };
        let table = Self {
            width,
            count,
            writers,
            order,
            start: *next,
        };
        *next = table.offset(writers);
        table
    }

    fn bound(&self, rank: usize) -> usize {
        let (n, p) = (self.count, self.writers);
        match self.order {
            Order::Gas { .. } | Order::Field => (n.div_ceil(1024) * rank / p * 1024).min(n),
            Order::Dark => n * rank / p,
            Order::Births => n / p * rank + rank.min(n % p),
        }
    }

    fn offset(&self, rank: usize) -> u64 {
        let end = self.bound(rank);
        let pages = if matches!(self.order, Order::Gas { .. } | Order::Field) {
            end.div_ceil(ROWS)
        } else {
            // Each run has m or m+1 rows. One extra row needs another
            // checksum exactly when m is a multiple of the page size.
            let m = self.count / self.writers;
            let extra = end - rank * m;
            rank * m.div_ceil(ROWS) + if m.is_multiple_of(ROWS) { extra } else { 0 }
        };
        self.start + (end * self.width + pages * HASH) as u64
    }

    pub(super) fn part(&self, rank: usize) -> Range<usize> {
        self.bound(rank)..self.bound(rank + 1)
    }

    fn writer(&self, row: usize) -> usize {
        let (mut low, mut high) = (0, self.writers);
        while low + 1 < high {
            let mid = low + (high - low) / 2;
            if self.bound(mid) <= row {
                low = mid;
            } else {
                high = mid;
            }
        }
        low
    }

    pub(super) fn write(
        &self,
        file: &mut (impl Write + Seek),
        rank: usize,
        key: &[u8],
        mut record: impl FnMut(&mut Output, usize) -> Result<(), Error>,
    ) -> Result<(), Error> {
        if rank >= self.writers {
            return Err(BAD);
        }
        let n = self.part(rank).len();
        if n == 0 {
            return Ok(());
        }
        let pages = n.div_ceil(ROWS).min(BATCH);
        let mut buffer = Output(Vec::with_capacity(pages * (ROWS * self.width + HASH)));
        let mut offset = self.offset(rank);
        file.seek(SeekFrom::Start(offset))?;
        for first in (0..n).step_by(BATCH * ROWS) {
            buffer.0.clear();
            let stop = n.min(first + BATCH * ROWS);
            for start in (first..stop).step_by(ROWS) {
                let at = buffer.0.len();
                let end = stop.min(start + ROWS);
                for j in start..end {
                    record(&mut buffer, j)?;
                }
                if buffer.0.len() != at + (end - start) * self.width {
                    return Err(BAD);
                }
                let checksum = digest(key, offset + at as u64, &buffer.0[at..]);
                buffer.0.extend_from_slice(&checksum);
            }
            file.write_all(&buffer.0)?;
            offset += buffer.0.len() as u64;
        }
        if offset != self.offset(rank + 1) {
            return Err(BAD);
        }
        Ok(())
    }

    // Consume a contiguous range in file order. Pass the original writer
    // and its local row number to the decoder, also for interleaved star IDs.
    pub(super) fn read(
        &self,
        file: &mut (impl Read + Seek),
        own: Range<usize>,
        key: &[u8],
        mut record: impl FnMut(usize, usize, &[u8]) -> Result<(), Error>,
    ) -> Result<(), Error> {
        if own.start > own.end || own.end > self.count {
            return Err(BAD);
        }
        if own.is_empty() {
            return Ok(());
        }
        let stride = ROWS * self.width + HASH;
        // An unaligned request may span one more page than its length implies.
        let mut buffer = vec![0; (own.len().div_ceil(ROWS) + 1).min(BATCH) * stride];
        let mut at = own.start;
        let mut next = None;
        while at < own.end {
            let writer = self.writer(at);
            let part = self.part(writer);
            let page = (at - part.start) / ROWS;
            let first = part.start + page * ROWS;
            let pages = (own.end.min(part.end) - first).div_ceil(ROWS).min(BATCH);
            let stop = part.end.min(first + ROWS * pages);
            let offset = self.offset(writer) + (page * stride) as u64;
            if next.is_none() {
                file.seek(SeekFrom::Start(offset))?;
            } else if next != Some(offset) {
                return Err(BAD);
            }
            let bytes = (stop - first) * self.width + pages * HASH;
            file.read_exact(&mut buffer[..bytes])?;
            next = Some(offset + bytes as u64);
            for (p, start) in (first..stop).step_by(ROWS).enumerate() {
                let end = stop.min(start + ROWS);
                let pos = p * stride;
                let split = pos + (end - start) * self.width;
                let data = &buffer[pos..split];
                if digest(key, offset + pos as u64, data) != buffer[split..split + HASH] {
                    return Err(BAD);
                }
                for i in at..end.min(own.end) {
                    let j = (i - start) * self.width;
                    record(writer, i - part.start, &data[j..j + self.width])?;
                }
                at = end;
            }
        }
        Ok(())
    }
}

fn digest(key: &[u8], offset: u64, data: &[u8]) -> [u8; HASH] {
    Sha256::new()
        .chain_update(key)
        .chain_update(offset.to_le_bytes())
        .chain_update(data)
        .finalize()
        .into()
}

pub(super) struct Layout {
    pub gas: Table,
    pub dark: Table,
    pub stars: Table,
    pub field: Option<Table>,
    pub length: u64,
}

impl Layout {
    pub(super) fn with_field(mut self, magnetic: bool) -> Self {
        if magnetic {
            self.field = Some(Table::new(
                Order::Field,
                self.gas.count,
                self.gas.writers,
                &mut self.length,
            ));
        }
        self
    }

    pub(super) fn new(writers: usize, counts: [usize; 3], wind: bool) -> Result<Self, Error> {
        let [cells, dark, stars] = counts;
        // Gas names in the distributed mesh are u32, and all gravity
        // catalogue indices must survive the f64 exchanges exactly.
        if writers == 0
            || writers > i32::MAX as usize
            || cells == 0
            || cells >= u32::MAX as usize
            || counts
                .iter()
                .any(|&n| n > (1 << 53) || n.checked_mul(writers).is_none())
            || cells + dark + stars >= 1 << 53
        {
            return Err(BAD);
        }
        let mut length = super::HEADER as u64;
        Ok(Self {
            gas: Table::new(Order::Gas { wind }, cells, writers, &mut length),
            dark: Table::new(Order::Dark, dark, writers, &mut length),
            stars: Table::new(Order::Births, stars, writers, &mut length),
            field: None,
            length,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    #[test]
    fn page_prefixes_cover_empty_partial_and_split_runs() {
        let writers = 7;
        for count in [1, 255, 256, 257, 1024, 1025, 1791, 1792, 1793, 7183] {
            let layout = Layout::new(writers, [count; 3], false)
                .unwrap()
                .with_field(true);
            let gas = crate::gas::bounds(count, writers);
            let mut cursor = super::super::HEADER as u64;
            for table in [
                &layout.gas,
                &layout.dark,
                &layout.stars,
                layout.field.as_ref().unwrap(),
            ] {
                for rank in 0..writers {
                    let expected = match table.order {
                        Order::Gas { .. } | Order::Field => gas[rank + 1] - gas[rank],
                        Order::Dark => mhd_parallel::peers::range(rank, writers, count).len(),
                        Order::Births => (rank..count).step_by(writers).count(),
                    };
                    assert_eq!(table.part(rank).len(), expected);
                    assert_eq!(table.offset(rank), cursor);
                    cursor += (table.width * expected + expected.div_ceil(ROWS) * HASH) as u64;
                }
                assert_eq!(table.bound(writers), count);
            }
            assert_eq!(layout.length, cursor);
        }
        let count = 1793;
        let layout = Layout::new(writers, [64, 0, count], false).unwrap();
        let table = layout.stars;
        let mut file = Cursor::new(Vec::new());
        for r in 0..writers {
            table
                .write(&mut file, r, b"start", |out, j| {
                    out.put(&[(r + writers * j) as f64; 14]);
                    Ok(())
                })
                .unwrap();
        }
        assert_eq!(file.into_inner().len() as u64, layout.length);
    }

    #[test]
    fn new_reader_checks_even_the_unused_prefix_of_a_partial_page() {
        let layout = Layout::new(1, [64, 513, 0], false).unwrap();
        let mut file = Cursor::new(Vec::new());
        layout
            .dark
            .write(&mut file, 0, b"start", |out, j| {
                out.put(&[j as f64; 7]);
                Ok(())
            })
            .unwrap();
        let mut found = Vec::new();
        layout
            .dark
            .read(&mut file, 227..513, b"start", |rank, j, bytes| {
                assert_eq!(rank, 0);
                let value = f64::from_le_bytes(bytes[..8].try_into().unwrap());
                assert_eq!(j as f64, value);
                found.push(j);
                Ok(())
            })
            .unwrap();
        assert_eq!(found, (227..513).collect::<Vec<_>>());
        file.get_mut()[layout.dark.start as usize] ^= 1;
        assert!(
            layout
                .dark
                .read(&mut file, 227..513, b"start", |_, _, _| Ok(()))
                .is_err()
        );
    }
}
