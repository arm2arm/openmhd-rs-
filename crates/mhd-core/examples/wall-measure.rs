//! Measure one prescribed wall request. The transport adapter supplies exact
//! binary64 bits, with no case identifier, expected branch or reference result.
use mhd_core::Primitive;
use mhd_core::wall::{
    Branch, Error, Exchange, Flux, Incident, Ledger, Limits, Owner, Patch, Probe, Stage,
    diagnostics::mirror, solve,
};
use std::io::{self, Read};
use std::str::SplitWhitespace;

struct Wire<'a>(SplitWhitespace<'a>);

impl Wire<'_> {
    fn token(&mut self) -> &str {
        self.0.next().expect("truncated request")
    }

    fn scalar(&mut self) -> f64 {
        let v = f64::from_bits(u64::from_str_radix(self.token(), 16).unwrap());
        assert!(v.is_finite());
        v
    }

    fn triple(&mut self) -> [f64; 3] {
        std::array::from_fn(|_| self.scalar())
    }

    fn owner(&mut self) -> Owner {
        let cell_id = u128::from_str_radix(self.token(), 16).unwrap();
        let epochs = std::array::from_fn(|_| self.token().parse().unwrap());
        let patch = match self.token() {
            "xm" => Patch::Xm,
            "xp" => Patch::Xp,
            "ym" => Patch::Ym,
            "yp" => Patch::Yp,
            "zm" => Patch::Zm,
            "zp" => Patch::Zp,
            _ => panic!("invalid patch"),
        };
        Owner {
            cell_id,
            epochs,
            patch,
        }
    }
}

fn patch_name(patch: Patch) -> &'static str {
    match patch {
        Patch::Xm => "xm",
        Patch::Xp => "xp",
        Patch::Ym => "ym",
        Patch::Yp => "yp",
        Patch::Zm => "zm",
        Patch::Zp => "zp",
    }
}

// This harness commits proposed exchanges to two journals only on success.
// It holds the immutable gas and tracer state used by the face solve. It
// does not advance a galaxy cell or claim rollback for a full mesh.
struct Fixture {
    expected: Owner,
    incident: Incident,
    fractions: [f64; 2],
    gas: Vec<Ledger>,
    support: Vec<Ledger>,
}

impl Fixture {
    fn snapshot(&self, phase: &str) -> io::Result<()> {
        let mut state = Vec::new();
        for owner in [self.expected, self.incident.owner] {
            state.extend(owner.cell_id.to_le_bytes());
            for e in owner.epochs {
                state.extend(e.to_le_bytes());
            }
            state.extend(patch_name(owner.patch).as_bytes());
        }
        let q = self.incident;
        for value in [q.gas.density, q.gas.pressure, q.gamma, q.mu0]
            .into_iter()
            .chain(q.gas.velocity)
            .chain(q.gas.magnetic)
            .chain(self.fractions)
            .chain(q.wall)
            .chain(q.face)
            .chain(q.origin)
            .chain([q.area, q.time, q.dt_weight])
        {
            state.extend(value.to_le_bytes());
        }
        let mut entries = Vec::new();
        for journal in [&self.gas, &self.support] {
            entries.extend((journal.len() as u64).to_le_bytes());
            for entry in journal {
                for v in entry
                    .impulse
                    .into_iter()
                    .chain(entry.torque)
                    .chain([entry.work])
                {
                    entries.extend(v.to_le_bytes());
                }
            }
        }
        std::fs::write(format!("state_{phase}"), state)?;
        std::fs::write(format!("ledgers_{phase}"), entries)
    }

    fn apply(&mut self, limits: Limits) -> Result<Exchange, Error> {
        let result = solve(self.incident, self.expected, limits)?;
        self.gas.push(result.gas);
        self.support.push(result.support);
        Ok(result)
    }
}

fn print_flux(key: &str, f: Flux) {
    println!("solution.{key}.mass {:?}", f.mass);
    println!("solution.{key}.momentum {:?}", f.momentum);
    println!("solution.{key}.energy {:?}", f.energy);
    println!("solution.{key}.cold {:?}", f.cold);
    println!("solution.{key}.metal {:?}", f.metal);
    println!("solution.{key}.induction {:?}", f.induction);
}

fn print_ledger(key: &str, entry: Ledger) {
    println!("solution.{key}.impulse {:?}", entry.impulse);
    println!("solution.{key}.torque {:?}", entry.torque);
    println!("solution.{key}.work {:?}", entry.work);
}

fn print_probe(probe: Probe) {
    println!("probe.a {:?}", probe.a);
    println!("probe.vacuum {:?}", probe.vacuum);
}

fn print_solution(s: &Exchange) {
    if let Some(probe) = s.probe {
        print_probe(probe);
    }
    let q = s.incident;
    let (branch, coordinate) = match s.branch {
        Branch::Contact => ("contact", "fixed"),
        Branch::Fan => ("fan", "t"),
        Branch::Shock => ("shock", "x"),
    };
    println!("solution.branch {branch:?}");
    println!("solution.cell_id \"{:032x}\"", q.owner.cell_id);
    println!("solution.epochs {:?}", q.owner.epochs);
    println!("solution.patch {:?}", patch_name(q.owner.patch));
    println!("solution.face {:?}", q.face);
    println!("solution.wall {:?}", q.wall);
    println!("solution.area {:?}", q.area);
    println!("solution.time {:?}", q.time);
    println!("solution.dt_weight {:?}", q.dt_weight);
    println!("solution.rho {:?}", s.star.density);
    println!("solution.p {:?}", s.star.pressure);
    println!("solution.traction {:?}", s.traction);
    println!("solution.vt {:?}", s.star.velocity);
    println!("solution.bt {:?}", s.star.magnetic);
    println!("solution.waves {:?}", s.waves);
    println!("solution.cfl {:?}", s.cfl);
    println!("solution.root.coordinate {coordinate:?}");
    println!("solution.root.point {:?}", s.root.point);
    println!("solution.root.bracket {:?}", s.root.bracket);
    println!("solution.root.pressure {:?}", s.root.pressure);
    println!(
        "solution.root.velocity_error_bound {:?}",
        s.root.velocity_error_bound
    );
    println!("solution.root.expansions {}", s.root.expansions);
    println!("solution.root.bisections {}", s.root.bisections);
    print_flux("wall_flux", s.wall_flux);
    print_flux("lab_flux", s.lab_flux);
    println!("solution.emf {:?}", s.emf);
    println!("solution.normal_emf {:?}", s.normal_emf);
    print_ledger("gas", s.gas);
    print_ledger("support", s.support);
}

fn print_rejection(error: Error) {
    let (mut expansions, mut bisections) = (0, 0);
    let (tag, stage) = match error {
        Error::GeometryEpochMismatch => ("WallGeometryEpochMismatch", "identity"),
        Error::StateEpochMismatch => ("WallStateEpochMismatch", "identity"),
        Error::TimeEpochMismatch => ("WallTimeEpochMismatch", "identity"),
        Error::PatchMismatch => ("WallPatchMismatch", "identity"),
        Error::UnsupportedEos => ("WallUnsupportedEOS", "profile"),
        Error::UnitMismatch => ("WallUnitMismatch", "profile"),
        Error::NonpositiveDensity => ("WallNonpositiveDensity", "incident"),
        Error::NonpositivePressure => ("WallNonpositivePressure", "incident"),
        Error::NormalField => ("WallNormalField", "incident"),
        Error::VacuumEncounter(p) => {
            print_probe(p);
            ("WallVacuumEncounter", "vacuum-sign")
        }
        Error::VacuumThresholdUnresolved(p) => {
            print_probe(p);
            ("WallVacuumThresholdUnresolved", "vacuum-sign")
        }
        Error::PressureUnresolved {
            stage,
            expansions: e,
            bisections: k,
        } => {
            expansions = e;
            bisections = k;
            (
                "WallPressureUnresolved",
                match stage {
                    Stage::Incident => "incident",
                    Stage::ShockBracket => "shock-bracket",
                    Stage::ShockBisection => "shock-bisection",
                    Stage::FanBisection => "fan-bisection",
                },
            )
        }
        other => panic!("unregistered rejection {other:?}"),
    };
    println!("rejection.reason {tag:?}");
    println!("rejection.stage {stage:?}");
    println!("rejection.expansions {expansions}");
    println!("rejection.bisections {bisections}");
}

fn main() -> io::Result<()> {
    let mut raw = String::new();
    io::stdin().read_to_string(&mut raw)?;
    let mut input = Wire(raw.split_whitespace());
    assert_eq!(input.token(), "perpendicular-half-riemann-gamma53-v1");
    let expected = input.owner();
    let owner = input.owner();
    let normal = input.triple();
    assert_eq!(normal, expected.patch.outward());
    let incident = Incident {
        owner,
        gas: Primitive {
            density: input.scalar(),
            pressure: input.scalar(),
            velocity: input.triple(),
            magnetic: input.triple(),
        },
        gamma: input.scalar(),
        mu0: input.scalar(),
        wall: input.triple(),
        face: input.triple(),
        origin: input.triple(),
        area: input.scalar(),
        time: input.scalar(),
        dt_weight: input.scalar() * input.scalar(),
    };
    let fractions = [input.scalar(), input.scalar()];
    let limits = Limits {
        expansions: input.token().parse().unwrap(),
        bisections: input.token().parse().unwrap(),
    };
    assert!(input.0.next().is_none());
    let mut fixture = Fixture {
        expected,
        incident,
        fractions,
        gas: Vec::new(),
        support: Vec::new(),
    };
    fixture.snapshot("before")?;
    let result = fixture.apply(limits);
    fixture.snapshot("after")?;
    if matches!(
        result,
        Ok(_) | Err(Error::VacuumThresholdUnresolved(_) | Error::VacuumEncounter(_))
    ) {
        let diag = mirror(incident).expect("missing mirror states");
        println!("raw.hll_traction {:?}", diag.hll_traction);
        println!("raw.hlld_traction {:?}", diag.hlld_traction);
        println!("raw.hlld_fallback {}", diag.hlld_fallback);
        println!("raw.hll_p {:?}", diag.hll_p);
        println!("raw.hlld_p {:?}", diag.hlld_p);
        println!("raw.signal_p {:?}", diag.signal_p);
        println!("states.hll {:?}", diag.hll);
        println!("states.hlld {:?}", diag.hlld);
        println!("states.signal {:?}", diag.signal);
    }
    match result {
        Ok(s) => print_solution(&s),
        Err(e) => print_rejection(e),
    }
    Ok(())
}
