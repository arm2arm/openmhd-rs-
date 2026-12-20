//! Two-node failure controls. Change one delivered halo on rank zero or
//! one outgoing cell rate before assembly. Every rank must reject the
//! trial and retain the correct synchronized or pending checkpoint.
#[path = "../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs"]
mod fixture;

use mhd_parallel::{
    RankTeam,
    halo::{FaceRoutes, HaloPlan, HaloRows, PeerPlan, RepeatedRows},
    layout::Layout,
    partition::Curve,
    reduction::Reductions,
};
use mhd_vector_pot::moving3::{
    Result,
    local_steps::{BalancePolicy3, MovingSteps3},
};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{cell::Cell, num::NonZeroUsize, result::Result as StdResult};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Fault {
    None,
    Face,
    Rate,
    SyncChecksum,
    SyncGeneration,
    Prediction,
    StalePrediction,
    PeerDamage,
    PeerMissing,
    PeerSource,
    ParentRow,
    ParentRank,
    OpeningGas,
    OpeningPotential,
    OpeningLimit,
    InvalidClockVote,
    TighterClockVote,
    OpeningRank,
    OpeningFlow,
    CompactOrder,
    CompactClock,
    CompactValue,
    CompactMissing,
    CompactFinite,
    MotionFinite,
    SlopeFinite,
    SlopeMissing,
    RawFinite,
    TensorFinite,
    TensorMissing,
    BlockFinite,
    BlockMissing,
    BlockSurface,
    RateOrder,
    RateTick,
    RateValue,
    RateMissing,
    CellLateField,
    CellField,
    RateClock,
    GasEcho,
    GasDigest,
    MatrixPeak,
    ClosedField,
    ClosedVector,
    ClosedScalar,
    CloseFinite,
    CloseChecksum,
    CloseMissing,
    CloseLateMissing,
    CloseOwner,
    CloseGeneration,
    CloseReceipt,
    CloseWitness,
    Clip,
    Path,
    History,
    Cursor,
    Writer,
    WriterCell,
    Ledger,
    Field,
    Gas,
    Fold,
    FoldClock,
    Potential,
    Magnetic,
    Mean,
    Peak,
    Moment,
    Summary,
    Plan,
    Row,
    Column,
    Product,
    Sum,
}

struct Check<'a> {
    real: MpiLayout<'a>,
    fault: Cell<Fault>,
    test_tensors: bool,
}

struct ChangedPeerValue<'a, const N: usize>(Box<dyn RepeatedRows<N> + 'a>, usize);
impl<const N: usize> RepeatedRows<N> for ChangedPeerValue<'_, N> {
    fn apply(&self, local: &[[f64; N]]) -> StdResult<Vec<[f64; N]>, String> {
        let mut rows = self.0.apply(local)?;
        let value = &mut rows[self.1][0];
        *value = f64::from_bits(value.to_bits() ^ 1);
        Ok(rows)
    }
}

// Mirror the three grouped drift publications in certified/publish.rs.
// A surface is available only on the two owner-incidence paths. The
// most recent layout keeps the second moment entirely on the cell owner.
const BLOCKS: u64 = 0x564f_524f_434c_000e;
const OWNED: u64 = 0x564f_524f_434c_000f;
const LOCAL_MOMENTS: u64 = 0x564f_524f_434c_0010;

fn damage_block(row: &mut Vec<u8>, fault: Fault) -> bool {
    let Some((tag, payload)) = [BLOCKS, OWNED, LOCAL_MOMENTS]
        .into_iter()
        .find_map(|tag| mhd_io::unseal(row, tag).ok().map(|body| (tag, body)))
    else {
        return false;
    };
    // A generation, tile origin, producer, count and measurement budget.
    const VOLUME: usize = 128;
    let offset = match fault {
        Fault::BlockMissing => {
            row.clear();
            return true;
        }
        Fault::BlockFinite => VOLUME,
        Fault::BlockSurface if tag != BLOCKS => {
            let after_centroid = VOLUME + 4 * size_of::<f64>();
            let tensor = if tag == LOCAL_MOMENTS {
                0
            } else {
                match payload.get(after_centroid) {
                    Some(1) => 49,
                    Some(0) => 73,
                    _ => return false,
                }
            };
            after_centroid + tensor + size_of::<f64>() // bounding radius
        }
        _ => return false,
    };
    if payload.len() < offset + size_of::<f64>() {
        return false;
    }
    // A finite low-bit change with a valid seal exercises the independent
    // producer receipt, even when the changed value is still admissible.
    let mut body = payload.to_vec();
    body[offset] ^= 1;
    *row = mhd_io::seal(tag, &body);
    true
}

struct Damaged<'a, const N: usize>(Box<dyn RepeatedRows<N> + 'a>, Fault);
impl<const N: usize> RepeatedRows<N> for Damaged<'_, N> {
    fn apply(&self, local: &[[f64; N]]) -> StdResult<Vec<[f64; N]>, String> {
        if self.1 == Fault::Row {
            return self.0.apply(&[]);
        }
        let mut bad = local.to_vec();
        bad[0][0] = f64::NAN;
        self.0.apply(&bad)
    }
}

impl Reductions for Check<'_> {
    fn sum_words<const N: usize>(&self, local: [i64; N]) -> [i64; N] {
        // In the clock control the first two-word reduction on a fresh
        // reopening is the CFL decision. Modify a single contribution
        // before MPI, leaving the other ranks and the actual limits intact.
        // Require the specific rejection or gather below to confirm that
        // the intended collective was reached.
        let mut words = local;
        if N == 2
            && self.rank() + 1 == self.ranks().get()
            && local == [0; N]
            && matches!(
                self.fault.get(),
                Fault::InvalidClockVote | Fault::TighterClockVote
            )
        {
            let fault = self.fault.replace(Fault::None);
            words[usize::from(fault == Fault::TighterClockVote)] = 1;
        }
        self.real.sum_words(words)
    }
    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N] {
        self.real.maxima(local)
    }
    fn broadcast_row(&self, owner: usize, row: &mut [f64]) {
        self.real.broadcast_row(owner, row)
    }
}

impl Layout for Check<'_> {
    fn ordered_fold(
        &self,
        path: &[usize],
        seed: &[u8],
        step: &mhd_parallel::layout::FoldStep<'_>,
    ) -> StdResult<Vec<u8>, String> {
        self.real.ordered_fold(path, seed, step)
    }
    fn rank(&self) -> usize {
        self.real.rank()
    }
    fn ranks(&self) -> NonZeroUsize {
        self.real.ranks()
    }
    fn partition_curve(&self) -> Curve {
        self.real.partition_curve()
    }
    fn agree(&self, bytes: &[u8]) -> StdResult<(), String> {
        self.real.agree(bytes)
    }
    fn peer_messages(&self, out: &[Vec<u8>]) -> StdResult<Vec<Vec<u8>>, String> {
        let mut input = self.real.peer_messages(out)?;
        if self.rank() == 0 && matches!(self.fault.get(), Fault::SlopeFinite | Fault::SlopeMissing)
        {
            if let Some(packet) = input
                .iter_mut()
                .find(|p| p.starts_with(b"OMHSLOP1") && p.len() >= 136)
            {
                if self.fault.replace(Fault::None) == Fault::SlopeMissing {
                    packet.clear();
                } else {
                    // Skip the tag, source, destination and first cell ordinal.
                    packet[32] ^= 1;
                }
            }
        }
        // The unweighted cut and a rebalanced pending cut can have
        // different third-party producers. Select one actual recipient.
        if self.test_tensors {
            const TENSORS: u64 = 0x564f_524f_434c_000a;
            let target = matches!(self.fault.get(), Fault::TensorFinite | Fault::TensorMissing)
                .then(|| {
                    input
                        .iter()
                        .position(|v| mhd_io::unseal(v, TENSORS).is_ok())
                })
                .flatten();
            let candidate = target.map_or(0., |_| (self.rank() + 1) as f64);
            let [winner] = self.real.maxima([candidate]);
            if let Some(i) = target.filter(|_| winner == candidate) {
                if self.fault.replace(Fault::None) == Fault::TensorMissing {
                    input[i].clear();
                } else {
                    let mut body = mhd_io::unseal(&input[i], TENSORS)?.to_vec();
                    // A finite change to the low bit of the last binary64
                    // entry survives decoding. The receipt must reject it.
                    let last = body.len() - 8;
                    body[last] ^= 1;
                    input[i] = mhd_io::seal(TENSORS, &body);
                }
            }
        }
        if self.rank() == 0 {
            if let Some(i) = input.iter().position(|b| {
                // A sealed empty Lloyd block has 64 envelope and 56 header
                // bytes. Target the first peer with a complete 72-byte row.
                !b.is_empty() && (self.fault.get() != Fault::CloseFinite || b.len() >= 64 + 56 + 72)
            }) {
                match self.fault.get() {
                    Fault::PeerDamage => *input[i].last_mut().unwrap() ^= 1,
                    Fault::PeerMissing => input[i].clear(),
                    Fault::PeerSource => input.swap(0, i),
                    fault @ (Fault::CompactOrder
                    | Fault::CompactClock
                    | Fault::CompactFinite
                    | Fault::CompactValue
                    | Fault::CompactMissing) => {
                        const COMPACT: u64 = 0x4d33434f4c000002;
                        if let Ok(payload) = mhd_io::unseal(&input[i], COMPACT) {
                            let mut body = payload.to_vec();
                            let last = body.len() - 1;
                            match fault {
                                Fault::CompactOrder => body[last] ^= 1,
                                // Recompute the seal after a finite one-bit change.
                                Fault::CompactFinite => body[72] ^= 1,
                                Fault::CompactClock => body[16] ^= 1,
                                Fault::CompactValue => {
                                    body[72..80].copy_from_slice(&f64::NAN.to_le_bytes())
                                }
                                Fault::CompactMissing => {
                                    body.drain(72..96);
                                }
                                _ => unreachable!(),
                            }
                            input[i] = mhd_io::seal(COMPACT, &body);
                            self.fault.set(Fault::None);
                        }
                    }
                    Fault::GasEcho => {
                        const ECHO: u64 = 0x4d33_4743_0000_0001;
                        if let Ok(payload) = mhd_io::unseal(&input[i], ECHO) {
                            let mut body = payload.to_vec();
                            *body.last_mut().unwrap() ^= 1;
                            input[i] = mhd_io::seal(ECHO, &body);
                            self.fault.set(Fault::None);
                        }
                    }
                    fault @ (Fault::RateOrder
                    | Fault::RateTick
                    | Fault::RateValue
                    | Fault::RateMissing
                    | Fault::CellLateField
                    | Fault::CellField) => {
                        const ROWS: u64 = 0x4d33_5752_0000_0001;
                        const CELLS: u64 = 0x4d33_4c43_0000_0003;
                        for (tag, width) in [(ROWS, 64), (CELLS, 88)] {
                            let Some((index, payload)) =
                                input.iter().enumerate().find_map(|(j, p)| {
                                    mhd_io::unseal(p, tag)
                                        .ok()
                                        .filter(|b| b.len() >= 64 + width)
                                        .map(|b| (j, b))
                                })
                            else {
                                continue;
                            };
                            let mut body = payload.to_vec();
                            match fault {
                                Fault::RateOrder => body[64] ^= 1,
                                Fault::RateTick => body[8] ^= 1,
                                // One changed mantissa bit in an otherwise valid block.
                                Fault::RateValue => body[if tag == CELLS { 96 } else { 72 }] ^= 1,
                                Fault::RateMissing => {
                                    body.drain(64..64 + width);
                                }
                                Fault::CellLateField if tag == CELLS => {
                                    self.fault.set(Fault::CellField);
                                    return Ok(input);
                                }
                                Fault::CellField if tag == CELLS => body[72] ^= 1,
                                Fault::CellLateField | Fault::CellField => continue,
                                _ => unreachable!(),
                            }
                            input[index] = mhd_io::seal(tag, &body);
                            self.fault.set(Fault::None);
                            break;
                        }
                    }
                    fault @ (Fault::CloseFinite
                    | Fault::CloseChecksum
                    | Fault::CloseMissing
                    | Fault::CloseLateMissing
                    | Fault::CloseOwner
                    | Fault::CloseGeneration) => {
                        const BLOCK: u64 = 0x4d33_4c43_0000_0001;
                        if let Ok(payload) = mhd_io::unseal(&input[i], BLOCK) {
                            // The 537-face fixture must reach another exchange
                            // after the writer has hashed the first 512 rows.
                            if fault == Fault::CloseLateMissing {
                                self.fault.set(Fault::CloseMissing);
                                return Ok(input);
                            }
                            let mut body = payload.to_vec();
                            match fault {
                                Fault::CloseFinite => {
                                    // Keep the rank, generation, indices and seal valid.
                                    let last = body.len() - 8;
                                    body[last] ^= 1;
                                    input[i] = mhd_io::seal(BLOCK, &body);
                                }
                                Fault::CloseChecksum => *input[i].last_mut().unwrap() ^= 1,
                                Fault::CloseMissing => input[i].clear(),
                                Fault::CloseOwner | Fault::CloseGeneration => {
                                    // Producer ordinal followed by a length-prefixed generation.
                                    body[if fault == Fault::CloseOwner { 0 } else { 16 }] ^= 1;
                                    input[i] = mhd_io::seal(BLOCK, &body);
                                }
                                _ => unreachable!(),
                            }
                            self.fault.set(Fault::None);
                        }
                    }
                    _ => (),
                }
            }
        }
        Ok(input)
    }
    fn peer_halos(&self) -> bool {
        self.real.peer_halos()
    }

    fn local_face_routes(&self) -> bool {
        self.real.local_face_routes()
    }

    fn face_rows<const N: usize, F>(
        &self,
        stage: &str,
        plan: &FaceRoutes,
        compute: F,
    ) -> StdResult<HaloRows<N>, String>
    where
        F: Fn(usize) -> StdResult<[f64; N], String> + Send + Sync,
    {
        let mut rows = self.real.face_rows(stage, plan, compute)?;
        if self.rank() == 0 {
            match (self.fault.get(), stage) {
                (Fault::Mean, "moving-field") => {
                    rows.first_entry().expect("mean reviewer").get_mut()[2] += 1.;
                }
                (Fault::Fold, "moving-fold") => {
                    if rows.pop_first().is_some() {
                        self.fault.set(Fault::None);
                    }
                }
                (Fault::FoldClock, "moving-fold") => {
                    if let Some(row) = rows.values_mut().next() {
                        row[1] += 1.;
                        self.fault.set(Fault::None);
                    }
                }
                (Fault::Cursor, "moving-history") => {
                    if let Some(row) = rows.values_mut().next() {
                        row[2] += 1.;
                    }
                }
                (Fault::History, "moving-history") => {
                    if let Some(row) = rows.values_mut().next() {
                        row[N - 1] = f64::NAN;
                    }
                }
                (Fault::Ledger, "moving-ledger")
                | (Fault::WriterCell, "output-cells")
                | (Fault::Writer, "output-faces")
                | (Fault::Gas, "moving-gas")
                | (Fault::Magnetic, "moving-field")
                | (Fault::Face, "moving-face")
                | (Fault::Potential, "moving-potential") => {
                    rows.pop_first();
                }
                (Fault::ClosedVector, "moving-closed-a")
                | (Fault::ClosedScalar, "moving-closed-phi")
                | (Fault::ClosedField, "moving-closed-field")
                | (Fault::OpeningGas, "moving-gas")
                | (Fault::OpeningPotential, "moving-potential") => {
                    if let Some(i) = plan.recv().iter().flatten().min() {
                        let row = rows
                            .get_mut(i)
                            .ok_or("missing imported synchronized sample")?;
                        let k = 2.min(N - 1);
                        row[k] = f64::from_bits(row[k].to_bits() ^ 1);
                        self.fault.set(Fault::None);
                    }
                }
                _ => (),
            }
        }
        Ok(rows)
    }

    fn repeat_peer_halo<const N: usize>(
        &self,
        stage: &'static str,
        mut plan: PeerPlan<'_>,
    ) -> StdResult<Box<dyn RepeatedRows<N> + '_>, String> {
        let fault = self.fault.get();
        if self.rank() == 0 && fault == Fault::Plan && stage == "screen-row" {
            // Damage a remote subscription without changing the owner map.
            if let Some(sent) = plan.send.iter_mut().skip(1).find(|v| !v.is_empty()) {
                sent.pop();
            }
        }
        if self.rank() == 0
            && matches!(
                (fault, stage),
                (Fault::MotionFinite, "motion-cells") | (Fault::RawFinite, "closing-raw")
            )
        {
            if let Some(index) = plan
                .wanted
                .iter()
                .position(|&i| plan.owners[i] != self.rank())
            {
                let halo = self.real.repeat_peer_halo(stage, plan)?;
                self.fault.set(Fault::None);
                return Ok(Box::new(ChangedPeerValue(halo, index)));
            }
        }
        let halo = self.real.repeat_peer_halo(stage, plan)?;
        if self.rank() == 0
            && matches!(
                (fault, stage),
                (Fault::Row, "screen-row") | (Fault::Column, "screen-column")
            )
        {
            return Ok(Box::new(Damaged(halo, fault)));
        }
        Ok(halo)
    }

    fn repeat_halo<const N: usize>(
        &self,
        stage: &'static str,
        plan: HaloPlan,
    ) -> StdResult<Box<dyn RepeatedRows<N> + '_>, String> {
        let halo = self.real.repeat_halo(stage, plan)?;
        let fault = self.fault.get();
        if self.rank() == 0
            && matches!(
                (fault, stage),
                (Fault::Row, "screen-row")
                    | (Fault::Column, "screen-column")
                    | (Fault::Product, "screen-products")
                    | (Fault::Sum, "screen-sum")
            )
        {
            return Ok(Box::new(Damaged(halo, fault)));
        }
        Ok(halo)
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> StdResult<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> StdResult<Vec<u8>, String> + Send + Sync,
    {
        let change = self.fault.get() == Fault::Rate;
        let mut rows = self.real.packets(owners, |i| {
            let mut row = compute(i)?;
            // Non-keyed rate packets are 96 bytes. Damage the clock
            // of cell zero only, on its unique producer.
            if change && i == 0 && row.len() == 96 {
                row[8] ^= 1;
            }
            Ok(row)
        })?;
        // Simulate one bad recipient, after the collective completed.
        if self.rank() == 1 {
            let fault = self.fault.get();
            if matches!(
                fault,
                Fault::BlockFinite | Fault::BlockMissing | Fault::BlockSurface
            ) {
                for (row, &producer) in rows.iter_mut().zip(owners) {
                    if producer != self.rank() && damage_block(row, fault) {
                        self.fault.set(Fault::None);
                        break;
                    }
                }
            }
            const RATE_CLOCK: u64 = 0x4d33_5752_0000_0002;
            if fault == Fault::RateClock
                && rows.len() == self.ranks().get()
                && rows.iter().all(|p| mhd_io::unseal(p, RATE_CLOCK).is_ok())
            {
                // A plausible clock change visible to just one remote reader.
                let mut body = mhd_io::unseal(&rows[0], RATE_CLOCK)?.to_vec();
                body[80] ^= 1;
                rows[0] = mhd_io::seal(RATE_CLOCK, &body);
                self.fault.set(Fault::None);
            }
            const LIMITS: u64 = 0x4d33_4f50_0000_0001;
            if fault == Fault::MatrixPeak
                && rows.len() == self.ranks().get()
                && rows.iter().all(|p| p.len() == 8)
            {
                // A finite mutation on one receiver must also fail the
                // collective agreement on the ordered diagonal peaks.
                rows[0][0] ^= 1;
                self.fault.set(Fault::None);
            }
            if fault == Fault::GasDigest
                && rows.len() == self.ranks().get()
                && rows.iter().all(|p| p.len() == 32)
            {
                rows[0][0] ^= 1;
                self.fault.set(Fault::None);
            }
            if fault == Fault::OpeningFlow
                && rows.len() == self.ranks().get()
                && rows.iter().all(|r| r.len() == 32)
            {
                rows.swap(0, 1);
                self.fault.set(Fault::None);
            }
            if matches!(fault, Fault::OpeningLimit | Fault::OpeningRank)
                && rows.len() == self.ranks().get()
                && rows.iter().all(|r| mhd_io::unseal(r, LIMITS).is_ok())
            {
                if fault == Fault::OpeningLimit {
                    // A valid envelope with an obsolete trial clock.
                    let mut b = mhd_io::unseal(&rows[0], LIMITS)?.to_vec();
                    b[8] ^= 1;
                    rows[0] = mhd_io::seal(LIMITS, &b);
                } else {
                    rows.swap(0, 1);
                }
                self.fault.set(Fault::None);
            }
            if matches!(fault, Fault::ParentRow | Fault::ParentRank)
                && rows.len() == self.ranks().get()
                && rows
                    .iter()
                    .all(|p| p.len() >= 48 && (p.len() - 48) % 72 == 0)
            {
                if fault == Fault::ParentRow {
                    let packet = rows
                        .iter_mut()
                        .find(|p| p.len() > 48)
                        .ok_or("missing gas payload")?;
                    packet[48] ^= 1;
                } else {
                    rows.swap(0, 1);
                }
                self.fault.set(Fault::None);
            }
            if self.fault.get() == Fault::Path && rows.first().is_some_and(|p| p.len() == 33) {
                rows[0][0] ^= 1;
            }
            if self.fault.get() == Fault::Peak && rows.first().is_some_and(|p| p.len() == 8) {
                rows[0] = f64::NAN.to_le_bytes().to_vec();
            }
            if let Some(first) = rows
                .first_mut()
                .filter(|p| p.starts_with(b"OPENMHD-RESTART"))
            {
                const SYNC: u64 = 0x4d33414700000005;
                if first[16..24] == SYNC.to_le_bytes() {
                    match self.fault.get() {
                        Fault::SyncChecksum => {
                            *first.last_mut().unwrap() ^= 1;
                            self.fault.set(Fault::None);
                        }
                        Fault::SyncGeneration => {
                            self.fault.set(Fault::None);
                            let mut body = mhd_io::unseal(first, SYNC)?.to_vec();
                            body[8] ^= 1;
                            *first = mhd_io::seal(SYNC, &body);
                        }
                        _ => (),
                    }
                }
                const RECEIPT: u64 = 0x4d33_4c43_0000_0002;
                let fault = self.fault.get();
                if first[16..24] == RECEIPT.to_le_bytes()
                    && matches!(fault, Fault::CloseReceipt | Fault::CloseWitness)
                {
                    let mut body = mhd_io::unseal(first, RECEIPT)?.to_vec();
                    // Present one non-writer with a valid seal on a stale
                    // generation or a different witness for the same generation.
                    body[if fault == Fault::CloseReceipt { 8 } else { 48 }] ^= 1;
                    *first = mhd_io::seal(RECEIPT, &body);
                    self.fault.set(Fault::None);
                }
                const PREDICTION: u64 = 0x564f_524f_434c_0002;
                const LOCAL: u64 = 0x564f_524f_434c_0003;
                let kind = u64::from_le_bytes(first[16..24].try_into().unwrap());
                if matches!(kind, PREDICTION | LOCAL) {
                    match self.fault.get() {
                        Fault::Prediction => *first.last_mut().unwrap() ^= 1,
                        Fault::StalePrediction => {
                            let mut body = mhd_io::unseal(first, kind)?.to_vec();
                            body[8] ^= 1;
                            *first = mhd_io::seal(kind, &body);
                        }
                        _ => (),
                    }
                }
                if self.fault.get() == Fault::Clip
                    && first[16..24] == 0x564f_524f_434c_0001_u64.to_le_bytes()
                {
                    first[32] ^= 1;
                }
                if matches!(
                    (self.fault.get(), first[16]),
                    (Fault::Field, 1) | (Fault::Moment, 2) | (Fault::Summary, 4)
                ) {
                    first[32] ^= 1;
                }
            }
        }
        Ok(rows)
    }
    fn halo_rows<const N: usize, F>(
        &self,
        stage: &str,
        plan: &HaloPlan,
        compute: F,
    ) -> StdResult<HaloRows<N>, String>
    where
        F: Fn(usize) -> StdResult<[f64; N], String> + Send + Sync,
    {
        let mut rows = self.real.halo_rows(stage, plan, compute)?;
        if self.rank() == 0 {
            match (self.fault.get(), stage) {
                (Fault::ClosedVector, "moving-closed-a")
                | (Fault::ClosedScalar, "moving-closed-phi")
                | (Fault::ClosedField, "moving-closed-field")
                | (Fault::OpeningGas, "moving-gas")
                | (Fault::OpeningPotential, "moving-potential") => {
                    // Keep the ordinal, clock and physical admissibility. Only
                    // the receiver's recorded values can detect this one bit.
                    if let Some((_, row)) = rows
                        .iter_mut()
                        .find(|(i, _)| plan.owners()[**i] != self.rank())
                    {
                        let k = 2.min(N - 1);
                        row[k] = f64::from_bits(row[k].to_bits() ^ 1);
                        self.fault.set(Fault::None);
                    }
                }
                (Fault::Mean, "moving-field") => {
                    rows.first_entry().expect("mean reviewer").get_mut()[2] += 1.;
                }
                (Fault::Potential, "moving-potential")
                | (Fault::Magnetic, "moving-field")
                | (Fault::Gas, "moving-gas")
                | (Fault::Fold, "moving-fold")
                | (Fault::Face, "moving-face")
                | (Fault::Writer, "output-faces") => {
                    rows.pop_first();
                }
                (Fault::Cursor, "moving-history") => {
                    if let Some(row) = rows.values_mut().next() {
                        row[2] += 1.;
                    }
                }
                (Fault::History, "moving-history") => {
                    if let Some(row) = rows.values_mut().next() {
                        row[N - 1] = f64::NAN;
                    }
                }
                _ => (),
            }
        }
        Ok(rows)
    }
}

fn check_clipping(layout: &Check<'_>) -> Result<()> {
    let mut serial = fixture::start("irregular", "mixed", 4, 2_f64.powi(-19), 4, [0.; 3])?;
    let parent = serial.checkpoint_bytes(&[])?;
    let mut run = MovingSteps3::from_checkpoint(&parent)?
        .0
        .distribute_clipped(layout, None)?;
    layout.fault.set(Fault::Clip);
    let rejected = run.advance().is_err();
    layout.fault.set(Fault::None);
    layout.agree(&[u8::from(rejected)])?;
    if !rejected || run.checkpoint_bytes(&[])? != parent {
        return Err("accepted a damaged periodic clipping packet".into());
    }
    let (event, profile) = run.advance_profiled(Some(&layout.real.team))?;
    if profile.clipping.owners != 64
        || event != serial.advance()?
        || run.checkpoint_bytes(&[])? != serial.checkpoint_bytes(&[])?
    {
        return Err("clipping retry changed the pending checkpoint".into());
    }
    println!("CLIPPED {} damaged recipient retry", layout.rank());
    Ok(())
}

fn check_opening(layout: &Check<'_>) -> Result<()> {
    let mut serial = fixture::start("irregular", "mixed", 4, 2_f64.powi(-19), 4, [0.; 3])?;
    let parent = serial.checkpoint_bytes(&[])?;
    let restore = || MovingSteps3::from_checkpoint(&parent).map(|p| p.0);
    let initial = restore()?;
    let mismatch = if layout.rank() == 0 {
        initial.distribute_clipped(layout, None)
    } else {
        initial.distribute_window(layout, None)
    };
    if mismatch.is_ok() {
        return Err("accepted inconsistent opening mode".into());
    }
    let mut run = restore()?.distribute_window(layout, None)?;
    for fault in [Fault::Clip, Fault::Path] {
        layout.fault.set(fault);
        let rejected = run.advance().is_err();
        layout.fault.set(Fault::None);
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || run.checkpoint_bytes(&[])? != parent {
            return Err("accepted damaged opening or changed its parent".into());
        }
    }
    let (event, p) = run.advance_profiled(Some(&layout.real.team))?;
    if p.prediction_clips != 128
        || p.path_checks != 64
        || p.clipping.owners != 64
        || event != serial.advance()?
        || run.checkpoint_bytes(&[])? != serial.checkpoint_bytes(&[])?
    {
        return Err("window retry changed the pending checkpoint".into());
    }
    println!("WINDOW {} modes prediction proof retry", layout.rank());
    Ok(())
}

fn check_face_routes(layout: &Check<'_>) -> Result<()> {
    // All counts and subscriptions agree. Only the order of the two
    // endpoints on a face differs. Idle ranks must also see the veto.
    let rank = layout.rank();
    let size = layout.ranks().get();
    let route = |ends| FaceRoutes::new(rank, size, [(0, ends), (1, [0, 0])]);
    let inconsistent = route(if rank == 0 { [1, 0] } else { [0, 1] })?;
    let before = layout.real.work.get();
    let rejected = layout
        .real
        .face_rows("test-faces", &inconsistent, |_| Ok([0.]))
        .is_err()
        && layout.real.work.get() == before;
    layout.agree(&[u8::from(rejected)])?;
    if !rejected {
        return Err("failed to veto conflicting face signatures before work".into());
    }
    // Change the ordinals between a pair of senders and receivers on
    // just one rank. Both local counts and aggregate counts still agree.
    let requests = |conflict: bool| {
        FaceRoutes::cell_masks(rank, size, &[0, 0], |word, masks| {
            if word == 0 {
                masks.copy_from_slice(if conflict { &[1, 2] } else { &[2, 1] });
            }
            Ok(())
        })
    };
    let bad = requests(rank == 0)?;
    let rejected = layout
        .real
        .face_rows("test-samples", &bad, |_| Ok([0.]))
        .is_err()
        && layout.real.work.get() == before;
    layout.agree(&[u8::from(rejected)])?;
    if !rejected {
        return Err("failed to veto conflicting cell sample requests before work".into());
    }
    let retry = layout
        .real
        .face_rows("test-samples", &requests(false)?, |j| Ok([j as f64]))?;
    let expected = match rank {
        0 => HaloRows::from([(1, [1.])]),
        1 => HaloRows::from([(0, [0.])]),
        _ => HaloRows::new(),
    };
    layout.agree(&[u8::from(retry == expected)])?;
    if retry != expected {
        return Err("wrong remote sample result on retry".into());
    }
    let valid = route([0, 1])?;
    let failure = layout.real.face_rows("test-faces", &valid, |j| {
        if j == 1 {
            Err("injected failure".to_owned())
        } else {
            Ok([1.])
        }
    });
    let failed = failure
        .err()
        .is_some_and(|s| s.contains("row 1: injected failure"));
    layout.agree(&[u8::from(failed)])?;
    if !failed {
        return Err("lost remote producer error".into());
    }
    let rows = layout
        .real
        .face_rows("test-faces", &valid, |j| Ok([j as f64]))?;
    let expected = match rank {
        0 => HaloRows::from([(0, [0.]), (1, [1.])]),
        1 => HaloRows::from([(0, [0.])]),
        _ => HaloRows::new(),
    };
    layout.agree(&[u8::from(rows == expected)])?;
    if rows != expected {
        return Err("wrong remote face result on retry".into());
    }
    Ok(())
}

fn check_peer_keys(layout: &Check<'_>) -> Result<()> {
    // At least two ranks. All other ranks are idle in this exchange.
    let rank = layout.rank();
    let plan = |row| {
        let mut send = vec![vec![]; layout.ranks().get()];
        if rank == 0 {
            send[1].push(row);
        }
        PeerPlan {
            owners: &[0, 0],
            wanted: if rank == 1 { vec![0] } else { Vec::new() },
            send,
        }
    };
    for bad in [1, 2] {
        let rejected = layout
            .real
            .repeat_peer_halo::<3>("peer-keys", plan(bad))
            .is_err();
        layout.agree(&[u8::from(rejected)])?;
        if !rejected {
            return Err("accepted a different projection ordinal".into());
        }
    }
    let h = layout.real.repeat_peer_halo("peer-keys", plan(0))?;
    let input = [[3.; 3], [4.; 3]];
    let output = h.apply(if rank == 0 { &input } else { &[] })?;
    let expected = if rank == 1 { &input[..1] } else { &[] };
    layout.agree(&[u8::from(output == expected)])?;
    if output != expected {
        return Err("wrong projection value on retry".into());
    }
    check_fits(layout, true, true)
}

fn check_fits(layout: &Check<'_>, linear: bool, potential: bool) -> Result<()> {
    let mut serial = fixture::start("wave", "mixed", 8, 1. / 512., 4, [0.; 3])?;
    let parent = serial.checkpoint_bytes(&[])?;
    let restore = || MovingSteps3::from_checkpoint(&parent).map(|p| p.0);
    let initial = restore()?;
    let mismatch = if layout.rank() == 0 && potential {
        initial.distribute_potential_halo(layout, None)
    } else if (layout.rank() == 0 && linear) || potential {
        initial.distribute_linear_fits(layout, None)
    } else if layout.rank() == 0 || linear {
        initial.distribute_fits(layout, None)
    } else {
        initial.distribute_window(layout, None)
    };
    if mismatch.is_ok() {
        return Err("accepted inconsistent fit modes".into());
    }
    let mut run = if potential {
        restore()?.distribute_potential_halo(layout, None)?
    } else if linear {
        restore()?.distribute_linear_fits(layout, None)?
    } else {
        restore()?.distribute_fits(layout, None)?
    };
    let mut faults = vec![Fault::Magnetic, Fault::Row, Fault::Column];
    if layout.peer_halos() {
        faults.push(Fault::Plan);
    }
    if potential {
        faults.push(Fault::Potential);
    }
    for fault in faults {
        layout.fault.set(fault);
        let rejected = run.advance_profiled(Some(&layout.real.team)).is_err();
        layout.fault.set(Fault::None);
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || run.checkpoint_bytes(&[])? != parent {
            return Err("failed to roll back a local fit trial".into());
        }
    }
    for _ in 0..4 {
        let (report, p) = run.advance_profiled(Some(&layout.real.team))?;
        let expected = serial.advance()?;
        let same = run.checkpoint_bytes(&[])? == serial.checkpoint_bytes(&[])?;
        let valid = same
            && report == expected
            && p.local_fits != report.event.synchronized
            && p.quadratic_fits >= p.field_rows
            && p.quadratic_fits <= p.cells
            && p.local_linear == (linear && !report.event.synchronized)
            && p.linear_fits >= p.field_rows.max(p.gas_fits)
            && if p.local_linear {
                p.linear_fits <= p.quadratic_fits
            } else {
                p.linear_fits == p.cells
            };
        layout.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("different fitted checkpoint on retry".into());
        }
    }
    let mode = if layout.peer_halos() {
        "PEERS"
    } else if potential {
        "POTENTIAL"
    } else if linear {
        "LINEAR"
    } else {
        "FITS"
    };
    println!("{mode} {} modes field row column retry", layout.rank());
    Ok(())
}

fn check_compact(layout: &Check<'_>, owner_proofs: bool, local: bool) -> Result<()> {
    let mut serial = fixture::start("irregular", "mixed", 4, 2_f64.powi(-19), 4, [0.; 3])?;
    let parent = serial.checkpoint_bytes(&[])?;
    let restore = || MovingSteps3::from_checkpoint(&parent).map(|p| p.0);
    let initial = restore()?;
    let mismatch = if local && layout.rank() == 0 {
        initial.distribute_local_lloyd(layout, None)
    } else if local || (owner_proofs && layout.rank() == 0) {
        initial.distribute_owner_proofs(layout, None)
    } else if owner_proofs || layout.rank() == 0 {
        initial.distribute_compact_lloyd(layout, None)
    } else {
        initial.distribute_synchronized_rows(layout, None)
    };
    if mismatch.is_ok() {
        return Err("accepted inconsistent prediction modes".into());
    }
    let mut run = if local {
        restore()?.distribute_local_lloyd(layout, None)?
    } else if owner_proofs {
        restore()?.distribute_owner_proofs(layout, None)?
    } else {
        restore()?.distribute_compact_lloyd(layout, None)?
    };
    let mut faults = vec![
        Fault::Prediction,
        Fault::StalePrediction,
        Fault::Path,
        Fault::Clip,
    ];
    if local {
        faults.extend([Fault::PeerDamage, Fault::PeerMissing, Fault::PeerSource]);
    }
    for fault in faults {
        layout.fault.set(fault);
        let rejected = run.advance_profiled(Some(&layout.real.team)).is_err();
        layout.fault.set(Fault::None);
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || run.checkpoint_bytes(&[])? != parent {
            return Err("changed parent or accepted a damaged geometry packet".into());
        }
    }
    let (event, p) = run.advance_profiled(Some(&layout.real.team))?;
    if p.prediction_clips != 128
        || p.path_checks != 64
        || (local
            && (p.lloyd_cells != p.local_predictions
                || p.lloyd_faces >= p.lloyd_global_faces
                || p.lloyd_imports == 0
                || p.lloyd_received == 0))
        || (owner_proofs && p.path_bytes != 33 * layout.ranks().get())
        || p.clipping.owners != 64
        || event != serial.advance()?
        || run.checkpoint_bytes(&[])? != serial.checkpoint_bytes(&[])?
    {
        return Err("compact prediction retry changed the pending checkpoint".into());
    }
    let mode = if local {
        "LOCAL"
    } else if owner_proofs {
        "PROOFS"
    } else {
        "COMPACT"
    };
    println!(
        "{mode} {} mismatch checksum generation path drift rollback retry",
        layout.rank()
    );
    Ok(())
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum ClosingRoute {
    Lloyd,
    Incident,
    Stencil,
    Columns,
    Writer,
    Gas,
    Matrix,
    Field,
    Inputs,
    Curl,
    Tensors,
    Blocks,
    Incidences,
    Adjacency,
    SparseSetup,
    FirstRingKeys,
    OwnerSlopes,
}

fn check_lloyd_close(layout: &Check<'_>, route: ClosingRoute) -> Result<()> {
    let slopes = route == ClosingRoute::OwnerSlopes;
    let incident = route >= ClosingRoute::Incident;
    let stencil = route >= ClosingRoute::Stencil;
    let compact = route >= ClosingRoute::Columns;
    let writer = route >= ClosingRoute::Writer;
    let owner_gas = route >= ClosingRoute::Gas;
    let close_matrix = route >= ClosingRoute::Matrix;
    let close_field = route >= ClosingRoute::Field;
    let inputs = route >= ClosingRoute::Inputs;
    let curl = route >= ClosingRoute::Curl;
    let tensors = route >= ClosingRoute::Tensors;
    let blocks = route >= ClosingRoute::Blocks;
    let incidences = route >= ClosingRoute::Incidences;
    let mut serial = fixture::start("irregular", "mixed", 4, 2_f64.powi(-19), 4, [0.; 3])?;
    let tag = b"lloyd-close-faults";
    let enter = |image: &[u8]| -> Result<_> {
        let mut run = MovingSteps3::from_checkpoint(image)?
            .0
            .distribute_partitioned_gas(layout, None)?
            .with_owner_rollback::<true>()?;
        let enabled = if slopes {
            run.enable_owner_slopes()?
        } else if route == ClosingRoute::FirstRingKeys {
            run.enable_first_ring_keys()?
        } else if route == ClosingRoute::SparseSetup {
            run.enable_sparse_setup()?
        } else if route == ClosingRoute::Adjacency {
            run.enable_transport_adjacency()?
        } else if incidences {
            run.enable_owner_incidences()?
        } else if blocks {
            run.enable_rank_drift_metrics()?
        } else if tensors {
            run.enable_owner_close_tensors()?
        } else if curl {
            run.enable_owner_close_curl()?
        } else if inputs {
            run.enable_owner_close_inputs()?
        } else if close_field {
            run.enable_owner_close_field()?
        } else if close_matrix {
            run.enable_owner_close_matrix()?
        } else if owner_gas {
            run.enable_owner_gas_close()?
        } else if writer {
            run.enable_writer_rates()?
        } else if compact {
            run.enable_compact_columns()?
        } else if stencil {
            run.enable_stencil_open()?
        } else if incident {
            run.enable_owner_parent()?
        } else {
            run.enable_lloyd_close()?
        };
        if !enabled {
            return Err("missing Lloyd close route".into());
        }
        Ok(run)
    };
    let mut run = enter(&serial.checkpoint_bytes(tag)?)?;
    let mut moved_before_close = 0;
    let mut held = 0;
    for i in 0..4 {
        let (step, p) = run.advance_profiled(None)?;
        if step != serial.advance()? {
            return Err("initial Lloyd trajectory".into());
        }
        if incident && i == 1 {
            // Close on a cost-weighted cut. The next unweighted opening
            // must transfer its exact incidence back, including histories.
            let migration = run.rebalance()?;
            moved_before_close = layout.sum_words([migration.sent as i64])[0];
            if moved_before_close == 0 {
                return Err("static opening ownership".into());
            }
        }
        if step.event.synchronized && incident {
            if p.close_rates.is_some() != writer || p.close_gas.is_some() != owner_gas {
                return Err("wrong Lloyd rate assembly path".into());
            }
            if tensors {
                let [stored, _, imported, _] = p
                    .drift_assembly
                    .and_then(|a| a.flux_moments)
                    .ok_or("missing closing tensor route")?;
                let (_, g, _) = run.collect_closed_field()?.ok_or("no tensor geometry")?;
                let actual = g.faces().iter().filter(|f| f.covariance().is_ok()).count();
                let valid = stored == p.support_faces + imported
                    && stored == actual
                    && stored < p.sweep_global;
                layout.agree(&[u8::from(valid)])?;
                if !valid {
                    return Err("unrelated face tensor retained".into());
                }
            }
            held = p.support_faces;
            let ok = p.incident_supports
                && p.close_curl.is_some() == curl
                && (!curl || (p.moment_faces == p.support_faces && p.local_fits))
                && p.support_faces == p.sweep_faces
                && p.support_faces < p.sweep_global;
            layout.agree(&[u8::from(ok)])?;
            if !ok {
                return Err("global Lloyd polygon retention".into());
            }
        }
    }
    let parent = serial.checkpoint_bytes(tag)?;
    if run.closed_field().is_some() == close_field
        || run.collect_closed_field()?.ok_or("no collected field")?.2
            != serial.synchronized().field()
        || run.resident_parent().is_some()
        || run.checkpoint_bytes(tag)? != parent
    {
        return Err("wrong accepted Lloyd parent".into());
    }
    if incident {
        let storage = run.accepted_storage().ok_or("no accepted owner rows")?;
        let n = layout.sum_words([storage[1] as i64])[0];
        let valid = n == 64 && storage[0] == 64 && storage[1] < 64;
        layout.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("wrong accepted owner storage".into());
        }
        // A bad tick-zero publication must leave the compact parent and
        // old cut reusable for an immediate retry, without reading a file.
        let failures: &[Fault] = if stencil {
            &[
                Fault::OpeningGas,
                if inputs {
                    Fault::ClosedVector
                } else {
                    Fault::OpeningPotential
                },
                Fault::OpeningLimit,
                Fault::OpeningRank,
                Fault::OpeningFlow,
            ]
        } else {
            &[
                Fault::ParentRow,
                Fault::ParentRank,
                Fault::SyncChecksum,
                Fault::SyncGeneration,
            ]
        };
        let columns = [
            Fault::CompactOrder,
            Fault::CompactClock,
            Fault::CompactValue,
            Fault::CompactMissing,
        ];
        let extra = if compact { &columns[..] } else { &[] };
        for fault in failures
            .iter()
            .chain(extra)
            .copied()
            .chain(inputs.then_some(Fault::ClosedScalar))
            .chain(close_field.then_some(Fault::ClosedField))
            .chain(slopes.then_some(Fault::SlopeMissing))
            .chain(slopes.then_some(Fault::SlopeFinite))
            .chain(slopes.then_some(Fault::Fold))
            .chain(slopes.then_some(Fault::FoldClock))
        {
            layout.fault.set(fault);
            let rejected = run.advance().is_err();
            let changed = layout.fault.replace(Fault::None) == Fault::None;
            let counts = layout.sum_words([i64::from(changed), i64::from(rejected)]);
            if counts != [1, layout.ranks().get() as i64] {
                return Err("expected one bad opening packet and collective rejection".into());
            }
            let image = run.checkpoint_bytes(tag)?;
            let ok = image == parent
                && run.accepted_storage() == Some(storage)
                && (run.closed_field().is_some() != close_field)
                && run.closed_field_storage().is_some() == close_field
                && run.resident_parent().is_none()
                && run.local_pending_cells() == 0;
            layout.agree(&[u8::from(ok)])?;
            if !ok {
                return Err("opening rejection changed the compact parent".into());
            }
        }
    }
    for i in 0..3 {
        let (step, p) = run.advance_profiled(None)?;
        if step != serial.advance()? {
            return Err("pending Lloyd trajectory".into());
        }
        let valid = (p.parent_exchange.is_some() == (incident && !stencil && i == 0))
            && (p.opening_rows.is_some() == (stencil && i == 0))
            && (!compact
                || i != 0
                || p.opening_matrix
                    .is_some_and(|[reuse, _, _, remote, _, sent, recv, bytes]| {
                        reuse == 1 && remote > 0 && [sent, recv, bytes] == [0; 3]
                    }))
            && match p.reopened_faces {
                Some([old, new, moved, total]) => {
                    incident
                        && i == 0
                        && old == held
                        && new == p.support_faces
                        && old < total
                        && new < total
                        && total == p.sweep_global
                        && moved as i64 == moved_before_close
                }
                None => !incident || i != 0,
            };
        layout.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("wrong Lloyd opening incidence or migration".into());
        }
        if let Some([old, new, moved, total]) = p.reopened_faces {
            if compact {
                println!(
                    "COLUMNFAULTS {} order clock value missing retry",
                    layout.rank()
                );
            }
            if stencil {
                println!(
                    "STENCILFAULTS {} gas potential limit rank flow retry {old} {new} {moved} {total}",
                    layout.rank()
                );
            } else {
                println!(
                    "REOPENFAULTS {} checksum generation retry {old} {new} {moved} {total}",
                    layout.rank()
                );
            }
        }
        if i == 1 {
            let moved = run.rebalance()?;
            if layout.sum_words([moved.sent_pending as i64])[0] == 0 {
                return Err("no pending migration".into());
            }
        }
    }
    let pending = serial.checkpoint_bytes(tag)?;
    if run.checkpoint_bytes(tag)? != pending || serial.pending_cells() == 0 {
        return Err("wrong pending Lloyd image".into());
    }
    let rate_faults = [
        Fault::RateOrder,
        Fault::RateTick,
        Fault::RateValue,
        Fault::RateMissing,
        Fault::RateClock,
    ];
    let extra = if writer { &rate_faults[..] } else { &[] };
    let gas_faults = [Fault::OpeningGas, Fault::GasEcho, Fault::GasDigest];
    for fault in [
        Fault::CloseFinite,
        Fault::CloseChecksum,
        Fault::CloseMissing,
        Fault::CloseLateMissing,
        Fault::CloseOwner,
        Fault::CloseGeneration,
        Fault::CloseReceipt,
        Fault::CloseWitness,
    ]
    .into_iter()
    .chain(extra.iter().copied())
    .chain(slopes.then_some(Fault::CellLateField))
    .chain(gas_faults.into_iter().filter(|_| owner_gas))
    .chain(close_matrix.then_some(Fault::MatrixPeak))
    .chain(curl.then_some(Fault::CompactFinite))
    .chain(curl.then_some(Fault::MotionFinite))
    .chain(curl.then_some(Fault::RawFinite))
    .chain(tensors.then_some(Fault::TensorFinite))
    .chain(tensors.then_some(Fault::TensorMissing))
    .chain(blocks.then_some(Fault::BlockFinite))
    .chain(blocks.then_some(Fault::BlockMissing))
    .chain(incidences.then_some(Fault::BlockSurface))
    .chain(slopes.then_some(Fault::SlopeMissing))
    .chain(slopes.then_some(Fault::SlopeFinite))
    .chain(inputs.then_some(Fault::ClosedScalar))
    .chain(inputs.then_some(Fault::ClosedVector))
    .chain(close_field.then_some(Fault::ClosedField))
    {
        layout.fault.set(fault);
        let rejected = run.advance().is_err();
        let changed = layout.fault.replace(Fault::None) == Fault::None;
        let counts = layout.sum_words([i64::from(changed), i64::from(rejected)]);
        if counts != [1, layout.ranks().get() as i64] {
            return Err(format!(
                "{fault:?} changed {} messages and was rejected on {} of {} ranks",
                counts[0],
                counts[1],
                layout.ranks()
            )
            .into());
        }
        let restored = run.checkpoint_bytes(tag)? == parent
            && run.local_pending_cells() == 0
            && run.resident_parent().is_some()
            && run.rollback_storage().is_none();
        layout.agree(&[u8::from(restored)])?;
        if !restored {
            return Err("Lloyd rollback changed the accepted parent".into());
        }
        run = enter(&pending)?;
    }
    let got = run.advance()?;
    if !got.event.synchronized
        || got != serial.advance()?
        || run.checkpoint_bytes(tag)? != serial.checkpoint_bytes(tag)?
    {
        return Err("Lloyd retry differs from serial".into());
    }
    if tensors {
        // Resume from the restricted close, without a file round trip.
        let caps = vec![2_f64.powi(-21); 64];
        serial = serial.with_cell_step_caps(caps.clone())?;
        run.set_cell_step_caps(caps)?;
        let next = run.advance()?;
        if !next.event.synchronized
            || next.event.time != serial.advance()?.event.time
            || run.resident_parent().is_none()
            || run.checkpoint_bytes(tag)? != serial.checkpoint_bytes(tag)?
        {
            return Err("tensor common-clock transition differs from serial".into());
        }
        println!(
            "TENSORFAULTS {} finite missing rollback retry common flux",
            layout.rank()
        );
    }
    if slopes {
        // Existing owner-slope runners consume exactly thirteen stdout records.
        eprintln!("CELLFAULTS {} late-field rollback retry", layout.rank());
        println!(
            "SLOPEFAULTS {} finite missing close opening rollback retry",
            layout.rank()
        );
    }
    if incidences {
        println!("SIDEFAULTS {} surface rollback retry", layout.rank());
    }
    if blocks {
        println!(
            "BLOCKFAULTS {} finite missing rollback retry",
            layout.rank()
        );
    }
    if curl {
        println!(
            "CURLFAULTS {} column motion raw rollback retry",
            layout.rank()
        );
    }
    if inputs {
        println!(
            "INPUTFAULTS {} vector scalar close opening rollback retry",
            layout.rank()
        );
    }
    if close_field {
        if run
            .collect_closed_field()?
            .ok_or("missing retry diagnostic")?
            .2
            != serial.synchronized().field()
        {
            return Err("distributed field retry changed".into());
        }
        println!(
            "FIELDFAULTS {} close opening gather rollback retry",
            layout.rank()
        );
    }
    if close_matrix {
        println!("MATRIXFAULTS {} peak rollback retry", layout.rank());
    }
    if owner_gas {
        println!(
            "GASFAULTS {} value echo digest rollback retry",
            layout.rank()
        );
    }
    if writer {
        println!(
            "WRITERFAULTS {} order tick value missing clock rollback retry",
            layout.rank()
        );
    }
    println!(
        "LLOYDFAULTS {} checksum missing owner generation receipt witness rollback retry",
        layout.rank()
    );
    Ok(())
}

fn check_synchronized(layout: &Check<'_>) -> Result<()> {
    let mut serial = fixture::start("irregular", "mixed", 4, 2_f64.powi(-19), 4, [0.; 3])?;
    let parent = serial.checkpoint_bytes(&[])?;
    let initial = MovingSteps3::from_checkpoint(&parent)?.0;
    let mismatch = if layout.rank() == 0 {
        initial.distribute_synchronized_rows(layout, None)
    } else {
        initial.distribute_potential_halo(layout, None)
    };
    if mismatch.is_ok() {
        return Err("accepted inconsistent synchronization modes".into());
    }
    let restore = |image: &[u8]| {
        MovingSteps3::from_checkpoint(image)?
            .0
            .distribute_synchronized_rows(layout, None)
    };
    let mut run = restore(&parent)?;
    for _ in 0..3 {
        let event = run.advance()?;
        if event != serial.advance()? || event.event.synchronized {
            return Err("unexpected synchronization clock".into());
        }
    }
    let pending = run.checkpoint_bytes(&[])?;
    if pending != serial.checkpoint_bytes(&[])? || serial.pending_cells() == 0 {
        return Err("wrong pending checkpoint".into());
    }
    for fault in [Fault::SyncChecksum, Fault::SyncGeneration] {
        layout.fault.set(fault);
        let rejected = run.advance_profiled(Some(&layout.real.team)).is_err();
        layout.fault.set(Fault::None);
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || run.checkpoint_bytes(&[])? != parent {
            return Err("failed to roll back the synchronized window".into());
        }
        run = restore(&pending)?;
    }
    let (report, p) = run.advance_profiled(Some(&layout.real.team))?;
    let valid = report == serial.advance()?
        && report.event.synchronized
        && p.synchronized_rows
        && p.derivative_rows < p.cells
        && p.field_rows == p.cells;
    layout.agree(&[u8::from(valid)])?;
    if !valid || run.checkpoint_bytes(&[])? != serial.checkpoint_bytes(&[])? {
        return Err("different synchronized checkpoint on retry".into());
    }
    println!(
        "SYNCROWS {} mismatch checksum generation rollback restart retry",
        layout.rank()
    );
    Ok(())
}

fn check(layout: &Check<'_>) -> Result<()> {
    // Rank one only receives. All remaining ranks participate without
    // sending or receiving a value. A rejected payload must be reusable.
    let idle = layout
        .real
        .repeat_halo::<3>("idle", HaloPlan::new(vec![0], [(0, 1)])?)?;
    let row = [[2., -3., 5.]];
    let input = if layout.rank() == 0 { &row[..] } else { &[] };
    if idle.apply(&[]).is_ok() {
        return Err("empty producer accepted".into());
    }
    for _ in 0..2 {
        let out = idle.apply(input)?;
        let expected = if layout.rank() == 1 { &row[..] } else { &[] };
        layout.agree(&[u8::from(out == expected)])?;
        if out != expected {
            return Err("idle projection plan".into());
        }
    }
    let start = fixture::start("wave", "mixed", 8, 1. / 512., 4, [0.; 3])?;
    let parent = start.checkpoint_bytes(&[])?;
    let mut projected = MovingSteps3::from_checkpoint(&parent)?
        .0
        .distribute_projection(layout, None)?;
    for fault in [
        Fault::Summary,
        Fault::Row,
        Fault::Column,
        Fault::Product,
        Fault::Sum,
    ] {
        layout.fault.set(fault);
        let rejected = projected.advance().is_err();
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || projected.checkpoint_bytes(&[])? != parent {
            return Err("failed to roll back a distributed projection".into());
        }
    }
    layout.fault.set(Fault::None);
    let mut reference = MovingSteps3::from_checkpoint(&parent)?.0;
    for _ in 0..4 {
        if projected.advance()? != reference.advance()?
            || projected.checkpoint_bytes(&[])? != reference.checkpoint_bytes(&[])?
        {
            return Err("distributed projection retry changed a checkpoint".into());
        }
    }
    let mut metric = MovingSteps3::from_checkpoint(&parent)?
        .0
        .distribute_metric(layout, None)?;
    for fault in [Fault::Magnetic, Fault::Mean, Fault::Row] {
        layout.fault.set(fault);
        let rejected = metric.advance_profiled(Some(&layout.real.team)).is_err();
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || metric.checkpoint_bytes(&[])? != parent {
            return Err("failed to roll back owner metric".into());
        }
    }
    layout.fault.set(Fault::None);
    let mut expected = MovingSteps3::from_checkpoint(&parent)?.0;
    for _ in 0..4 {
        if metric.advance_profiled(Some(&layout.real.team))?.0 != expected.advance()?
            || metric.checkpoint_bytes(&[])? != expected.checkpoint_bytes(&[])?
        {
            return Err("different state after owner metric failure".into());
        }
    }
    println!("METRIC {} field mean action retry", layout.rank());
    if layout.ranks().get() > 1 {
        let p = BalancePolicy3 {
            imbalance_percent: 15,
            change_cost: 0,
        };
        let run = MovingSteps3::from_checkpoint(&parent)?.0;
        let failed = if layout.rank() == 0 {
            run.distribute_assembly_work(layout, p).is_err()
        } else {
            run.distribute_assembly(layout, Some(p)).is_err()
        };
        layout.agree(&[u8::from(failed)])?;
        if !failed {
            return Err("accepted inconsistent prediction work".into());
        }
        println!("WORK {} mismatch", layout.rank());
    }
    let mut assembled = MovingSteps3::from_checkpoint(&parent)?
        .0
        .distribute_assembly(layout, None)?;
    for fault in [Fault::Peak, Fault::Row, Fault::Column] {
        layout.fault.set(fault);
        let rejected = assembled.advance_profiled(Some(&layout.real.team)).is_err();
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || assembled.checkpoint_bytes(&[])? != parent {
            return Err("failed to roll back partial moving matrix".into());
        }
    }
    layout.fault.set(Fault::None);
    let mut reference = MovingSteps3::from_checkpoint(&parent)?.0;
    for _ in 0..4 {
        let (report, p) = assembled.advance_profiled(Some(&layout.real.team))?;
        let expected = reference.advance()?;
        let same = assembled.checkpoint_bytes(&[])? == reference.checkpoint_bytes(&[])?;
        let valid = same && report == expected && p.local_matrix != report.event.synchronized;
        layout.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("different checkpoint after matrix failure".into());
        }
    }
    println!("ASSEMBLY {} scale row column retry", layout.rank());
    let mut run = start.distribute_stencils(layout, None)?;
    for fault in [
        Fault::Gas,
        Fault::Fold,
        Fault::Field,
        Fault::Moment,
        Fault::Face,
        Fault::Rate,
    ] {
        layout.fault.set(fault);
        let rejected = run.advance().is_err();
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || run.checkpoint_bytes(&[])? != parent {
            return Err("failed to roll back routed stage".into());
        }
    }
    layout.fault.set(Fault::None);
    run.advance()?;
    run.advance()?;
    let pending = run.checkpoint_bytes(&[])?;
    let mut serial = MovingSteps3::from_checkpoint(&pending)?.0;
    if serial.pending_cells() == 0 {
        return Err("missing pending flux".into());
    }
    let rank = layout.rank();
    let last = layout.ranks().get() - 1;
    if run.checkpoint_on_rank(&[], rank).is_ok()
        || run.checkpoint_on_rank(&[u8::from(rank == 0)], last).is_ok()
        || run.checkpoint_on_rank(&[], last + 1).is_ok()
    {
        return Err("writer mismatch accepted".into());
    }
    layout.fault.set(Fault::Writer);
    let rejected = run.checkpoint_on_rank(&[], 0).is_err();
    layout.agree(&[u8::from(rejected)])?;
    if !rejected {
        return Err("missing face accepted on output".into());
    }
    layout.fault.set(Fault::None);
    for writer in [0, last] {
        let b = run.checkpoint_on_rank(&[], writer)?;
        if b.as_deref() != (rank == writer).then_some(pending.as_slice()) {
            return Err("different writer checkpoint after failure".into());
        }
    }
    for fault in [Fault::History, Fault::Cursor] {
        layout.fault.set(fault);
        let rejected = run.rebalance().is_err();
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || run.checkpoint_bytes(&[])? != pending {
            return Err("failed migration damaged the pending window".into());
        }
    }
    layout.fault.set(Fault::None);
    run.rebalance()?;
    for _ in 0..2 {
        if run.advance()? != serial.advance()?
            || run.checkpoint_bytes(&[])? != serial.checkpoint_bytes(&[])?
        {
            return Err("serial comparison failed after retry".into());
        }
    }
    println!(
        "PASSED {} idle summary row column product sum gas fold field moment face rate history writer retry",
        layout.rank()
    );
    Ok(())
}

/// Exercise actual mixed-clock migration on the direct transport. Reject
/// faults before changing the cut, retry, rotate the writer, then close.
fn check_handoff(layout: &Check<'_>) -> Result<()> {
    let tag = b"streamed-handoff";
    let mut serial = fixture::start("irregular", "mixed", 4, 2_f64.powi(-19), 4, [0.; 3])?;
    let mut run = MovingSteps3::from_checkpoint(&serial.checkpoint_bytes(tag)?)?
        .0
        .distribute_partitioned_gas(layout, None)?
        .with_owner_rollback::<true>()?;
    if !run.enable_owner_slopes()? || !layout.local_face_routes() {
        return Err("direct mixed-clock transport required".into());
    }
    for _ in 0..2 {
        if run.advance()? != serial.advance()?
            || run.checkpoint_bytes(tag)? != serial.checkpoint_bytes(tag)?
        {
            return Err("changed handoff prefix".into());
        }
    }
    let pending = serial.checkpoint_bytes(tag)?;
    if serial.pending_cells() == 0 {
        return Err("no unresolved flux to migrate".into());
    }
    for fault in [
        Fault::WriterCell,
        Fault::Writer,
        Fault::Ledger,
        Fault::History,
        Fault::Cursor,
    ] {
        layout.fault.set(fault);
        let rejected = if matches!(fault, Fault::WriterCell | Fault::Writer) {
            run.checkpoint_on_rank(tag, 0).is_err()
        } else {
            run.rebalance().is_err()
        };
        layout.fault.set(Fault::None);
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || run.checkpoint_bytes(tag)? != pending {
            return Err("damaged row accepted or pending window changed".into());
        }
    }
    let migration = run.rebalance()?;
    let rank = layout.rank();
    let last = layout.ranks().get() - 1;
    for writer in [0, last] {
        let image = run.checkpoint_on_rank(tag, writer)?;
        let valid = image.as_deref() == (rank == writer).then_some(pending.as_slice());
        layout.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("rotated writer changed the pending image".into());
        }
    }
    for stage in [
        "moving-ledger",
        "moving-history",
        "output-cells",
        "output-faces",
    ] {
        let [count, made, kept, got, sent] = layout
            .real
            .last_sparse_rows(stage)
            .ok_or("missing migration traffic")?;
        let [bytes, dense] = layout
            .real
            .last_cell_storage(stage)
            .ok_or("missing direct migration route")?;
        println!("HANDOFF {rank} {stage} {count} {made} {kept} {got} {sent} {bytes} {dense}");
    }
    for _ in 0..2 {
        if run.advance()? != serial.advance()?
            || run.checkpoint_bytes(tag)? != serial.checkpoint_bytes(tag)?
        {
            return Err("serial comparison failed after handoff".into());
        }
    }
    println!(
        "RETRY {rank} {} {} {} faults 5 writers 2 closes 2",
        migration.sent, migration.sent_pending, migration.received
    );
    Ok(())
}

/// One rejecting owner must stop every rank at the same accepted parent.
/// One conservative veto must restore the original CFL exchange exactly
/// once. The next windows have to certify their ceilings independently.
fn check_clock_votes(layout: &Check<'_>) -> Result<()> {
    let tag = b"clock-vote-faults";
    let mut serial = fixture::start("irregular", "mixed", 4, 2_f64.powi(-19), 4, [0.; 3])?;
    let mut run = MovingSteps3::from_checkpoint(&serial.checkpoint_bytes(tag)?)?
        .0
        .distribute_partitioned_gas(layout, None)?
        .with_owner_rollback::<true>()?;
    if !run.enable_owner_slopes()? {
        return Err("missing owner clock route".into());
    }
    run.enable_cap_clock()?;
    let mut traffic = 0;
    for tick in 1..=16 {
        if tick == 5 {
            let parent = run.checkpoint_bytes(tag)?;
            let stored = run.accepted_storage().ok_or("missing clock parent")?;
            layout.fault.set(Fault::InvalidClockVote);
            let rejected = run.advance().is_err_and(|e| {
                e.to_string()
                    .contains("invalid Lloyd opening limit or ceiling")
            });
            let changed = layout.fault.replace(Fault::None) == Fault::None;
            let counts = layout
                .real
                .sum_words([i64::from(changed), i64::from(rejected)]);
            if counts != [1, layout.ranks().get() as i64] {
                return Err("expected one invalid vote and unanimous rejection".into());
            }
            let intact = run.checkpoint_bytes(tag)? == parent
                && run.accepted_storage() == Some(stored)
                && run.local_pending_cells() == 0;
            layout.agree(&[u8::from(intact)])?;
            if !intact {
                return Err("invalid vote changed accepted clock".into());
            }
            layout.fault.set(Fault::TighterClockVote);
        }
        let (step, profile) = run.advance_profiled(None)?;
        if tick == 5 {
            let changed = layout.fault.replace(Fault::None) == Fault::None;
            if layout.real.sum_words([i64::from(changed)]) != [1] {
                return Err("expected exactly one clock veto".into());
            }
        }
        let expected = matches!(tick, 5 | 9 | 13).then_some(tick != 5);
        let same_step = step == serial.advance()?;
        let same_bytes = run.checkpoint_bytes(tag)? == serial.checkpoint_bytes(tag)?;
        let valid = same_step
            && same_bytes
            && profile.clock_caps_certified == expected
            && match (profile.opening_rows, expected) {
                (Some([64, own, _, _, bytes]), Some(false)) if own <= 64 => {
                    traffic = bytes;
                    bytes == (64 - own) * 8 + (layout.ranks().get() - 1) * 112
                }
                (Some([64, _, _, _, 0]), Some(true)) | (None, None) => true,
                _ => false,
            };
        layout.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("clock vote, limit traffic or checkpoint changed".into());
        }
    }
    println!(
        "CLOCKFAULTS {} invalid rollback veto {traffic} recertified 2 checkpoints 16",
        layout.rank()
    );
    Ok(())
}

fn main() {
    let (u, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = u.world();
    if support < Threading::Funneled || world.size() < 2 {
        world.abort(2);
    }
    let team = RankTeam::new(NonZeroUsize::MIN).unwrap_or_else(|_| world.abort(2));
    let direct = MpiLayout::new(&world, team, true).with_curve(Curve::PeanoHilbert);
    let case = std::env::args().nth(2).unwrap_or_default();
    direct
        .agree(case.as_bytes())
        .unwrap_or_else(|_| world.abort(2));
    let direct = if matches!(
        case.as_str(),
        "peers"
            | "lloyd-close"
            | "incident-close"
            | "stencil-open"
            | "compact-columns"
            | "writer-rates"
            | "owner-gas-close"
            | "owner-close-matrix"
            | "owner-close-field"
            | "owner-close-inputs"
            | "owner-close-curl"
            | "owner-close-tensors"
            | "rank-drift-metrics"
            | "owner-incidences"
            | "transport-adjacency"
            | "sparse-setup"
            | "first-ring-keys"
            | "owner-slopes"
            | "cap-clock"
            | "handoff"
    ) {
        direct.with_peer_halos()
    } else {
        direct
    };
    let relays = std::env::args().nth(1).as_deref() == Some("relay");
    direct
        .agree(&[u8::from(relays)])
        .unwrap_or_else(|_| world.abort(2));
    let layout = Check {
        real: if relays {
            direct
                .with_node_relays(true)
                .unwrap_or_else(|_| world.abort(2))
        } else {
            direct
        },
        fault: Cell::new(Fault::None),
        test_tensors: matches!(
            case.as_str(),
            "owner-close-tensors"
                | "rank-drift-metrics"
                | "owner-incidences"
                | "transport-adjacency"
                | "sparse-setup"
                | "first-ring-keys"
                | "owner-slopes"
        ),
    };
    let run = || -> Result<()> {
        layout.agree(case.as_bytes())?;
        if !relays && matches!(case.as_str(), "peers" | "owner-slopes") {
            check_face_routes(&layout)?;
        }
        match case.as_str() {
            "compact-lloyd" => check_compact(&layout,false,false),
            "owner-proofs"=>check_compact(&layout,true,false),
            "local-lloyd"=>check_compact(&layout,true,true),
            "sync-rows" => check_synchronized(&layout),
            "owner-close-inputs" if !relays => check_lloyd_close(&layout,ClosingRoute::Inputs),
            "owner-close-curl" if !relays => check_lloyd_close(&layout,ClosingRoute::Curl),
            "cap-clock" if !relays => check_clock_votes(&layout),
            "handoff" if !relays => check_handoff(&layout),
            "owner-slopes" if !relays => check_lloyd_close(&layout,ClosingRoute::OwnerSlopes),
            "first-ring-keys" if !relays => check_lloyd_close(&layout,ClosingRoute::FirstRingKeys),
            "sparse-setup" if !relays => check_lloyd_close(&layout,ClosingRoute::SparseSetup),
            "transport-adjacency" if !relays => check_lloyd_close(&layout,ClosingRoute::Adjacency),
            "owner-incidences" if !relays => check_lloyd_close(&layout,ClosingRoute::Incidences),
            "rank-drift-metrics" if !relays => check_lloyd_close(&layout,ClosingRoute::Blocks),
            "owner-close-tensors" if !relays => check_lloyd_close(&layout,ClosingRoute::Tensors),
            "lloyd-close" if !relays => check_lloyd_close(&layout,ClosingRoute::Lloyd),
            "incident-close" if !relays => check_lloyd_close(&layout,ClosingRoute::Incident),
            "stencil-open" if !relays => check_lloyd_close(&layout,ClosingRoute::Stencil),
            "owner-close-field" if !relays => check_lloyd_close(&layout,ClosingRoute::Field),
            "owner-close-matrix" if !relays => check_lloyd_close(&layout,ClosingRoute::Matrix),
            "owner-gas-close" if !relays => check_lloyd_close(&layout,ClosingRoute::Gas),
            "writer-rates" if !relays => check_lloyd_close(&layout,ClosingRoute::Writer),
            "compact-columns" if !relays => check_lloyd_close(&layout,ClosingRoute::Columns),
            "clip" => check_clipping(&layout),
            "window" => check_opening(&layout),
            "fits" => check_fits(&layout, false, false),
            "linear" => check_fits(&layout, true, false),
            "potential" => check_fits(&layout, true, true),
            "peers" if !relays => check_peer_keys(&layout),
            "" => check(&layout),
            _ => Err("expected clip, window, fits, linear, potential, sync-rows, compact-lloyd, owner-proofs, local-lloyd, direct lloyd-close, direct incident-close, direct stencil-open, direct compact-columns, direct writer-rates, direct owner-gas-close, direct owner-close-matrix, direct owner-close-field, direct owner-close-inputs, direct owner-close-curl, direct owner-close-tensors, direct rank-drift-metrics, direct owner-incidences, direct transport-adjacency, direct sparse-setup, direct first-ring-keys, direct owner-slopes, direct cap-clock or direct peers".into()),
        }
    };
    if let Err(e) = run() {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn packet(tag: u64, symmetric: bool) -> (Vec<u8>, usize) {
        let mut w = mhd_io::Encoder::new();
        w.bytes(&[0; 32]);
        for v in [0, 0, 1, 0, 0, 0, 0, 0] {
            w.usize(v);
        }
        w.floats(&[0.; 3]);
        w.float(1.);
        w.floats(&[0.; 3]);
        if tag != LOCAL_MOMENTS {
            w.boolean(symmetric);
            w.floats(&[0.; 6]);
            if !symmetric {
                w.floats(&[1.; 3]);
            }
        }
        w.float(0.75);
        let mut data = w.finish();
        let surface = data.len();
        if tag != BLOCKS {
            data.extend_from_slice(&6_f64.to_le_bytes());
            data.extend_from_slice(&0.5_f64.to_le_bytes());
        }
        (mhd_io::seal(tag, &data), surface)
    }

    #[test]
    fn drift_faults_change_only_the_intended_metric_and_keep_the_seal() {
        for (tag, symmetric) in [
            (BLOCKS, true),
            (OWNED, true),
            (OWNED, false),
            (LOCAL_MOMENTS, true),
        ] {
            let (original, surface) = packet(tag, symmetric);
            for (fault, offset) in [(Fault::BlockFinite, 128), (Fault::BlockSurface, surface)] {
                let mut row = original.clone();
                let changed = damage_block(&mut row, fault);
                let mut expected = mhd_io::unseal(&original, tag).unwrap().to_vec();
                if tag == BLOCKS && fault == Fault::BlockSurface {
                    assert!(!changed);
                } else {
                    assert!(changed);
                    expected[offset] ^= 1;
                }
                assert_eq!(mhd_io::unseal(&row, tag).unwrap(), expected);
            }
            let mut row = original;
            assert!(damage_block(&mut row, Fault::BlockMissing));
            assert!(row.is_empty());
        }
    }

    #[test]
    fn drift_faults_skip_unrelated_or_truncated_payloads() {
        for mut row in [
            mhd_io::seal(BLOCKS - 1, &[0; 256]),
            mhd_io::seal(LOCAL_MOMENTS, &[0; 175]),
            mhd_io::seal(OWNED, &[0; 128]),
        ] {
            let original = row.clone();
            assert!(!damage_block(&mut row, Fault::BlockSurface));
            assert_eq!(row, original);
        }
    }
}
