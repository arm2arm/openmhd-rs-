//! Upper bound on rounded face coverage for a frozen path from a Cartesian product.
use mhd_vector_pot::moving3::Result;
use moving_mesh::three_d::{
    Domain3, FaceKey3, Generator3, HalfSpaceOracle3, Image3, Vec3,
    kinetic::{
        clock::DyadicClock3,
        contact::{KineticPeriodicIndex3, topology::FaceTopologyLimits3},
        frozen_periodic_cloud3,
    },
    motion_io::{MotionCatalog, read_catalog},
    operator_mesh::CellId,
};
use std::{
    array,
    collections::BTreeMap,
    collections::BTreeSet,
    io::{self, Write},
};

const TOPOLOGY: FaceTopologyLimits3 = FaceTopologyLimits3 {
    fraction_bits: 60,
    max_minors: 120_000,
    max_root_occurrences: 100_000,
    max_basis_checks: 50_000_000,
};

struct Layer {
    start: f64,
    speed: [f64; 2],
}

impl Layer {
    fn extent(&self, elapsed: f64) -> [f64; 2] {
        self.speed.map(|w| {
            let displacement = w * elapsed;
            self.start + displacement
        })
    }
}

fn ordered_layers(
    domain: Domain3,
    sites: &[Generator3],
    velocities: &BTreeMap<CellId, Vec3>,
    duration: f64,
) -> Result<[Vec<Layer>; 3]> {
    let mut layers = array::from_fn(|_| Vec::new());
    for (axis, axis_layers) in layers.iter_mut().enumerate() {
        let mut coordinates: Vec<_> = sites
            .iter()
            .map(|site| (site.position[axis], velocities[&site.id][axis]))
            .collect();
        coordinates.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
        let start = domain.anchor[axis];
        let end = start + domain.width[axis];
        let mut previous_upper = None;
        for group in coordinates.chunk_by(|a, b| a.0 == b.0) {
            let layer = Layer {
                start: group[0].0,
                speed: group
                    .iter()
                    .fold([f64::INFINITY, f64::NEG_INFINITY], |r, &(_, w)| {
                        [r[0].min(w), r[1].max(w)]
                    }),
            };
            // Both rounds are monotone in w for nonnegative elapsed time.
            // For a fixed w the coordinate is monotone in time as well.
            let [lo, hi] = layer.extent(duration);
            let lower = lo.min(layer.start);
            let upper = hi.max(layer.start);
            if !(start..end).contains(&lower)
                || !(start..end).contains(&upper)
                || previous_upper.is_some_and(|p| p >= lower)
            {
                return Err(
                    "clock audit requires disjoint layers that never cross a periodic seam".into(),
                );
            }
            previous_upper = Some(upper);
            axis_layers.push(layer);
        }
    }
    Ok(layers)
}

fn face(out: &mut impl Write, tag: &str, tick: u32, key: FaceKey3) -> Result<()> {
    let FaceKey3::Interior { lo, hi, hi_image } = key else {
        return Err("wall in the periodic clock audit".into());
    };
    let [x, y, z] = hi_image.0;
    writeln!(
        out,
        "{tag} {tick} {} {} {x} {y} {z}",
        lo.entity(),
        hi.entity()
    )?;
    Ok(())
}

fn audit(catalog: MotionCatalog, clock: DyadicClock3) -> Result<()> {
    let domain = catalog.domain;
    let sites = &catalog.generators;
    let velocities: BTreeMap<_, _> = catalog
        .flow
        .iter()
        .map(|(&id, s)| (id, s.velocity))
        .collect();
    if sites.len() >= HalfSpaceOracle3::MAX_GENERATORS
        || !sites.iter().all(|site| site.winding == Image3::ZERO)
        || !velocities.values().flatten().all(|w| w.is_finite())
    {
        return Err("clock audit requires a small finite unwound catalog".into());
    }
    let product = HalfSpaceOracle3::try_supported_product(domain, sites)?
        .ok_or("clock audit requires a complete initial Cartesian product")?;
    let duration = clock.stage(clock.ticks())?.elapsed_arg;
    let layers = ordered_layers(domain, sites, &velocities, duration)?;
    let original = product.geometry();
    let initial: BTreeSet<_> = original.faces().iter().map(|f| f.key).collect();
    let topology = KineticPeriodicIndex3::new(domain, sites, &velocities, duration)?
        .paired_face_topology(100_000, TOPOLOGY)?;
    let target: BTreeSet<_> = topology.keys().collect();
    let extra: BTreeSet<_> = target.difference(&initial).copied().collect();

    let mut out = io::BufWriter::new(io::stdout().lock());
    writeln!(
        out,
        "m2c-midpoint-clock-audit-v1 {} {} {} {} {}",
        sites.len(),
        clock.ticks(),
        initial.len(),
        target.len(),
        extra.len()
    )?;
    for &key in &extra {
        face(&mut out, "TARGET", 0, key)?;
    }
    out.flush()?;

    let mut split = 0;
    let mut validated = 0;
    let mut found = BTreeSet::new();
    for tick in 0..=clock.ticks() {
        let elapsed = clock.stage(tick)?.elapsed_arg;
        if layers.iter().flatten().all(|layer| {
            let [lo, hi] = layer.extent(elapsed);
            lo == hi
        }) {
            // The product and axis ordering are unchanged. Only the original
            // lifted face keys are possible at this tick.
            continue;
        }
        split += 1;
        let cloud = frozen_periodic_cloud3(original, &velocities, elapsed)?;
        // This is the same all-pairs supported geometry required by the
        // physical stage for a non-product cloud below the indexed cutoff.
        match HalfSpaceOracle3::build_supported_periodic(domain, &cloud) {
            Ok(support) => {
                validated += 1;
                let faces = support.geometry().faces();
                writeln!(out, "VALID {tick} {}", faces.len())?;
                for key in faces
                    .iter()
                    .map(|f| f.key)
                    .filter(|key| extra.contains(key))
                {
                    found.insert(key);
                    face(&mut out, "PRESENT", tick, key)?;
                }
            }
            Err(error) => writeln!(out, "REJECTED {tick} {error:?}")?,
        }
        out.flush()?;
    }
    for &key in extra.difference(&found) {
        face(&mut out, "MISSING", 0, key)?;
    }
    // Found keys are only candidates. This audit does not establish strict
    // clock membership of each continuous component or a physical stage pass.
    writeln!(
        out,
        "SUMMARY {split} {validated} {} {}",
        found.len(),
        extra.len() - found.len()
    )?;
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [input, start, duration, threads] = args.as_slice() else {
        return Err(
            "usage: m2c-midpoint-clock-audit CATALOG START_HEX DURATION_HEX THREADS".into(),
        );
    };
    let word = |arg: &str| -> Result<_> {
        if arg.len() != 16 || !arg.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err("expected a 16-digit binary64 word".into());
        }
        Ok(f64::from_bits(u64::from_str_radix(arg, 16)?))
    };
    let clock = DyadicClock3::new(word(start)?, word(duration)?, 1.)?;
    let catalog = read_catalog(input).map_err(|e| e.to_string())?;
    moving_mesh::parallel::with_threads(threads.parse()?, || audit(catalog, clock))?
}
