use super::*;
use std::io::{self, Cursor};

#[derive(Default)]
struct Memory {
    file: Cursor<Vec<u8>>,
    writes: Vec<(u64, usize)>,
    reads: Vec<(u64, usize)>,
    seeks: usize,
    fail_write: Option<usize>,
}

impl Write for Memory {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        if self.fail_write == Some(self.writes.len()) {
            return Err(io::Error::other("write error on later batch"));
        }
        self.writes.push((self.file.position(), data.len()));
        self.file.write(data)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.file.flush()
    }
}

impl Read for Memory {
    fn read(&mut self, data: &mut [u8]) -> io::Result<usize> {
        self.reads.push((self.file.position(), data.len()));
        self.file.read(data)
    }
}

impl Seek for Memory {
    fn seek(&mut self, from: SeekFrom) -> io::Result<u64> {
        self.seeks += 1;
        self.file.seek(from)
    }
}

const KEY: &[u8] = b"metadata";
fn row(out: &mut Output, rank: usize, local: usize, width: usize) {
    let n = (rank * 100000 + local) as u64;
    for i in 0..width / 8 {
        out.0.extend_from_slice(&(n + i as u64).to_le_bytes());
    }
}

fn encode(table: &Table, mem: &mut Memory) {
    for rank in 0..table.writers {
        table
            .write(mem, rank, KEY, |out, i| {
                row(out, rank, i, table.width);
                Ok(())
            })
            .unwrap();
    }
}

#[test]
fn same_page_stream() {
    for wind in [true, false] {
        let n = 3 * BATCH * ROWS + 1027;
        let layout = Layout::new(3, [n, n - 1, n + 1], wind).unwrap();
        let mut file = Memory::default();
        let mut reference = vec![0; super::super::HEADER];
        for table in [&layout.gas, &layout.dark, &layout.stars] {
            encode(table, &mut file);
            for rank in 0..table.writers {
                let len = table.part(rank).len();
                for first in (0..len).step_by(ROWS) {
                    let offset = reference.len();
                    let mut page = Output(Vec::new());
                    for j in first..(first + ROWS).min(len) {
                        row(&mut page, rank, j, table.width);
                    }
                    reference.extend_from_slice(&page.0);
                    reference.extend_from_slice(&digest(KEY, offset as u64, &page.0));
                }
            }
        }
        assert_eq!(file.file.get_ref().len() as u64, layout.length);
        assert!(reference == *file.file.get_ref());
    }
}

#[test]
fn bounded_io_calls() {
    let n = BATCH * ROWS * 2 + 9;
    let gas = Layout::new(1, [n, 0, 0], true).unwrap().gas;
    let mut file = Memory::default();
    encode(&gas, &mut file);
    let stride = ROWS * gas.width + HASH;
    assert_eq!(file.writes.len(), 3);
    assert_eq!(file.writes[0].1, BATCH * stride);
    assert_eq!(file.writes[2].1, 9 * gas.width + HASH);
    assert!(file.writes.iter().all(|(_, n)| *n < 1024 * 1024));
    let mut count = 0;
    gas.read(&mut file, 1..n - 3, KEY, |_, i, _| {
        count += 1;
        assert_eq!(count, i);
        Ok(())
    })
    .unwrap();
    assert_eq!(count, n - 4);
    assert_eq!(file.reads, file.writes);
    assert_eq!(file.seeks, 2);
}

#[test]
fn changed_reader_period() {
    let n = 5 * BATCH * ROWS + 2;
    let table = Layout::new(5, [1, 0, n], false).unwrap().stars;
    let mut file = Memory::default();
    encode(&table, &mut file);
    let mut found = 0;
    for r in 0..7 {
        let part = mhd_parallel::peers::range(r, 7, n);
        let mut want = part.start;
        table
            .read(&mut file, part.clone(), KEY, |writer, i, bytes| {
                let mut reference = Output(Vec::new());
                row(&mut reference, writer, i, table.width);
                assert_eq!(bytes, reference.0);
                assert_eq!(want, table.bound(writer) + i);
                want += 1;
                Ok(())
            })
            .unwrap();
        assert_eq!(want, part.end);
        found += part.len();
    }
    assert_eq!(found, n);
    assert_eq!(file.seeks, 5 + 7);
    file.reads.clear();
    let a = table.offset(2);
    let i = table.bound(2);
    table
        .read(&mut file, i + ROWS - 1..i + ROWS + 1, KEY, |_, _, _| Ok(()))
        .unwrap();
    assert_eq!(file.reads, vec![(a, 2 * (table.width * ROWS + HASH))]);
}

#[test]
fn empty_writers_and_ranges() {
    let table = Layout::new(9, [1, 2, 0], false).unwrap().dark;
    let mut file = Memory::default();
    encode(&table, &mut file);
    assert_eq!(file.writes.len(), 2);
    assert_eq!(file.seeks, 2);
    table
        .read(&mut file, 1..1, KEY, |_, _, _| panic!())
        .unwrap();
    assert_eq!(file.seeks, 2);
    assert!(file.reads.is_empty());
    let mut owners = Vec::new();
    table
        .read(&mut file, 0..2, KEY, |rank, _, _| {
            owners.push(rank);
            Ok(())
        })
        .unwrap();
    assert_eq!(owners, [4, 8]);
    assert!(table.read(&mut file, 0..3, KEY, |_, _, _| Ok(())).is_err());
    assert!(table.write(&mut file, 9, KEY, |_, _| Ok(())).is_err());
}

#[test]
fn late_corruption_and_truncation() {
    let n = BATCH * ROWS + 7;
    let table = Layout::new(1, [1, n, 0], false).unwrap().dark;
    let mut file = Memory::default();
    encode(&table, &mut file);
    let run = |mem: &mut Memory| table.read(mem, 2..n - 4, KEY, |_, _, _| Ok(()));
    run(&mut file).unwrap();
    let end = file.file.get_ref().len();
    // Damage an unrequested suffix byte in the final checksummed page.
    file.file.get_mut()[end - HASH - 1] ^= 1;
    assert!(run(&mut file).is_err());
    file.file.get_mut()[end - HASH - 1] ^= 1;
    file.file.get_mut().truncate(end - 1);
    assert!(run(&mut file).is_err());
}

#[test]
fn failed_write_stays_failed() {
    let n = BATCH * ROWS + 1;
    let table = Layout::new(1, [n, 0, 0], false).unwrap().gas;
    let mut file = Memory {
        fail_write: Some(1),
        ..Memory::default()
    };
    assert!(
        table
            .write(&mut file, 0, KEY, |out, i| {
                row(out, 0, i, table.width);
                Ok(())
            })
            .is_err()
    );
    assert_eq!(file.writes.len(), 1);
    let mut file = Memory::default();
    assert!(
        table
            .write(&mut file, 0, KEY, |out, i| {
                if i != ROWS + 1 {
                    row(out, 0, i, table.width);
                }
                Ok(())
            })
            .is_err()
    );
    assert!(file.writes.is_empty());
}
