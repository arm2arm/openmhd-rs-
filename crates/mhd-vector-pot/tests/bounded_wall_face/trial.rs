//! Transaction on a disposable integral balance. No time, mesh or field update.
use super::binding::{Hash, Request, View, digest, floats, key_bytes, witness};
use mhd_core::{
    Conservative, Vec3, cross, dot,
    wall::{self, Exchange, Ledger},
};
use moving_mesh::three_d::{FaceKey3, GeometryError3};
use std::collections::BTreeSet;

#[derive(Debug, PartialEq)]
pub enum Failure {
    Geometry(GeometryError3),
    Wall(wall::Error),
    Trial(&'static str),
}

use Failure::Trial;
type Result<T> = std::result::Result<T, Failure>;
type Id = (FaceKey3, [u64; 3], u64);
pub type Pair = [Ledger; 2];
pub const EMPTY: Ledger = Ledger {
    impulse: [0.; 3],
    torque: [0.; 3],
    work: 0.,
};

#[derive(Clone)]
pub struct Entry {
    pub id: Id,
    pub pair: Pair,
    pub provenance: Hash,
    pub receipt: Vec<u8>,
}

#[derive(Clone)]
pub struct Balance {
    pub cell: Conservative,
    pub tracers: [f64; 2],
    pub journal: Vec<Entry>,
    pub patches: [Pair; 6],
    pub global: Pair,
    pub applied: BTreeSet<Id>,
}

#[derive(Default)]
pub struct Counts {
    pub solves: usize,
    pub stages: usize,
    pub publishes: usize,
}

fn encode_id(b: &mut Vec<u8>, (key, epochs, slot): Id) {
    key_bytes(b, key);
    b.extend(epochs.into_iter().flat_map(u64::to_le_bytes));
    b.extend(slot.to_le_bytes());
}

fn encode_pair(b: &mut Vec<u8>, pair: Pair) {
    for l in pair {
        floats(b, l.impulse);
        floats(b, l.torque);
        floats(b, [l.work]);
    }
}

fn add(target: &mut Pair, pair: Pair) {
    for (acc, entry) in target.iter_mut().zip(pair) {
        for k in 0..3 {
            acc.impulse[k] += entry.impulse[k];
            acc.torque[k] += entry.torque[k];
        }
        acc.work += entry.work;
    }
}

impl Balance {
    pub fn bytes(&self, v: &View<'_>) -> Vec<u8> {
        let mut b = v.preimage(v.trusted).unwrap();
        b.extend(v.trusted.seal);
        floats(&mut b, self.cell);
        floats(&mut b, self.tracers);
        b.extend((self.journal.len() as u64).to_le_bytes());
        for entry in &self.journal {
            encode_id(&mut b, entry.id);
            encode_pair(&mut b, entry.pair);
            b.extend(entry.provenance);
            b.extend((entry.receipt.len() as u64).to_le_bytes());
            b.extend(&entry.receipt);
        }
        for pair in self.patches {
            encode_pair(&mut b, pair);
        }
        encode_pair(&mut b, self.global);
        b.extend((self.applied.len() as u64).to_le_bytes());
        for &id in &self.applied {
            encode_id(&mut b, id);
        }
        b
    }
}

#[derive(Clone)]
pub struct Proposal {
    pub entry: Entry,
    pub outward: Conservative,
    pub tracer_flux: [f64; 2],
    pub representation: Vec3,
    pub exchange: Exchange,
}

impl Proposal {
    fn new(v: &View<'_>, req: Request, id: Id, x: Exchange) -> Result<Self> {
        let requested = v.preimage(req).map_err(Failure::Geometry)?;
        let mut receipt = v
            .preimage(Request {
                q: x.incident,
                ..req
            })
            .map_err(Failure::Geometry)?;
        if digest(&requested) != req.seal || digest(&receipt) != req.seal || requested != receipt {
            return Err(Trial("binding"));
        }
        witness("request", &requested);
        witness("returned", &receipt);
        let q = x.incident;
        let scale = q.area * q.dt_weight;
        let f = x.lab_flux;
        let [px, py, pz] = f.momentum;
        let outward = [f.mass, px, py, pz, f.energy].map(|u| scale * u);
        let tracer_flux = [f.cold * scale, f.metal * scale];
        let representation = cross(
            std::array::from_fn(|k| v.centroid[k] - q.face[k]),
            x.gas.impulse,
        );
        receipt.push(x.branch as u8);
        floats(&mut receipt, [x.root.point]);
        floats(&mut receipt, x.root.bracket);
        floats(&mut receipt, x.root.pressure);
        floats(&mut receipt, [x.root.velocity_error_bound]);
        receipt.extend(x.root.expansions.to_le_bytes());
        receipt.extend(x.root.bisections.to_le_bytes());
        receipt.push(u8::from(x.probe.is_some()));
        if let Some(probe) = x.probe {
            floats(&mut receipt, [probe.a]);
            floats(&mut receipt, probe.vacuum);
        }
        floats(&mut receipt, [x.star.density, x.star.pressure]);
        floats(&mut receipt, x.star.velocity);
        floats(&mut receipt, x.star.magnetic);
        floats(&mut receipt, [x.traction, x.cfl]);
        floats(&mut receipt, x.waves);
        for flux in [x.wall_flux, x.lab_flux] {
            floats(
                &mut receipt,
                [flux.mass, flux.energy, flux.cold, flux.metal],
            );
            floats(&mut receipt, flux.momentum);
            floats(&mut receipt, flux.induction);
        }
        floats(&mut receipt, x.emf);
        floats(&mut receipt, [x.normal_emf]);
        encode_pair(&mut receipt, [x.gas, x.support]);
        floats(&mut receipt, outward);
        floats(&mut receipt, tracer_flux);
        floats(&mut receipt, representation);
        let entry = Entry {
            id,
            pair: [x.gas, x.support],
            provenance: req.seal,
            receipt,
        };
        Ok(Self {
            entry,
            outward,
            tracer_flux,
            representation,
            exchange: x,
        })
    }

    fn apply(&self, b: &mut Balance) {
        for (u, delta) in b.cell.iter_mut().zip(self.outward) {
            *u -= delta;
        }
        for (u, delta) in b.tracers.iter_mut().zip(self.tracer_flux) {
            *u -= delta;
        }
        b.applied.insert(self.entry.id);
        b.journal.push(self.entry.clone());
        add(&mut b.global, self.entry.pair);
        add(
            &mut b.patches[self.exchange.incident.owner.patch as usize],
            self.entry.pair,
        );
    }
}

pub struct Scratch {
    pub balance: Balance,
    pub proposed: Option<Proposal>,
}

impl Scratch {
    pub fn begin(committed: &Balance) -> Self {
        Self {
            balance: committed.clone(),
            proposed: None,
        }
    }

    pub fn stage(&mut self, v: &View<'_>, req: Request, counts: &mut Counts) -> Result<()> {
        let cell = v.geometry.cell(req.cell).map_err(Failure::Geometry)?;
        let face = v.geometry.face(req.face).map_err(Failure::Geometry)?;
        let t = v.trusted;
        if req.cell != t.cell
            || req.face != t.face
            || req.key != face.key
            || req.key != t.key
            || face.left != req.cell.index()
            || !cell.incidences.iter().any(|i| i.face == req.face.index())
        {
            return Err(Trial("key"));
        }
        let id = (req.key, v.owner.epochs, req.slot);
        if self.balance.applied.contains(&id) {
            return Err(Trial("duplicate"));
        }
        let (q, live) = (req.q, t.q);
        if q.face.map(f64::to_bits) != live.face.map(f64::to_bits)
            || q.area.to_bits() != live.area.to_bits()
        {
            return Err(Trial("geometry"));
        }
        if req.slot != t.slot
            || [req.dt, req.weight, q.dt_weight, q.time].map(f64::to_bits)
                != [t.dt, t.weight, live.dt_weight, live.time].map(f64::to_bits)
        {
            return Err(Trial("quadrature"));
        }
        // The kernel checks the request owner against the independently measured one.
        let mut physical = req;
        physical.q.owner = v.owner;
        if v.preimage(physical).map_err(Failure::Geometry)?
            != v.preimage(t).map_err(Failure::Geometry)?
        {
            return Err(Trial("incident"));
        }
        if req.seal != t.seal {
            return Err(Trial("digest"));
        }
        counts.solves += 1;
        let x = wall::solve(q, v.owner, req.limits).map_err(Failure::Wall)?;
        let proposal = Proposal::new(v, req, id, x)?;
        proposal.apply(&mut self.balance);
        self.proposed = Some(proposal);
        counts.stages += 1;
        witness("stage", &self.balance.bytes(v));
        Ok(())
    }

    pub fn publish(self, v: &View<'_>, committed: &mut Balance, counts: &mut Counts) -> Result<()> {
        let proposal = self.proposed.ok_or(Trial("empty"))?;
        let last = self.balance.journal.last().ok_or(Trial("empty"))?;
        let [gas, support] = last.pair;
        if support.work != -gas.work {
            return Err(Trial("support_work"));
        }
        let x = proposal.exchange;
        let q = x.incident;
        let impulse = v.normal.map(|n| -n * x.traction * q.area * q.dt_weight);
        let torque = cross(std::array::from_fn(|k| q.face[k] - q.origin[k]), impulse);
        let work = dot(q.wall, impulse);
        if gas
            != (Ledger {
                impulse,
                torque,
                work,
            })
            || support.impulse != impulse.map(|u| -u)
            || support.torque != torque.map(|u| -u)
            || last.pair != [x.gas, x.support]
            || last.provenance != v.trusted.seal
            || last.id != (v.trusted.key, v.owner.epochs, v.trusted.slot)
            || committed.applied.contains(&last.id)
        {
            return Err(Trial("exchange"));
        }
        let mut expected = committed.clone();
        proposal.apply(&mut expected);
        if self.balance.bytes(v) != expected.bytes(v)
            || self.balance.cell[0] != committed.cell[0]
            || self.balance.tracers != committed.tracers
            || (0..3).any(|k| self.balance.cell[k + 1] - committed.cell[k + 1] != impulse[k])
            || self.balance.cell[4] - committed.cell[4] != work
        {
            return Err(Trial("balance"));
        }
        *committed = self.balance;
        counts.publishes += 1;
        Ok(())
    }
}
