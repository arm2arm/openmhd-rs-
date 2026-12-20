//! Threaded peer exchange for geometry controls without an MPI installation.
use mhd_io::{Decoder, Encoder};
use std::num::NonZeroUsize;
type Wire<T> = Result<T, String>;
use mhd_parallel::layout::Layout;
use std::sync::mpsc::{Receiver, Sender, channel};
use std::time::Duration;

#[derive(Default)]
pub(super) struct Rank {
    pub(super) id: usize,
    send: Vec<Sender<Vec<u8>>>,
    receive: Vec<Receiver<Vec<u8>>>,
}

impl Rank {
    pub(super) fn network(n: usize) -> Vec<Self> {
        let mut ranks: Vec<_> = (0..n)
            .map(|id| Self {
                id,
                ..Self::default()
            })
            .collect();
        let mut inboxes: Vec<Vec<_>> = (0..n).map(|_| Vec::new()).collect();
        for src in &mut ranks {
            for dst in &mut inboxes {
                let (s, r) = channel();
                src.send.push(s);
                dst.push(r);
            }
        }
        for (r, inbox) in ranks.iter_mut().zip(inboxes) {
            r.receive = inbox;
        }
        ranks
    }

    fn broadcast(&self, piece: Vec<u8>) -> Wire<Vec<Vec<u8>>> {
        self.peer_messages(&vec![piece; self.send.len()])
    }
}

impl Layout for Rank {
    fn rank(&self) -> usize {
        self.id
    }
    fn ranks(&self) -> NonZeroUsize {
        NonZeroUsize::new(self.send.len()).unwrap()
    }

    fn agree(&self, data: &[u8]) -> Wire<()> {
        if self
            .broadcast(data.to_vec())?
            .iter()
            .any(|other| other != data)
        {
            return Err("worker inputs differ".into());
        }
        Ok(())
    }

    fn packets<F>(&self, owners: &[usize], compute: F) -> Wire<Vec<Vec<u8>>>
    where
        F: Fn(usize) -> Wire<Vec<u8>> + Send + Sync,
    {
        let mut w = Encoder::new();
        for (i, &r) in owners.iter().enumerate() {
            if r == self.id {
                w.bytes(&compute(i)?);
            }
        }
        let blocks = self.broadcast(w.finish())?;
        let mut readers: Vec<_> = blocks.iter().map(|b| Decoder::new(b)).collect();
        let mut rows = Vec::new();
        for &r in owners {
            rows.push(readers[r].bytes()?.to_vec());
        }
        for r in readers {
            r.finish()?;
        }
        Ok(rows)
    }

    fn peer_messages(&self, out: &[Vec<u8>]) -> Wire<Vec<Vec<u8>>> {
        if out.len() != self.send.len() {
            return Err("wrong peer count".into());
        }
        for (tx, row) in self.send.iter().zip(out) {
            tx.send(row.clone()).map_err(|e| e.to_string())?;
        }
        self.receive
            .iter()
            .map(|rx| {
                rx.recv_timeout(Duration::from_secs(30))
                    .map_err(|e| e.to_string())
            })
            .collect()
    }
}
