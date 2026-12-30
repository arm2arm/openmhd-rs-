//! Change only the selected magnetic jumps on archived Local inputs.
//! See benchmarks/m2/inclined-tube/recovery/face-zones/PROTOCOL.md.
use super::*;
mod rim;

const START: f64 = 11. / 1024.;

#[derive(Clone, Copy)]
enum Mask {
    Core,
    Rim,
    Exterior,
    Outer,
}

impl Mask {
    fn contains(self, region: usize) -> bool {
        match self {
            Self::Core => region < 2,
            Self::Rim => region == 2,
            Self::Exterior => region == 3,
            Self::Outer => region >= 2,
        }
    }
}

type Row = [f64; 8];

/// Build the expected mixed flux from both controls before looking at
/// the intervention. Check the full eight-component row at both stages.
pub(super) struct FaceCheck<'a> {
    restore: &'a [bool],
    expected: [Vec<Row>; 2],
}

impl<'a> FaceCheck<'a> {
    pub(super) fn new(restore: &'a [bool]) -> Self {
        Self {
            restore,
            expected: Default::default(),
        }
    }

    pub(super) fn observe(&mut self, name: &str, stages: [&[Row]; 2]) -> Result<()> {
        for (i, (expected, rows)) in self.expected.iter_mut().zip(stages).enumerate() {
            if rows.len() != self.restore.len() {
                return Err("shared face count".into());
            }
            match name {
                "drift" if expected.is_empty() => expected.extend_from_slice(rows),
                "local" if expected.len() == rows.len() => {
                    let mut different = [0; 2];
                    for ((a, b), &use_drift) in expected.iter_mut().zip(rows).zip(self.restore) {
                        if a.map(f64::to_bits) != b.map(f64::to_bits) {
                            different[usize::from(use_drift)] += 1;
                        }
                        if !use_drift {
                            *a = *b;
                        }
                    }
                    println!("DISTINCT {i} {} {}", different[0], different[1]);
                }
                "partial" if expected.len() == rows.len() => {
                    if expected
                        .iter()
                        .zip(rows)
                        .any(|(a, b)| a.map(f64::to_bits) != b.map(f64::to_bits))
                    {
                        return Err("selected face differs from reference".into());
                    }
                }
                _ => return Err("face control order".into()),
            }
        }
        Ok(())
    }
}

fn observe(sample: Sample, n: u32, step: u32, mask: Mask) -> Result<()> {
    let Sample {
        mut sim,
        gauge,
        field,
    } = sample;
    let mesh = sim.epoch.magnetic.samples().mesh();
    let mut counts = [0; 4];
    let restore: Vec<_> = (0..mesh.face_count())
        .map(|j| {
            let k = reversal::region(mesh.face_at(j).centroid, START);
            counts[k] += 1;
            mask.contains(k)
        })
        .collect();
    let selected = restore.iter().filter(|&&b| b).count();
    assert!(selected > 0 && selected < restore.len());
    println!(
        "FACES {} {} {} {} {selected}",
        counts[0], counts[1], counts[2], counts[3]
    );
    let cells: Vec<_> = sim
        .geometry()
        .cells()
        .iter()
        .map(|c| reversal::region(c.generator.position, START))
        .collect();
    let op = Symbol::new(&sim, n as usize)?;
    let dt = 1. / f64::from(64 * n);
    let [energy, axis, mean] = metrics(&field)?;
    println!(
        "STATE {n} {:.17e} {dt:.17e} {} {energy:.17e} {axis:.17e} {mean:.17e} {:.17e}",
        sim.time(),
        digest(&field),
        distance(&field, &shifted_seed(&sim, sim.time())?)
    );
    let (report, (_, h)) = sim.step_observing::<false, _>(
        dt,
        None,
        |_| {},
        |s| {
            probe(
                s,
                &gauge,
                &field,
                &op,
                Pairing::Local,
                Some(Regions {
                    cells: &cells,
                    restore: Some(&restore),
                }),
            )
        },
    )?;
    check(Mode::Trace(Part::Local), &sim, &report, &h)?;
    gas_stages(&report);
    let mut next = Vec::new();
    frame(&mut next, step + 1, &sim, &h.pair.next, &h.pair.shadow[1])?;
    println!("NEXT {:x}", Sha256::digest(&next));
    Ok(())
}

// The paired frames omit the auxiliary origin. Integrate Drift only
// to the start clock, then require identity of the complete frame
// before evaluating the first intervention.
fn native_input(n: u32, step: u32, row: &[u8]) -> Result<Sample> {
    let dt = 1. / f64::from(64 * n);
    let Sample {
        sim: nominal,
        gauge,
        field,
    } = recover(tube(n)?, step, dt, row)?;
    let position = nominal.origin.position;
    drop(nominal);
    let mut sim = tube(n)?;
    for _ in 0..step {
        let report = sim.step(dt)?;
        assert_eq!(report.face_reconstruction_fallbacks, [0, 0]);
    }
    let mut actual = Vec::new();
    frame(&mut actual, step, &sim, &gauge, &field)?;
    if actual != row || sim.time() != dt * f64::from(step) {
        return Err("unmatched native gas history".into());
    }
    println!("ORIGIN {position:?} {:?}", sim.origin.position);
    Ok(Sample { sim, gauge, field })
}

#[test]
#[ignore = "one archived native interval and shared face selection per REANA workflow"]
fn archived_faces() -> Result<()> {
    let n: u32 = std::env::var("PAIR_N")?.parse()?;
    let step: u32 = std::env::var("PAIR_STEP")?.parse()?;
    if !matches!((n, step), (16, 11) | (32, 22 | 23)) {
        return Err("unregistered frame".into());
    }
    let choice = std::env::var("FACE_ZONE")?;
    let mask = match choice.as_str() {
        "core" => Mask::Core,
        "rim" => Mask::Rim,
        "exterior" => Mask::Exterior,
        "outer" => Mask::Outer,
        _ => return Err("unregistered mask".into()),
    };
    parallel::with_threads(4, || {
        let row = std::fs::read("input.bin")?;
        println!("MASK {choice} {:x}", Sha256::digest(&row));
        let sample = native_input(n, step, &row)?;
        observe(sample, n, step, mask)
    })?
}

#[test]
fn zone_selection() {
    for k in 0..4 {
        let members = [Mask::Core, Mask::Rim, Mask::Exterior].map(|v| v.contains(k));
        assert_eq!(members.into_iter().filter(|&b| b).count(), 1);
        assert_eq!(Mask::Outer.contains(k), members[1] || members[2]);
    }
}

#[test]
fn zone_flux() -> Result<()> {
    let mut check = FaceCheck::new(&[false, true]);
    let drift = [[1.; 8], [2.; 8]];
    let local = [[3.; 8], [4.; 8]];
    check.observe("drift", [&drift, &local])?;
    check.observe("local", [&local, &drift])?;
    let left = [local[0], drift[1]];
    let right = [drift[0], local[1]];
    check.observe("partial", [&left, &right])?;
    assert!(check.observe("partial", [&drift, &right]).is_err());
    assert!(check.observe("partial", [&left, &drift]).is_err());
    Ok(())
}

#[test]
fn zone_replay() -> Result<()> {
    let sim = tube(8)?;
    let sample = Sample {
        gauge: potentials(sim.cells()),
        field: sim.field().to_vec(),
        sim,
    };
    observe(sample, 8, 0, Mask::Rim)
}

#[test]
fn zone_origin() -> Result<()> {
    let mut sim = tube(8)?;
    for _ in 0..2 {
        sim.step(1. / 512.)?;
    }
    let mut row = Vec::new();
    frame(&mut row, 2, &sim, &potentials(sim.cells()), sim.field())?;
    let sample = native_input(8, 2, &row)?;
    assert_eq!(sample.sim.origin.position, sim.origin.position);
    assert_eq!(sample.field, sim.field());
    observe(sample, 8, 2, Mask::Exterior)
}
