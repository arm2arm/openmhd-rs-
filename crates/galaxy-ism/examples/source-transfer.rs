//! Isolated G3 owner process. See benchmarks/cosmology/source-transfer/PROTOCOL.md.
//! Only the supervising benchmark commits proposals. All quantities are SI,
//! with the scale factors of COSMIC_STARS.md and no expansion during a source.
use galaxy_ism::{
    closure::{Closure, Parameters, ThresholdGas},
    constants::GIGAYEAR,
    cooling::Primordial,
    photo::PhotoRates,
    source::{Cell, Interstellar},
    stars::{Outcome, RandomStars},
};
use galaxy_types::{CellId, EntityId};
use std::io::{self, BufRead};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

const DT: f64 = GIGAYEAR / 1000.0;

struct Owner {
    closure: Closure,
    cooling: Primordial,
    stars: RandomStars,
    a: f64,
    step: u32,
}

struct Proposal {
    id: u64,
    source: Outcome,
    momentum: [f64; 3],
    energy: f64,
    velocity: [f64; 3],
}

impl Owner {
    fn new(a: f64, target: f64, step: u32) -> Result<Self> {
        let p = Parameters {
            threshold_gas: ThresholdGas::Ionized,
            ..Parameters::default()
        };
        let threshold = p.threshold(&Primordial::new(PhotoRates::ZERO, 0.)?)?;
        Ok(Self {
            closure: Closure::new(p, threshold)?,
            cooling: Primordial::new(PhotoRates::ZERO, a.recip() - 1.)?.with_cold_gas(),
            stars: RandomStars::new([17; 32], target)?,
            a,
            step,
        })
    }

    fn propose(&self, line: &str) -> Result<Proposal> {
        let mut fields = line.split_whitespace();
        let id = fields.next().ok_or("missing id")?.parse()?;
        let values = fields
            .map(str::parse::<f64>)
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let [gas, cold, thermal, metals, volume, px, py, pz, energy] = values[..] else {
            return Err("wrong number of columns".into());
        };
        if !values.iter().all(|v| v.is_finite()) {
            return Err("nonfinite state".into());
        }
        let cell = Cell {
            gas,
            cold,
            thermal,
            metals,
            volume: volume * self.a.powi(3),
        };
        let model = Interstellar {
            closure: self.closure,
            cooling: &self.cooling,
        };
        let source = self.stars.advance(
            &model,
            &cell,
            CellId::new(EntityId::new(1, id)),
            self.step.into(),
            f64::from(self.step) * DT,
            DT,
        )?;
        let removed = source.star.map_or(0., |s| s.mass);
        let mut momentum = [px, py, pz];
        let u = momentum.map(|p| p / gas);
        for (p, v) in momentum.iter_mut().zip(u) {
            *p -= removed * v;
        }
        // The birth takes kinetic energy and a share of the heat, never
        // a share of the total energy. The harmonic flux stays on the mesh.
        let energy = energy + self.a.powi(2) * (source.cell.thermal - thermal)
            - 0.5 * removed * u.iter().map(|x| x * x).sum::<f64>();
        Ok(Proposal {
            id,
            source,
            momentum,
            energy,
            velocity: u.map(|v| v / self.a),
        })
    }
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [a, target, step] = &args[..] else {
        return Err("expected a, target mass in kg and accepted step index".into());
    };
    let owner = Owner::new(a.parse()?, target.parse()?, step.parse()?)?;
    let p = owner.closure.parameters();
    println!(
        "{} {} {}",
        owner.closure.threshold(),
        p.cloud_energy(),
        p.supernova_energy()
    );
    for line in io::stdin().lock().lines() {
        let proposal = owner.propose(&line?)?;
        let next = proposal.source.cell;
        let x = proposal.source.smooth.transfers;
        let star = proposal.source.star;
        print!("{} {}", proposal.id, owner.step);
        for value in [
            next.gas,
            next.cold,
            next.thermal,
            next.metals,
            x.formed,
            x.evaporated,
            x.condensed,
            x.cooled,
            x.heated,
            proposal.source.expected,
            star.map_or(0., |s| s.mass),
            star.map_or(0., |s| s.metals),
            star.map_or(0., |s| s.thermal),
            proposal.energy,
        ]
        .into_iter()
        .chain(proposal.momentum)
        .chain(proposal.velocity)
        {
            print!(" {value}");
        }
        println!();
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_invalid_owner_input() {
        let owner = Owner::new(0.25, 1e30, 0).unwrap();
        for row in ["0 1 2", "0 1 2 3 4 5 6 7 8 9", "0 1 0 3 0 5 6 NaN 8 9"] {
            assert!(owner.propose(row).is_err());
        }
    }

    #[test]
    fn birth_keeps_magnetic_energy() {
        let owner = Owner::new(0.25, 1e27, 0).unwrap();
        let volume = 1e35 / (10. * owner.closure.threshold()) / 0.25_f64.powi(3);
        let state = format!("3 1e35 6e34 8e44 1e32 {volume} 1e39 0 0 8e43");
        let p = owner.propose(&state).unwrap();
        let star = p.source.star.unwrap();
        assert!((p.velocity[0] - 4e4).abs() < 1e-10);
        assert!((p.momentum[0] + star.mass * 1e4 - 1e39).abs() < 1e27);
        let field = |e: f64, heat: f64, m: f64| e - 0.0625 * heat - 0.5 * m * 1e8;
        let after = field(p.energy, p.source.cell.thermal, p.source.cell.gas);
        assert!((after - field(8e43, 8e44, 1e35)).abs() < 1e33);
    }
}
