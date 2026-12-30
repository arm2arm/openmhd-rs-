//! Frame zero, and in `moved` a few steps of the gas without a magnetic field.
use super::{GradedError, MAX_ATMOSPHERE, columns_then_fill, fill_with, volume_envelope};
use crate::{
    gas::{Conserved, Gas, Motion},
    magnetic::{
        Potential, Toroidal,
        carried::Carried,
        resolution::{
            Choice, compare, compare_with, locations,
            support::{Support, survey},
        },
        tesla,
    },
    models::{Counts, Galaxy, assemble_with, layered_barred_disc},
    system::{Body, Finest, Settings, Stars, System, wind::Wind},
    vector::{Vec3, dot},
    voronoi::{Domain, WALL},
};
use sha2::{Digest, Sha256};

const SEED: [u8; 32] = *b"openmhd-rs galaxy 24 December 26";
const DISC: usize = 2_181_464;
const TOTAL: usize = DISC + 403_775;
const BODIES: usize = 1_275_000;
const CENTRED_BODIES: &str = "8d52ab3d96039b1982f536bf87d4eeedcc348fdbbc6b13b0c7c10cf336251867";
const PLACED_BODIES: &str = "dd994e2e691df5f43c1553c71726c80355e0b361838e4f232a9f4771dc72e34f";
const CENTRED_GAS: &str = "5e9a8dcef111a2ec266bf0e64b4317a837472c71d153d11844f4cf50377efdfd";
const ATMOSPHERE: &str = "183fd8efadcd860228713e217ee22bdb84e451bb5f3a642e15fb327bc993d6b3";

/// How the surroundings of the same gas disc are filled.
#[derive(Clone, Copy, PartialEq)]
enum Around {
    /// The rejected start. The random fill begins at the surface of the gas.
    Volume,
    /// The gas columns go on through the atmosphere until their cells are cubic.
    Columns,
}

fn values(hash: &mut Sha256, data: impl IntoIterator<Item = f64>) {
    for x in data {
        hash.update(x.to_le_bytes());
    }
}

fn finish(hash: Sha256) -> String {
    format!("{:x}", hash.finalize())
}

fn bodies_hash(bodies: &[Body]) -> String {
    assert_eq!(bodies.len(), BODIES);
    let mut sha = Sha256::new();
    for b in bodies {
        sha.update(b.id.to_le_bytes());
        sha.update([b.kind as u8]);
        values(
            &mut sha,
            [b.mass]
                .into_iter()
                .chain(b.position)
                .chain(b.velocity)
                .chain([b.metals, b.born]),
        );
    }
    finish(sha)
}

fn cell(hash: &mut Sha256, q: Conserved) {
    values(
        hash,
        [q.mass]
            .into_iter()
            .chain(q.momentum)
            .chain([q.energy])
            .chain(q.tracers),
    );
}

fn positions(sites: &[Vec3]) -> String {
    let mut h = Sha256::new();
    for &p in sites {
        values(&mut h, p);
    }
    finish(h)
}

fn original(kinetic: bool) -> (Settings, Stars) {
    let (expected, wind) = if kinetic {
        (
            "330de79cdb9d975397e8a4833d0c9b526176bbf1d5cd1d0e6b60f62af72a8de4",
            Some(Wind::new(0.25, 2.).unwrap()),
        )
    } else {
        (
            "f5dd7f742abca5a2f339a8bab38c66b38607c181af13e93f94365c4eb9ec689a",
            None,
        )
    };
    let mass = 0.5 / 100_000.;
    let stars = || Stars::with_wind(SEED, mass, wind).unwrap();
    let data = std::fs::read("frames/restart.bin").unwrap();
    assert_eq!(format!("{:x}", Sha256::digest(&data)), expected);
    let old = System::from_bytes(&data, Some(stars())).unwrap();
    assert_eq!(old.to_bytes(), data);
    assert_eq!(old.gas.len(), 227_521);
    assert_eq!(old.settings.cell_mass, mass);
    assert_eq!(old.time, 0.);
    assert_eq!(old.steps, 0);
    assert_eq!(bodies_hash(old.bodies()), PLACED_BODIES);
    println!("original_sha256 {expected}");
    (old.settings, stars())
}

fn build(kinetic: bool, around: Around) -> System {
    let (settings, stars) = original(kinetic);
    let counts = Counts {
        halo: 750_000,
        bulge: 125_000,
        disk: 400_000,
        gas: 100_000,
    };
    let mut matter = Galaxy::barred().sample(counts, 2);
    layered_barred_disc(&mut matter).unwrap();
    assert_eq!(matter.gas.len(), DISC);
    assert_eq!(matter.metals, 0.01);
    assert_eq!(bodies_hash(&matter.bodies), CENTRED_BODIES);
    let (mut raw, mut placed, mut conserved) = (Sha256::new(), Sha256::new(), Sha256::new());
    for &(p, v, m, u) in &matter.gas {
        values(&mut raw, p.into_iter().chain(v).chain([m, u]));
        values(&mut placed, p.map(|x| x + 250.));
        cell(
            &mut conserved,
            Conserved {
                mass: m,
                momentum: v.map(|x| x * m),
                energy: m * (u + 0.5 * dot(v, v)),
                tracers: [m * 0.01, 0., 0., 0.],
            },
        );
    }
    assert_eq!(finish(raw), CENTRED_GAS);
    println!("centred_bodies_sha256 {CENTRED_BODIES}\ncentred_gas_sha256 {CENTRED_GAS}");
    matter.around.clear();
    let mut on_columns = DISC;
    let (mut gas, bodies) =
        assemble_with::<GradedError>(vec![matter], 500., 1e-9, 2.1e4, |sites, extra| {
            assert!(extra.is_empty());
            assert_eq!(sites.len(), DISC);
            assert_eq!(positions(sites), finish(placed));
            if around == Around::Columns {
                on_columns = columns_then_fill(sites)?;
                println!("column_sites {on_columns}\ntotal_sites {}", sites.len());
            } else {
                let sizing = volume_envelope(sites)?;
                fill_with(sites, 500., MAX_ATMOSPHERE, sizing)?;
                assert_eq!(sites.len(), TOTAL);
                assert_eq!(positions(&sites[DISC..]), ATMOSPHERE);
            }
            println!("atmosphere_sha256 {}", positions(&sites[DISC..]));
            println!("sites_sha256 {}", positions(sites));
            Ok(())
        })
        .unwrap();
    assert_eq!(gas.domain, Domain::cube(500., false));
    assert_eq!(gas.motion, Motion::Flow);
    assert_eq!(gas.gamma, 5. / 3.);
    if around == Around::Columns {
        exposed(&gas, on_columns);
    }
    assert_eq!(bodies_hash(&bodies), PLACED_BODIES);
    let mut actual = Sha256::new();
    for &q in &gas.cells[..DISC] {
        cell(&mut actual, q);
    }
    assert_eq!(finish(actual), finish(conserved));
    println!("placed_bodies_sha256 {PLACED_BODIES}");
    gas.floor = stars.floor();
    let s = System::new(settings, Some(stars), gas, bodies).unwrap();
    assert_eq!(bodies_hash(s.bodies()), PLACED_BODIES);
    assert_eq!(s.wind_credits_j().is_some(), kinetic);
    assert_eq!(s.settings, settings);
    s
}

/// Gas cells that still touch the random fill, and the smallest cylindrical
/// radius (kpc) at which that happens.
fn exposed(gas: &Gas, on_columns: usize) {
    let mut cells = std::collections::BTreeSet::new();
    for f in &gas.mesh.faces {
        let (a, b) = (f.left.min(f.right) as usize, f.left.max(f.right) as usize);
        if f.right != WALL && a < DISC && b >= on_columns {
            cells.insert(a);
        }
    }
    let radius = |&i: &usize| (gas.sites[i][0] - 250.).hypot(gas.sites[i][1] - 250.);
    println!(
        "exposed_gas_cells {}\nexposed_from_kpc {:.6}",
        cells.len(),
        cells.iter().map(radius).fold(f64::INFINITY, f64::min)
    );
}

fn geometry(s: &System, seed: Toroidal) {
    let gas = &s.gas;
    let mesh = &gas.mesh;
    let mut smallest = vec![f64::INFINITY; gas.len()];
    let (mut max_jump, mut wall, mut transition) = (0.0_f64, 0, 0);
    for f in &mesh.faces {
        if f.right == WALL {
            wall += 1;
            continue;
        }
        let (i, j) = (f.left as usize, f.right as usize);
        let [a, b] = [i, j].map(|k| mesh.shapes[k].volume);
        smallest[i] = smallest[i].min(b);
        smallest[j] = smallest[j].min(a);
        if (i < DISC) != (j < DISC) {
            transition += 1;
            max_jump = max_jump.max((a.max(b) / a.min(b)).cbrt());
        }
    }
    assert!(wall > 0 && transition > 0 && max_jump.is_finite());
    println!(
        "wall_faces {wall}\ntransition_faces {transition}\nmax_transition_h_ratio {max_jump:.15e}"
    );
    let mut sums = [[0.; 7]; 2];
    let mut counts = [[0usize; 2]; 2];
    let (mut gas_hash, mut ids) = (Sha256::new(), Sha256::new());
    let (mut volume, mut energy, mut affected, mut contaminated) = (0., 0., 0., 0);
    assert_eq!(s.names.len(), gas.len());
    for (i, &near) in smallest.iter().enumerate() {
        let q = gas.cells[i];
        let primitive = gas.primitive(i);
        let v = mesh.shapes[i].volume;
        assert!(
            [
                near,
                v,
                q.mass,
                q.thermal(),
                primitive.density,
                primitive.pressure
            ]
            .iter()
            .all(|x| x.is_finite() && *x > 0.)
        );
        assert_eq!(s.names[i], (BODIES + i) as u64);
        ids.update(s.names[i].to_le_bytes());
        cell(&mut gas_hash, q);
        values(&mut gas_hash, [v]);
        volume += v;
        let phase = usize::from(i >= DISC);
        let [px, py, pz] = q.momentum;
        for (sum, x) in
            sums[phase]
                .iter_mut()
                .zip([q.mass, q.tracers[0], px, py, pz, q.thermal(), q.energy])
        {
            *sum += x;
        }
        let b = seed.at(gas.center(i).map(|p| p - 250.)).1;
        if phase == 1 {
            assert_eq!(q.mass, 1e-9 * v);
            assert_eq!(q.momentum, [0.; 3]);
            assert_eq!(q.energy, q.mass * 2.1e4);
            assert_eq!(q.tracers, [0.; 4]);
            contaminated += usize::from(b != [0.; 3]);
        }
        let low =
            q.mass < 0.5 * s.settings.cell_mass && v < s.settings.largest_volume && v < 4. * near;
        let high = q.mass > 2. * s.settings.cell_mass || v > 10. * near;
        counts[phase][0] += usize::from(low);
        counts[phase][1] += usize::from(high);
        let e = 0.5 * v * dot(b, b);
        energy += e;
        if low || high {
            affected += e;
        }
    }
    for (phase, name) in ["disc", "atmosphere"].into_iter().enumerate() {
        for (k, x) in ["mass", "metal", "px", "py", "pz", "heat", "energy"]
            .into_iter()
            .zip(sums[phase])
        {
            assert!(x.is_finite());
            println!("{name}_{k} {x:.15e}");
        }
        println!("{name}_merge_candidates {}", counts[phase][0]);
        println!("{name}_split_candidates {}", counts[phase][1]);
    }
    assert!(energy.is_finite() && energy > 0.);
    println!("adaptation_energy_share {:.15e}", affected / energy);
    println!(
        "gas_sha256 {}\nids_sha256 {}",
        finish(gas_hash),
        finish(ids)
    );
    let closure = (volume / 500.0_f64.powi(3) - 1.).abs();
    println!("volume_relative_error {closure:.15e}\nanalytic_ambient_nonzero {contaminated}");
    assert!(closure <= 1e-9);
}

fn initial(kinetic: bool, around: Around) -> (System, Toroidal, Vec<Potential>, f64, Vec<Support>) {
    let s = build(kinetic, around);
    let seed = Toroidal::new(9., 0.125, 0.1).unwrap();
    geometry(&s, seed);
    let (samples, stats) = seed.sample(&s).unwrap();
    let mut field = Sha256::new();
    for a in &samples {
        field.update(a.id.entity().namespace().to_le_bytes());
        field.update(a.id.entity().counter().to_le_bytes());
        values(&mut field, a.a.into_iter().chain([a.phi]));
    }
    println!("field_sha256 {}", finish(field));
    let rows = survey(&s.gas, &samples).unwrap();
    assert_eq!(rows.len(), s.gas.len());
    let mut support = Sha256::new();
    for (i, row) in rows.iter().enumerate() {
        assert_eq!(row.ambient, i >= DISC);
        support.update(s.names[i].to_le_bytes());
        support.update((row.count as u64).to_le_bytes());
    }
    println!("support_sha256 {}", finish(support));
    (s, seed, samples, stats.peak, rows)
}

#[test]
#[ignore = "locate errors on the already rejected thermal frame, without advancing it"]
fn locate() {
    let (s, seed, samples, _, rows) = initial(false, Around::Volume);
    let (counts, [peak, ratio, error]) = locations::report(&s, seed, &samples, &rows);
    assert_eq!(counts, [TOTAL, 849, 7]);
    assert!((peak - 0.1439201065608593).abs() < 1e-13);
    assert!((ratio - 1.323_998_352_905_98).abs() < 1e-12);
    assert!((error - 0.1095733776755472).abs() < 1e-13);
    assert!(s.time == 0. && s.steps == 0);
    println!("DIAGNOSTIC ONLY, FRAME STILL REJECTED");
}

fn screen(kinetic: bool, around: Around) {
    let (s, seed, samples, peak, rows) = initial(kinetic, around);
    let mut fail = false;
    for (name, part) in [("disc", &rows[..DISC]), ("atmosphere", &rows[DISC..])] {
        let mut counts: Vec<_> = part.iter().map(|r| r.count).collect();
        counts.sort_unstable();
        let n = counts.len();
        println!(
            "{name}_cells {n}\n{name}_min {}\n{name}_max {}",
            counts[0],
            counts[n - 1]
        );
        println!(
            "{name}_median {}",
            (counts[n / 2] + counts[(n - 1) / 2]) as f64 / 2.
        );
        let over = counts.iter().filter(|&&c| c > 256).count();
        println!("{name}_over {over}");
        fail |= over > 0;
    }
    for (name, count) in [
        (
            "singular_gradient",
            rows.iter().filter(|r| r.singular).count(),
        ),
        ("opposite", rows.iter().filter(|r| r.opposite).count()),
        (
            "diameter_failed",
            rows.iter().filter(|r| r.reach_h > 8.).count(),
        ),
        (
            "diameter_unresolved",
            rows.iter()
                .filter(|r| r.reach_h > 4. && r.reach_h <= 8.)
                .count(),
        ),
    ] {
        println!("{name} {count}");
        fail |= count != 0;
    }
    let result = compare(&s, seed, &samples).unwrap();
    println!("failed_fits {}", result.failures.values().sum::<usize>());
    for (label, count) in &result.failures {
        println!("REJECT {label} {count}");
    }
    let (a, b) = (&result.analytic, &result.reconstructed);
    println!(
        "ring_cells {}\nmedian_width_h {:.15e}",
        result.ring_cells, result.widths
    );
    for (label, d) in [("analytic", a), ("fit", b)] {
        println!("{label}_peak_uG {:.15e}", d.peak * tesla() / 1e-10);
        println!("{label}_pressure_ratio {:.15e}", d.max_ratio);
        println!("{label}_ambient_ratio {:.15e}", d.ambient_ratio);
        for (i, op) in ["gradient", "face"].into_iter().enumerate() {
            println!("{label}_{op}_l1 {:.15e}", d.divergence_l1[i]);
            println!("{label}_{op}_max {:.15e}", d.divergence_max[i]);
        }
    }
    let ratio = b.energy / a.energy;
    let leakage = b.ambient_energy / a.energy;
    println!(
        "vector_l1 {:.15e}\nenergy_ratio {ratio:.15e}\nleakage {leakage:.15e}",
        result.l1
    );
    let ambient_clear =
        (DISC..s.gas.len()).all(|i| seed.at(s.gas.center(i).map(|p| p - 250.)).1 == [0.; 3]);
    assert!(s.time == 0. && s.steps == 0);
    if around == Around::Columns {
        locations::report(&s, seed, &samples, &rows);
    }
    assert!(
        !fail
            && result.failures.is_empty()
            && ambient_clear
            && (peak * tesla() / 1e-11 - 1.).abs() <= 0.01
            && (b.peak * tesla() / 1e-11 - 1.).abs() <= 0.01
            && a.max_ratio < 1.
            && b.max_ratio < 1.
            && result.l1 <= 0.1
            && (0.9..=1.1).contains(&ratio)
            && leakage < 0.01
            && b.divergence_l1.iter().all(|x| *x <= 0.1),
        "rejected frame zero"
    );
    println!("FRAME ZERO ONLY");
}

#[test]
#[ignore = "requires sealed thermal frame and layered construction preflight"]
fn thermal() {
    screen(false, Around::Volume);
}

#[test]
#[ignore = "requires sealed kinetic frame and layered construction preflight"]
fn kinetic() {
    screen(true, Around::Volume);
}

#[test]
#[ignore = "requires sealed thermal frame and reviewed column atmosphere"]
fn columns_thermal() {
    screen(false, Around::Columns);
}

#[test]
#[ignore = "requires sealed kinetic frame and reviewed column atmosphere"]
fn columns_kinetic() {
    screen(true, Around::Columns);
}

/// Put the initial potential on the present mesh and apply the limits of frame
/// zero. This asks whether the cells could still hold that field. It does not
/// follow a field in time.
fn holds_the_field(s: &mut System, seed: Toroidal) -> bool {
    holds_with(s, seed, Choice::Rings)
}

fn holds_with(s: &mut System, seed: Toroidal, choice: Choice) -> bool {
    let label = match choice {
        Choice::Rings => "FIELD",
        Choice::Wide => "FIELD-WIDE",
    };
    let (time, steps) = (s.time, s.steps);
    (s.time, s.steps) = (0., 0);
    let (samples, stats) = seed.sample(s).unwrap();
    let rows = survey(&s.gas, &samples).unwrap();
    let result = compare_with(s, seed, &samples, choice);
    (s.time, s.steps) = (time, steps);
    let over = rows.iter().filter(|r| r.count > 256).count();
    let singular = rows.iter().filter(|r| r.singular).count();
    let opposite = rows.iter().filter(|r| r.opposite).count();
    let long = rows.iter().filter(|r| r.reach_h > 4.).count();
    let c = match result {
        Ok(c) => c,
        Err(reason) => {
            println!("{label} {steps} {reason}");
            return false;
        }
    };
    let peaks = [stats.peak, c.reconstructed.peak].map(|b| b * tesla() / 1e-10);
    let ratio = c.reconstructed.energy / c.analytic.energy;
    let leakage = c.reconstructed.ambient_energy / c.analytic.energy;
    let [gradient, face] = c.reconstructed.divergence_l1;
    let failed: usize = c.failures.values().sum();
    println!(
        "{label} {steps} over {over} singular {singular} opposite {opposite} long {long} \
         failed_fits {failed} analytic_peak_uG {:.8e} peak_uG {:.8e} pressure_ratio {:.6e} \
         vector_l1 {:.6e} energy_ratio {ratio:.6e} leakage {leakage:.6e} gradient_l1 {gradient:.6e} \
         face_l1 {face:.6e} width_h {:.4} ring_cells {}",
        peaks[0], peaks[1], c.reconstructed.max_ratio, c.l1, c.widths, c.ring_cells
    );
    over + singular + opposite + long + failed == 0
        && peaks.iter().all(|b| (b / 0.1 - 1.).abs() <= 0.01)
        && c.analytic.max_ratio < 1.
        && c.reconstructed.max_ratio < 1.
        && c.l1 <= 0.1
        && (0.9..=1.1).contains(&ratio)
        && leakage < 0.01
        && gradient.max(face) <= 0.1
}

/// Eight steps of gas, gravity and stars from the accepted thermal start.
fn moved(merging: bool) {
    let mut s = build(false, Around::Columns);
    if !merging {
        s.settings.cell_mass = 0.;
    }
    let seed = Toroidal::new(9., 0.125, 0.1).unwrap();
    let before = s.totals();
    let mut good = holds_the_field(&mut s, seed);
    println!("PASS 0 {good}");
    for step in 1..=8_u32 {
        let clock = std::time::Instant::now();
        let dt = s.step(1.).unwrap();
        let seconds = clock.elapsed().as_secs_f64();
        let disc = BODIES as u64..(BODIES + DISC) as u64;
        let left = s.names.iter().filter(|name| disc.contains(name)).count();
        let holding = (0..s.gas.len())
            .filter(|&i| seed.at(s.gas.center(i).map(|p| p - 250.)).1 != [0.; 3])
            .count();
        let now = s.totals();
        println!(
            "STEP {step} time {:.9e} dt {dt:.6e} cells {} disc_left {left} in_field {holding} merged {} \
             split {} gas {:.15e} bodies {:.15e} energy {:.12e} seconds {seconds:.1}",
            s.time,
            s.gas.len(),
            s.ledger.merged,
            s.ledger.split,
            now.gas,
            now.bodies,
            now.energy()
        );
        let mass = |t: &crate::system::Totals| t.gas + t.bodies;
        assert!((mass(&now) / mass(&before) - 1.).abs() < 1e-11, "mass");
        if step.is_power_of_two() {
            let pass = holds_the_field(&mut s, seed);
            println!("PASS {step} {pass}");
            good &= pass;
        }
    }
    assert!(good, "the moved mesh cannot hold the initial field");
}

#[test]
#[ignore = "advances the accepted thermal start for eight steps on REANA"]
fn moved_with_merging() {
    moved(true);
}

#[test]
#[ignore = "advances the accepted thermal start for eight steps on REANA"]
fn moved_without_merging() {
    moved(false);
}

/// Where the field is lost without merging. Takes the same steps as
/// `moved_without_merging` and saves the cells near the field. It has no limit.
fn trace(motion: Motion) {
    let mut s = build(false, Around::Columns);
    s.gas.motion = motion;
    s.settings.cell_mass = 0.;
    let seed = Toroidal::new(9., 0.125, 0.1).unwrap();
    for step in 0..=8_u32 {
        if step > 0 {
            s.step(1.).unwrap();
        }
        if motion == Motion::Columns {
            let columns = s.gas.columns();
            let mut sizes = vec![0_usize; columns.axes.len()];
            for &column in columns
                .of
                .iter()
                .filter(|&&c| c != crate::gas::Columns::NONE)
            {
                sizes[column as usize] += 1;
            }
            sizes.sort_unstable();
            println!(
                "COLUMNS {step} count {} cells {} median {} largest {}",
                sizes.len(),
                sizes.iter().sum::<usize>(),
                sizes[sizes.len() / 2],
                sizes[sizes.len() - 1]
            );
        }
        let pass = holds_the_field(&mut s, seed);
        println!("PASS {step} {pass}");
        let (time, steps) = (s.time, s.steps);
        (s.time, s.steps) = (0., 0);
        let (samples, _) = seed.sample(&s).unwrap();
        (s.time, s.steps) = (time, steps);
        let rows = survey(&s.gas, &samples).unwrap();
        let table = locations::table(&s, seed, &samples, &rows, |_, [x, y, z]| {
            x.hypot(y) < 9.5 && z.abs() < 0.25
        });
        println!(
            "TABLE {step} time {time:.9e} cells {} sha256 {:x}",
            table.len() / (4 * locations::COLUMNS),
            Sha256::digest(&table)
        );
        std::fs::write(format!("frames/cells-{step}.bin"), table).unwrap();
    }
}

#[test]
#[ignore = "saves the cells of the moved mesh without merging on REANA"]
fn moved_where() {
    trace(Motion::Flow);
}

/// The same steps, but flat cells are steered as layers.
#[test]
#[ignore = "saves the cells of the moved mesh with layered steering"]
fn moved_layered() {
    trace(Motion::Layered);
}

/// The same steps, but whole stacks of flat cells move sideways together.
#[test]
#[ignore = "saves the cells of the moved mesh with columns that move together"]
fn moved_columns() {
    trace(Motion::Columns);
}

/// A motion until 3 Myr, or until the field is lost with the wide choice of cells for
/// the fit. The limits are applied at every fourth step, for both choices, and have to
/// hold with the wide one until 1.2 Myr.
fn longer(motion: Motion) {
    const MYR: f64 = 1. / 977.792;
    let mut s = build(false, Around::Columns);
    s.gas.motion = motion;
    s.settings.cell_mass = 0.;
    let seed = Toroidal::new(9., 0.125, 0.1).unwrap();
    let before = s.totals();
    let mut held = 0.;
    loop {
        let now = s.totals();
        let change = (now.gas + now.bodies) / (before.gas + before.bodies) - 1.;
        println!(
            "TIME {} myr {:.4} cells {} mass_change {change:.2e}",
            s.steps,
            s.time / MYR,
            s.gas.len()
        );
        assert!(change.abs() < 1e-11, "mass");
        let rings = holds_the_field(&mut s, seed);
        println!("RINGS {} {rings}", s.steps);
        let pass = holds_with(&mut s, seed, Choice::Wide);
        println!("WIDE {} {pass}", s.steps);
        if pass {
            held = s.time;
        }
        if !pass || held >= 3. * MYR {
            break;
        }
        for _ in 0..4 {
            s.step(1.).unwrap();
        }
    }
    println!("HELD {:.4}", held / MYR);
    let (samples, _) = {
        (s.time, s.steps) = (0., 0);
        seed.sample(&s).unwrap()
    };
    let rows = survey(&s.gas, &samples).unwrap();
    let table = locations::table(&s, seed, &samples, &rows, |_, [x, y, z]| {
        x.hypot(y) < 9.5 && z.abs() < 0.25
    });
    std::fs::write("frames/cells-last.bin", table).unwrap();
    assert!(held >= 1.2 * MYR, "the field is lost too early");
}

#[test]
#[ignore = "takes up to two hours on 24 threads"]
fn longer_columns() {
    longer(Motion::Columns);
}

#[test]
#[ignore = "takes up to two hours on 24 threads"]
fn longer_layered() {
    longer(Motion::Layered);
}

#[test]
#[ignore = "takes up to two hours on 24 threads"]
fn longer_present() {
    longer(Motion::Flow);
}

#[test]
#[ignore = "takes up to two hours on 24 threads"]
fn longer_unsteered() {
    longer(Motion::Drift);
}

/// The same steps, but the sites only follow the gas and nothing steers them.
#[test]
#[ignore = "saves the cells of the moved mesh without steering"]
fn moved_unsteered() {
    trace(Motion::Drift);
}

/// Half of the gas within the ring lies closer to the plane than this, pc.
fn half_height(s: &System, ring: std::ops::Range<f64>) -> f64 {
    let mut rows: Vec<_> = (0..s.gas.len())
        .map(|i| (s.gas.center(i).map(|x| x - 250.), s.gas.cells[i].mass))
        .filter(|([x, y, z], _)| ring.contains(&x.hypot(*y)) && z.abs() < 1.5)
        .map(|([_, _, z], mass)| (1e3 * z.abs(), mass))
        .collect();
    rows.sort_by(|a, b| a.0.total_cmp(&b.0));
    let half = 0.5 * rows.iter().map(|row| row.1).sum::<f64>();
    let mut sum = 0.;
    for (height, mass) in rows {
        sum += mass;
        if sum >= half {
            return height;
        }
    }
    f64::NAN
}

/// Mean place of the gas disc from the middle of the box, and its velocity.
fn drift(s: &System) -> (Vec3, Vec3) {
    let (mut mass, mut place, mut speed) = (0., [0.; 3], [0.; 3]);
    for (i, q) in s.gas.cells.iter().enumerate() {
        let x = s.gas.center(i).map(|x| x - 250.);
        if x[0].hypot(x[1]) < 9. && x[2].abs() < 1.5 {
            mass += q.mass;
            place = std::array::from_fn(|k| place[k] + q.mass * x[k]);
            speed = std::array::from_fn(|k| speed[k] + q.momentum[k]);
        }
    }
    (place.map(|x| x / mass), speed.map(|x| x / mass))
}

/// The settled disc of a finished run, with small cells where the field will be.
/// OPENMHD_CELL_PC is the largest size of a cell there, the cube root of its volume.
fn settled(kinetic: bool, digest: &str) {
    const MYR: f64 = 1. / 977.792;
    let size: f64 = std::env::var("OPENMHD_CELL_PC").unwrap().parse().unwrap();
    let data = std::fs::read("settled.bin").unwrap();
    assert_eq!(format!("{:x}", Sha256::digest(&data)), digest);
    let wind = kinetic.then(|| Wind::new(0.25, 2.).unwrap());
    let read = |data: &[u8]| {
        let stars = Stars::with_wind(SEED, 0.5 / 100_000., wind).unwrap();
        System::from_bytes(data, Some(stars)).unwrap()
    };
    let save = |s: &System, name: &str| {
        std::fs::write("new.bin", s.to_bytes()).unwrap();
        std::fs::rename("new.bin", name).unwrap();
    };
    let mut s = read(&data);
    let start = s.time;
    println!("START myr {:.3} cells {}", start / MYR, s.gas.len());
    let (place, speed) = drift(&s);
    println!("DRIFT pc {:?} km/s {speed:?}", place.map(|x| 1e3 * x));
    s.displace(place.map(|x| -x), speed.map(|x| -x)).unwrap();
    let (place, speed) = drift(&s);
    println!("LEFT pc {:?} km/s {speed:?}", place.map(|x| 1e3 * x));
    let finest = Finest {
        radius: 9.,
        height: 0.6,
        volume: (1e-3 * size).powi(3),
        growth: 0.25,
    };
    s.finest = Some(finest);
    let before = s.totals();
    let seed = Toroidal::new(9., 0.6, 0.1).unwrap();
    let clock = std::time::Instant::now();
    let report = |round: usize, s: &System| {
        if round % 5 == 0 {
            let seconds = clock.elapsed().as_secs_f64();
            println!("ROUND {round} cells {} seconds {seconds:.0}", s.gas.len());
        }
    };
    if let Ok(data) = std::fs::read("state.bin").or_else(|_| std::fs::read("refined.bin")) {
        println!("CONTINUES sha256 {:x}", Sha256::digest(&data));
        s = read(&data);
        // The first runs saved their states without the region.
        assert!(s.finest.is_none_or(|saved| saved == finest));
        s.finest = Some(finest);
    } else {
        let rounds = s.refine(report).unwrap();
        println!(
            "REFINED rounds {rounds} seconds {:.0} split {} merged {}",
            clock.elapsed().as_secs_f64(),
            s.ledger.split,
            s.ledger.merged
        );
        save(&s, "refined.bin");
    }
    loop {
        let now = s.totals();
        let change = (now.gas + now.bodies) / (before.gas + before.bodies) - 1.;
        let sizes: Vec<f64> = (0..s.gas.len())
            .filter(|&i| seed.at(s.gas.center(i).map(|x| x - 250.)).1 != [0.; 3])
            .map(|i| 1e3 * s.gas.mesh.shapes[i].volume.cbrt())
            .collect();
        println!(
            "TIME {} myr {:.4} cells {} in_field {} mean_pc {:.2} largest_pc {:.2} split {} merged {} \
             half_height {:.1} {:.1} {:.1} mass_change {change:.2e}",
            s.steps,
            (s.time - start) / MYR,
            s.gas.len(),
            sizes.len(),
            sizes.iter().sum::<f64>() / sizes.len() as f64,
            sizes.iter().fold(0., |a: f64, b| a.max(*b)),
            s.ledger.split,
            s.ledger.merged,
            half_height(&s, 0. ..2.),
            half_height(&s, 2. ..5.),
            half_height(&s, 5. ..9.),
        );
        let widest = (0..s.gas.len())
            .filter(|&i| seed.at(s.gas.center(i).map(|x| x - 250.)).1 != [0.; 3])
            .max_by(|&i, &j| {
                let volume = |i: usize| s.gas.mesh.shapes[i].volume;
                volume(i).total_cmp(&volume(j))
            })
            .unwrap();
        let [x, y, z] = s.gas.center(widest).map(|x| x - 250.);
        println!("WIDEST r_kpc {:.3} z_kpc {z:.3}", x.hypot(y));
        assert!(change.abs() < 1e-11, "mass");
        let pass = holds_the_field(&mut s, seed);
        println!("PASS {} {pass}", s.steps);
        save(&s, "state.bin");
        if s.time >= start + 5. * MYR {
            break;
        }
        for _ in 0..4 {
            // The argument is the time at which to stop.
            let before = s.time;
            let dt = s.step(start + 5. * MYR).unwrap();
            assert!(dt >= 0. && s.time > before || s.time == start + 5. * MYR);
        }
    }
}

#[test]
#[ignore = "refines the thermal galaxy at 100 Myr and follows it for 5 Myr"]
fn settled_thermal() {
    settled(
        false,
        "8419c9e921dfdec5af61436a13e4f904923886669f85da17206819e182281ed4",
    );
}

#[test]
#[ignore = "refines the kinetic galaxy at 100 Myr and follows it for 5 Myr"]
fn settled_kinetic() {
    settled(
        true,
        "c6f5410bd4e15d6b56964d10b65aa625f50ec2fc939850b1a2935af02d4d328b",
    );
}

/// Continues a saved state of `settled` twice for eight steps, once without a stop and
/// once from a file written after four steps. Both have to end in the same bytes.
/// OPENMHD_STATES is the file.
#[test]
#[ignore = "takes twelve steps of a refined galaxy on the cluster"]
fn settled_restart() {
    let size: f64 = std::env::var("OPENMHD_CELL_PC").unwrap().parse().unwrap();
    let name = std::env::var("OPENMHD_STATES").unwrap();
    let wind = name
        .contains("kinetic")
        .then(|| Wind::new(0.25, 2.).unwrap());
    let read = |data: &[u8]| {
        let stars = Stars::with_wind(SEED, 0.5 / 100_000., wind).unwrap();
        System::from_bytes(data, Some(stars)).unwrap()
    };
    let four = |s: &mut System| {
        let clock = std::time::Instant::now();
        (0..4).for_each(|_| assert!(s.step(1.).unwrap() > 0.));
        let bytes = s.to_bytes();
        println!(
            "STEP {} time {:.12e} cells {} split {} merged {} version {} sha256 {:x} seconds {:.0}",
            s.steps,
            s.time,
            s.gas.len(),
            s.ledger.split,
            s.ledger.merged,
            String::from_utf8_lossy(&bytes[..8]),
            Sha256::digest(&bytes),
            clock.elapsed().as_secs_f64()
        );
        bytes
    };
    let mut s = read(&std::fs::read(&name).unwrap());
    s.finest = Some(Finest {
        radius: 9.,
        height: 0.6,
        volume: (1e-3 * size).powi(3),
        growth: 0.25,
    });
    let split = s.ledger.split;
    let middle = four(&mut s);
    let last = four(&mut s);
    assert!(s.ledger.split > split);
    drop(s);
    assert!(four(&mut read(&middle)) == last, "the restart differs");
    println!("SAME");
}

/// What the field does to the gas in [`carried`].
#[derive(Clone, Copy, PartialEq)]
enum Acts {
    Not,
    Pushes,
    /// Pushes, and what it loses becomes heat.
    Warms,
    /// The same with damping between cells.
    Damped,
}

/// The refined galaxy of `settled` carries the field for 5 Myr without feeling it.
///
/// Reads refined.bin of a finished run of `settled`, and its last state as last.bin.
/// Goes on from state.bin and field.bin if they are here. The limits are those of
/// `benchmarks/galaxy/stellar-winds/magnetic/CARRIED.md`, and with `acts` those of `FORCE.md`,
/// `HEAT.md` and `DAMPING.md` there. Then its last state is compared with last.bin.
fn carried(kinetic: bool, acts: Acts) {
    let (force, heat) = (
        acts != Acts::Not,
        acts == Acts::Warms || acts == Acts::Damped,
    );
    const MYR: f64 = 1. / 977.792;
    let size: f64 = std::env::var("OPENMHD_CELL_PC").unwrap().parse().unwrap();
    let wind = kinetic.then(|| Wind::new(0.25, 2.).unwrap());
    let read = |data: &[u8]| {
        let stars = Stars::with_wind(SEED, 0.5 / 100_000., wind).unwrap();
        System::from_bytes(data, Some(stars)).unwrap()
    };
    let first = std::fs::read("refined.bin").unwrap();
    println!("REFINED sha256 {:x}", Sha256::digest(&first));
    let mut s = read(&first);
    let start = s.time;
    let mass = |s: &System| s.totals().gas + s.totals().bodies;
    let before = mass(&s);
    let seed = Toroidal::new(9., 0.6, 0.1).unwrap();
    if let (Ok(state), Ok(field)) = (std::fs::read("state.bin"), std::fs::read("field.bin")) {
        println!("CONTINUES sha256 {:x}", Sha256::digest(&state));
        s = read(&state);
        s.carried = Some(Carried::from_bytes(&field, &state).unwrap());
    } else {
        let potential = |x: Vec3| seed.at(x.map(|x| x - 250.)).0;
        let mut field = Carried::new(&s.gas, potential);
        field.force = force;
        match acts {
            Acts::Warms => field = field.warming(&s.gas).unwrap(),
            Acts::Damped => field = field.damped(&s.gas).unwrap(),
            _ => {}
        }
        s.carried = Some(field);
    }
    let field = s.carried.as_ref().unwrap();
    assert_eq!((field.force, field.heat.is_some()), (force, heat));
    assert_eq!(field.damped, acts == Acts::Damped);
    s.finest = Some(Finest {
        radius: 9.,
        height: 0.6,
        volume: (1e-3 * size).powi(3),
        growth: 0.25,
    });
    let clock = std::time::Instant::now();
    let mut good = true;
    loop {
        let field = s.carried.as_ref().unwrap();
        let sum = field.summary(&s.gas, [250.; 3]);
        let (b, _) = field.field(&s.gas);
        // Magnetic energy more than 0.6, 1 and 2 kpc from the plane, and beyond 9 kpc.
        let part = |far: &dyn Fn(Vec3) -> bool| {
            let cells = (0..b.len()).filter(|&i| far(s.gas.center(i).map(|x| x - 250.)));
            let all = cells.map(|i| 0.5 * s.gas.mesh.shapes[i].volume * dot(b[i], b[i]));
            all.sum::<f64>() / sum.energy
        };
        let high = [0.6, 1., 2.].map(|z| part(&|x| x[2].abs() > z));
        let wide = part(&|x| x[0].hypot(x[1]) > 9.);
        let change = mass(&s) / before - 1.;
        println!(
            "CARRIED {} myr {:.4} cells {} with_field {} energy_J {:.8e} toroidal {:.6} peak_uG {:.6e} \
             ratio {:.4e} strong {:.4e} gradient_l1 {:.4e} face_l1 {:.4e} failed {} linear {} \
             high {:.4e} {:.4e} {:.4e} wide {wide:.4e} mass_change {change:.2e} seconds {:.0}",
            s.steps,
            (s.time - start) / MYR,
            s.gas.len(),
            sum.cells,
            sum.energy * crate::system::ENERGY,
            sum.toroidal / sum.energy,
            sum.peak * tesla() / 1e-10,
            sum.ratio,
            sum.strong / sum.energy,
            sum.divergence[0],
            sum.divergence[1],
            sum.failed,
            field.linear,
            high[0],
            high[1],
            high[2],
            clock.elapsed().as_secs_f64()
        );
        let pass = sum.failed == 0
            && sum.divergence.iter().all(|d| *d <= 0.1)
            && sum.strong <= 0.01 * sum.energy
            && change.abs() < 1e-11;
        println!("PASS {} {pass}", s.steps);
        good &= pass;
        if force {
            println!(
                "WORK {} {:.8e}",
                s.steps,
                field.work * crate::system::ENERGY
            );
        }
        if force {
            println!("GROWTH {} {:.4e}", s.steps, field.growth);
        }
        if let Some(heat) = &field.heat {
            // The part that waits belongs to cells that split or merged after the last step.
            let waiting = heat.energy.iter().sum::<f64>() - sum.energy;
            let [given, taken, waiting] =
                [heat.given, heat.taken, waiting].map(|x| x * crate::system::ENERGY);
            println!("HEAT {} {given:.8e} {taken:.8e} {waiting:.8e}", s.steps);
        }
        let state = s.to_bytes();
        for (name, bytes) in [("field", field.to_bytes(&state)), ("state", state)] {
            std::fs::write(format!("{name}.new"), bytes).unwrap();
        }
        std::fs::rename("field.new", "field.bin").unwrap();
        std::fs::rename("state.new", "state.bin").unwrap();
        // Beyond this the gas would feel the field.
        if s.time >= start + 5. * MYR || sum.strong > 0.01 * sum.energy {
            break;
        }
        // As `settled`, which finishes its last four steps with length zero.
        for _ in 0..4 {
            s.step(start + 5. * MYR).unwrap();
        }
    }
    // The gas has to end as in the run without a field: all but the version, the region
    // of small cells, which the older files lack, and the checksum.
    let (new, old) = (s.to_bytes(), std::fs::read("last.bin").unwrap());
    if force {
        layer("with", &s);
        layer("without", &read(&old));
        assert!(good);
        return;
    }
    let end = new.len() - 64;
    let same = old.len() == new.len() - 32 && new[8..end] == old[8..end];
    println!("GAS same {same} sha256 {:x}", Sha256::digest(&new));
    assert!(good && same);
}

/// Sums over the gas in the region of the field.
fn layer(name: &str, s: &System) {
    let mut sum = [0.; 7];
    for (i, q) in s.gas.cells.iter().enumerate() {
        let x = s.gas.center(i).map(|x| x - 250.);
        let r = x[0].hypot(x[1]);
        if r > 9. || x[2].abs() > 1. {
            continue;
        }
        let v = q.velocity();
        let out = (x[0] * v[0] + x[1] * v[1]) / r;
        let around = (x[0] * v[1] - x[1] * v[0]) / r;
        let parts = [1., x[2].abs(), out * out, around, v[2] * v[2]];
        for (sum, part) in sum.iter_mut().zip(parts) {
            *sum += q.mass * part;
        }
        sum[5] += q.thermal();
        sum[6] += q.energy - q.thermal();
    }
    let mass = sum[0];
    println!(
        "LAYER {name} cells {} gas {mass:.8e} height_kpc {:.6e} radial_rms {:.6e} around {:.8e} \
         vertical_rms {:.6e} thermal_J {:.8e} kinetic_J {:.8e} bodies {:.8e}",
        s.gas.len(),
        sum[1] / mass,
        (sum[2] / mass).sqrt(),
        sum[3] / mass,
        (sum[4] / mass).sqrt(),
        sum[5] * crate::system::ENERGY,
        sum[6] * crate::system::ENERGY,
        s.totals().bodies,
    );
}

#[test]
#[ignore = "carries a field in the thermal galaxy for 5 Myr"]
fn carried_thermal() {
    carried(false, Acts::Not);
}

#[test]
#[ignore = "carries a field in the kinetic galaxy for 5 Myr"]
fn carried_kinetic() {
    carried(true, Acts::Not);
}

#[test]
#[ignore = "the field pushes the gas of the thermal galaxy for 5 Myr"]
fn forced_thermal() {
    carried(false, Acts::Pushes);
}

#[test]
#[ignore = "the field pushes the gas of the kinetic galaxy for 5 Myr"]
fn forced_kinetic() {
    carried(true, Acts::Pushes);
}

#[test]
#[ignore = "the field pushes and warms the gas of the thermal galaxy for 5 Myr"]
fn warmed_thermal() {
    carried(false, Acts::Warms);
}

#[test]
#[ignore = "the field pushes and warms the gas of the kinetic galaxy for 5 Myr"]
fn warmed_kinetic() {
    carried(true, Acts::Warms);
}

#[test]
#[ignore = "the field acts on the gas of the thermal galaxy with damping for 5 Myr"]
fn damped_thermal() {
    carried(false, Acts::Damped);
}

#[test]
#[ignore = "the field acts on the gas of the kinetic galaxy with damping for 5 Myr"]
fn damped_kinetic() {
    carried(true, Acts::Damped);
}

/// Where the field is lost in the saved states of `settled`. Takes no step. Saves
/// every fifth cell near the field, and all that are too large or have too many
/// neighbours for a fit. OPENMHD_STATES lists the files.
#[test]
#[ignore = "reads saved states of the refined galaxies on the cluster"]
fn settled_where() {
    let size: f64 = std::env::var("OPENMHD_CELL_PC").unwrap().parse().unwrap();
    let limit = (1e-3 * size).powi(3);
    let seed = Toroidal::new(9., 0.6, 0.1).unwrap();
    for name in std::env::var("OPENMHD_STATES").unwrap().split(' ') {
        let data = std::fs::read(name).unwrap();
        let wind = name
            .contains("kinetic")
            .then(|| Wind::new(0.25, 2.).unwrap());
        let stars = Stars::with_wind(SEED, 0.5 / 100_000., wind).unwrap();
        let mut s = System::from_bytes(&data, Some(stars)).unwrap();
        println!(
            "STATE {name} cells {} time {:.9e} sha256 {:x}",
            s.gas.len(),
            s.time,
            Sha256::digest(&data)
        );
        (s.time, s.steps) = (0., 0);
        let (samples, _) = seed.sample(&s).unwrap();
        let rows = survey(&s.gas, &samples).unwrap();
        let table = locations::table(&s, seed, &samples, &rows, |i, [x, y, z]| {
            let large = s.gas.mesh.shapes[i].volume > limit;
            x.hypot(y) < 9.5
                && z.abs() < 0.9
                && (s.names[i] % 5 == 0 || rows[i].count > 256 || large && z.abs() < 0.6)
        });
        println!(
            "TABLE rows {} sha256 {:x}",
            table.len() / (4 * locations::COLUMNS),
            Sha256::digest(&table)
        );
        std::fs::write(format!("{}.table", name.replace('/', "-")), table).unwrap();
    }
}

/// How far the instability of the magnetic force could have grown in the last states of `carried`.
/// Takes no step. OPENMHD_STATES lists folders with state.bin and field.bin. At rest a disturbance grows
/// by at most exp(0.4 r) while sound crosses a cell, with the ratio r of magnetic to gas pressure. See
/// `benchmarks/galaxy/stellar-winds/magnetic/SHOCK.md`.
#[test]
#[ignore = "reads saved states of the galaxies on the cluster"]
fn unstable_where() {
    const MYR: f64 = 1. / 977.792;
    for name in std::env::var("OPENMHD_STATES").unwrap().split(' ') {
        let [state, field] =
            ["state", "field"].map(|f| std::fs::read(format!("{name}/{f}.bin")).unwrap());
        let wind = name
            .contains("kinetic")
            .then(|| Wind::new(0.25, 2.).unwrap());
        let stars = Stars::with_wind(SEED, 0.5 / 100_000., wind).unwrap();
        let s = System::from_bytes(&state, Some(stars)).unwrap();
        let field = Carried::from_bytes(&field, &state).unwrap();
        let (b, _) = field.field(&s.gas);
        // Ratio, crossings in 5 Myr, growth times, energy.
        let mut rows: Vec<[f64; 4]> = (0..b.len())
            .filter(|&i| b[i] != [0.; 3])
            .map(|i| {
                let volume = s.gas.mesh.shapes[i].volume;
                let ratio = 0.5 * dot(b[i], b[i]) / s.gas.primitive(i).pressure;
                let crossings = 5. * MYR * s.gas.sound(i) / volume.cbrt();
                [
                    ratio,
                    crossings,
                    0.4 * ratio * crossings,
                    0.5 * volume * dot(b[i], b[i]),
                ]
            })
            .collect();
        let whole: f64 = rows.iter().map(|x| x[3]).sum();
        let mean = |k: usize| rows.iter().map(|x| x[3] * x[k]).sum::<f64>() / whole;
        println!(
            "UNSTABLE {name} cells {} mean ratio {:.3e} crossings {:.3} growth {:.3e}",
            rows.len(),
            mean(0),
            mean(1),
            mean(2)
        );
        for least in [0.01, 0.1, 0.5, 1., 2.] {
            let far = rows.iter().filter(|x| x[2] > least);
            let (count, part) = far.fold((0, 0.), |(n, e), x| (n + 1, e + x[3]));
            println!(
                "  growth times above {least}: cells {count} energy {:.3e}",
                part / whole
            );
        }
        for (k, what) in [(0, "ratio"), (1, "crossings"), (2, "growth")] {
            rows.sort_by(|a, b| b[k].total_cmp(&a[k]));
            for row in &rows[..3] {
                println!(
                    "  most {what}: ratio {:.3e} crossings {:.2} growth times {:.3e}",
                    row[0], row[1], row[2]
                );
            }
        }
    }
}
