//! Native moving checkpoints. The common-time parent and clock suffice to
//! reconstruct the trial. Its stored witness is only a comparison target.
use super::*;
use std::time::{Duration, Instant};

struct Clock {
    end: f64,
    cap: f64,
    budget: usize,
    motion: MeshMotion3,
    cell_caps: Vec<f64>,
    ticks: u64,
}

impl Clock {
    fn read(r: &mut Decoder<'_>, cells: usize) -> Result<Self> {
        let end = r.float()?;
        let cap = r.float()?;
        let budget = r.usize()?;
        let motion = match r.u64()? {
            0 => MeshMotion3::Prescribed,
            tag @ (1 | 2) => {
                let config = LloydConfig3 {
                    iterations: r.usize()?,
                    sound_speed_fraction: if r.boolean()? { Some(r.float()?) } else { None },
                };
                if tag == 1 {
                    MeshMotion3::Fluid(config)
                } else {
                    MeshMotion3::Planes(config)
                }
            }
            _ => return Err("unknown moving checkpoint rule".into()),
        };
        let cell_caps = (0..cells)
            .map(|_| r.float())
            .collect::<std::result::Result<_, _>>()?;
        let ticks = if r.boolean()? {
            let count = r.u64()?;
            if !(1..(1 << (MAX_BIN + 1))).contains(&count) {
                return Err("invalid moving checkpoint tick".into());
            }
            count
        } else {
            0
        };
        Ok(Self {
            end,
            cap,
            budget,
            motion,
            cell_caps,
            ticks,
        })
    }

    fn start(self, sim: PeriodicMhd3) -> Result<MovingSteps3> {
        MovingSteps3::new(sim, self.motion, self.end, self.cap, self.budget)?
            .with_cell_step_caps(self.cell_caps)
    }
}

/// Check the witness framing and trailing boundary before replay.
fn read_tail(tail: &[u8], cells: usize) -> Result<(Clock, &[u8])> {
    let mut r = Decoder::new(tail);
    let clock = Clock::read(&mut r, cells)?;
    let prefix = r.consumed();
    if clock.ticks > 0 {
        r.bytes()?;
    }
    r.finish()?;
    Ok((clock, prefix))
}

fn split(bytes: &[u8]) -> Result<(&[u8], &[u8])> {
    let payload = unseal(bytes, FORMAT)?;
    let mut r = Decoder::new(payload);
    let parent = r.bytes()?;
    Ok((parent, &payload[r.consumed().len()..]))
}

impl MovingSteps3 {
    /// At most 15 ticks are replayed. Compare every stored register and
    /// measure before exposing an in-flight state, even for a resealed file.
    pub fn from_checkpoint(bytes: &[u8]) -> Result<(Self, Vec<u8>)> {
        let (parent, tail) = split(bytes)?;
        let (sim, metadata) = PeriodicMhd3::from_checkpoint(parent)?;
        let (clock, _) = read_tail(tail, sim.state.len())?;
        let ticks = clock.ticks;
        let mut local = clock.start(sim)?;
        for _ in 0..ticks {
            if local.advance()?.event.synchronized {
                return Err("moving replay crossed synchronization".into());
            }
        }
        if local.checkpoint_bytes(&metadata)? != bytes {
            return Err("moving checkpoint disagrees with replay".into());
        }
        Ok((local, metadata))
    }
}

/// Local elapsed times of collective native restart phases, including
/// communication. The reconstructed metric catalogue remains common.
#[derive(Clone, Copy, Debug)]
pub struct MovingRestartProfile3 {
    pub read: Duration,
    pub parent: Duration,
    pub work: Option<ParentWork3>,
    pub setup: Duration,
    pub replay: Duration,
    pub verify: Duration,
    pub ticks: u64,
    pub parent_bytes: usize,
    pub clock_bytes: usize,
}

// No rank may proceed to the next collective after a local rejection.
fn checked<L: Layout, T>(layout: &L, value: Result<T>) -> Result<T> {
    layout.agree(&[u8::from(value.is_ok())])?;
    value
}

fn share<L: Layout>(layout: &L, reader: usize, source: Option<&[u8]>) -> Result<Vec<u8>> {
    let mut packets = layout.packets(&[reader], |_| {
        source
            .map(<[u8]>::to_vec)
            .ok_or_else(|| "missing restart section".into())
    })?;
    if packets.len() != 1 {
        return Err("invalid moving restart section count".into());
    }
    let bytes = packets.pop().unwrap();
    // In particular, inconsistent clocks must not enter unequal replay loops.
    layout.agree(&mhd_io::digest(&[&bytes]))?;
    Ok(bytes)
}

impl<'a, L: Layout, const LOCAL: bool> DistributedMovingSteps3<'a, L, LOCAL> {
    /// Read on one rank. Share the sealed common-time parent and clock,
    /// replay on the new owners and compare the entire native file on the
    /// reader. A failure discards the private trial on every rank.
    ///
    /// All ranks call together. Only the reader calls `read`. The collective
    /// `configure` must distribute the supplied parent on this layout using
    /// the desired ownership, rollback and stencil settings before any tick.
    pub fn from_checkpoint_on_rank(
        layout: &'a L,
        reader: usize,
        read: impl FnOnce() -> Result<Vec<u8>>,
        configure: impl FnOnce(MovingSteps3) -> Result<Self>,
        team: Option<&parallel::RankTeam>,
    ) -> Result<(Self, Vec<u8>, MovingRestartProfile3)> {
        Self::from_checkpoint_with_assembly(
            layout,
            reader,
            read,
            configure,
            team,
            ParentAssembly3::Replicated,
        )
    }

    /// As in `from_checkpoint_on_rank`, with explicit selection of how the
    /// synchronized parent is reconstructed before redistributing the ledger.
    pub fn from_checkpoint_with_assembly(
        layout: &'a L,
        reader: usize,
        read: impl FnOnce() -> Result<Vec<u8>>,
        configure: impl FnOnce(MovingSteps3) -> Result<Self>,
        team: Option<&parallel::RankTeam>,
        assembly: ParentAssembly3,
    ) -> Result<(Self, Vec<u8>, MovingRestartProfile3)> {
        let start = Instant::now();
        layout.agree(&reader.to_le_bytes())?;
        if reader >= layout.ranks().get() {
            return Err("invalid moving checkpoint reader".into());
        }
        let bytes = checked(layout, (layout.rank() == reader).then(read).transpose())?;
        let sections = checked(layout, bytes.as_deref().map(split).transpose())?;
        let read = start.elapsed();

        let start = Instant::now();
        let image = share(layout, reader, sections.map(|s| s.0))?;
        let parent_bytes = image.len();
        let (sim, metadata, work) = PeriodicMhd3::restore_parent(&image, layout, team, assembly)?;
        drop(image);
        let parent = start.elapsed();

        let start = Instant::now();
        let cells = sim.state.len();
        let control = checked(layout, sections.map(|s| read_tail(s.1, cells)).transpose())?;
        let raw = share(layout, reader, control.map(|s| s.1))?;
        let clock_bytes = raw.len();
        let (run, ticks) = checked(
            layout,
            (|| {
                let mut r = Decoder::new(&raw);
                let clock = Clock::read(&mut r, cells)?;
                r.finish()?;
                let ticks = clock.ticks;
                Ok((clock.start(sim)?, ticks))
            })(),
        )?;
        let mut run = checked(layout, configure(run))?;
        let same = std::ptr::eq(run.layout, layout) && run.run.active.is_none();
        layout.agree(&[u8::from(same)])?;
        if !same {
            return Err(
                "moving restart requires the synchronized parent on the supplied layout".into(),
            );
        }
        let setup = start.elapsed();

        let start = Instant::now();
        for _ in 0..ticks {
            let event = checked(layout, run.advance_profiled(team))?.0.event;
            layout.agree(&[u8::from(event.synchronized)])?;
            if event.synchronized {
                return Err("moving replay crossed synchronization".into());
            }
        }
        let replay = start.elapsed();

        let start = Instant::now();
        let rebuilt = run.checkpoint_on_rank(&metadata, reader)?;
        let matches = rebuilt == bytes;
        layout.agree(&[u8::from(matches)])?;
        if !matches {
            return Err("moving checkpoint disagrees with distributed replay".into());
        }
        let verify = start.elapsed();
        Ok((
            run,
            metadata,
            MovingRestartProfile3 {
                read,
                parent,
                work,
                setup,
                replay,
                verify,
                ticks,
                parent_bytes,
                clock_bytes,
            },
        ))
    }
}
