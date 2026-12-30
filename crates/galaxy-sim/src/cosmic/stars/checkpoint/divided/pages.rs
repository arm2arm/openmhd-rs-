//! Each writer has one contiguous run per species. Split runs into small
//! checksummed pages so changing ownership never forces a reader to fetch
//! another process's entire run. The old layout is used only for indexing.
use super::{BAD, Error, Output};
use sha2::{Digest, Sha256};
use std::io::{Read, Seek, SeekFrom, Write};
use std::ops::Range;

const ROWS: usize = 256;
const HASH: usize = 32;

#[derive(Clone, Copy)]
enum Order {
    Gas,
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
            Order::Gas => (n.div_ceil(1024) * rank / p * 1024).min(n),
            Order::Dark => n * rank / p,
            Order::Births => n / p * rank + rank.min(n % p),
        }
    }

    fn offset(&self, rank: usize) -> u64 {
        let end = self.bound(rank);
        let pages = if matches!(self.order, Order::Gas) {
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
        let mut buffer = Output(Vec::with_capacity(ROWS * self.width));
        let mut offset = self.offset(rank);
        file.seek(SeekFrom::Start(offset))?;
        let n = self.part(rank).len();
        for start in (0..n).step_by(ROWS) {
            buffer.0.clear();
            let end = n.min(start + ROWS);
            for j in start..end {
                record(&mut buffer, j)?;
            }
            if buffer.0.len() != (end - start) * self.width {
                return Err(BAD);
            }
            file.write_all(&buffer.0)?;
            file.write_all(&digest(key, offset, &buffer.0))?;
            offset += (buffer.0.len() + HASH) as u64;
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
        let mut buffer = vec![0; ROWS * self.width];
        let mut at = own.start;
        while at < own.end {
            let writer = self.writer(at);
            let part = self.part(writer);
            let page = (at - part.start) / ROWS;
            let first = part.start + page * ROWS;
            let end = part.end.min(first + ROWS);
            let offset = self.offset(writer) + (page * (ROWS * self.width + HASH)) as u64;
            let data = &mut buffer[..(end - first) * self.width];
            file.seek(SeekFrom::Start(offset))?;
            file.read_exact(data)?;
            let mut checksum = [0; HASH];
            file.read_exact(&mut checksum)?;
            if digest(key, offset, data) != checksum {
                return Err(BAD);
            }
            for i in at..end.min(own.end) {
                let j = (i - first) * self.width;
                record(writer, i - part.start, &data[j..j + self.width])?;
            }
            at = end;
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
    pub length: u64,
}

impl Layout {
    pub(super) fn new(writers: usize, counts: [usize; 3]) -> Result<Self, Error> {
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
            gas: Table::new(Order::Gas, cells, writers, &mut length),
            dark: Table::new(Order::Dark, dark, writers, &mut length),
            stars: Table::new(Order::Births, stars, writers, &mut length),
            length,
        })
    }
}
