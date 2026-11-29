//! Finite-volume uniform-state experiment for the geometry GCL. Both stages use
//! the real rebuilt Voronoi cells, the laboratory ALE Riemann flux and SharedSweeps3.
use super::*;
use mhd_core::{FaceCompletion, IdealGas, Primitive, dot, riemann_with_pressure_blend};
use mhd_vector_pot::moving3::ledger::integrated_fluxes;
use moving_mesh::three_d::sweeps::SharedSweeps3;

type State = [f64; 8];
type Cells = BTreeMap<CellId, State>;
type Faces = BTreeMap<FaceKey3, State>;

fn uniform(eos: IdealGas) -> Result<State> {
    let q = Primitive {
        density: 1.,
        velocity: [0.3, -0.2, 0.4],
        pressure: 1.,
        magnetic: [0.2, 0.1, -0.3],
    };
    let u = eos.conservative(q)?;
    Ok([
        u[0],
        u[1],
        u[2],
        u[3],
        u[4],
        q.magnetic[0],
        q.magnetic[1],
        q.magnetic[2],
    ])
}

fn shear_speeds(n: usize, generators: &[Generator3]) -> Velocities {
    // These are the rounded sine values at the cell-center planes. Preserve exact
    // reflection symmetry instead of giving equal-angle planes different ulps.
    let a = std::f64::consts::FRAC_1_SQRT_2;
    let b = 0.382_683_432_365_089_8;
    let c = 0.923_879_532_511_286_7;
    let four = [a, a, -a, -a];
    let eight = [b, c, c, b, -b, -c, -c, -b];
    let sine: &[f64] = if n == 4 { &four } else { &eight };
    generators
        .iter()
        .enumerate()
        .map(|(i, p)| {
            let w = [(i / n) % n, i / (n * n), i % n].map(|j| 0.05 * sine[j]);
            (p.id, w)
        })
        .collect()
}

struct StageFlux {
    averages: Cells,
    fluxes: Faces,
    // Area and oriented volume flux at the original face centroid.
    motion: BTreeMap<FaceKey3, [f64; 2]>,
}

impl StageFlux {
    fn evaluate(
        g: &ValidatedGeometry3,
        rates: &MotionRates3,
        speeds: &Velocities,
        eos: IdealGas,
        totals: &Cells,
    ) -> Result<Self> {
        let mut averages = Cells::new();
        let mut primitives = Vec::with_capacity(g.cells().len());
        for cell in g.cells() {
            let id = cell.generator.id;
            let u = totals[&id].map(|v| v / cell.volume);
            primitives.push(eos.recover([u[0], u[1], u[2], u[3], u[4]], [u[5], u[6], u[7]])?);
            averages.insert(id, u);
        }
        let mut fluxes = Faces::new();
        let mut motion = BTreeMap::new();
        for (i, f) in g.faces().iter().enumerate() {
            let l = f.left as usize;
            let r = f.right.ok_or("physical wall in periodic M02")? as usize;
            let left = speeds[&g.cells()[l].generator.id];
            let right = speeds[&g.cells()[r].generator.id];
            let w = std::array::from_fn(|k| 0.5 * (left[k] + right[k]));
            let rate = rates.face(g.face_ref(i)?)?;
            let offset = rate.normal_speed - dot(w, f.normal);
            let face_velocity = std::array::from_fn(|k| w[k] + offset * f.normal[k]);
            // The uniform state has unit pressure weight. The face-local ratio
            // below continues to use the actual carried pressures after roundoff.
            let p = primitives[l].pressure;
            let q = primitives[r].pressure;
            let flux = riemann_with_pressure_blend(
                eos,
                primitives[l],
                primitives[r],
                f.normal,
                face_velocity,
                FaceCompletion::SignalWeighted,
                (p.min(q) / p.max(q)).powi(3),
            )?;
            let entry = std::array::from_fn(|k| {
                f.area
                    * if k < 5 {
                        flux.fluid[k]
                    } else {
                        flux.induction[k - 5]
                    }
            });
            fluxes.insert(f.key, entry);
            motion.insert(f.key, [f.area, rate.volume_flux]);
        }
        Ok(Self {
            averages,
            fluxes,
            motion,
        })
    }
}

fn advance(
    totals: &Cells,
    old: &StageFlux,
    predicted: Option<&StageFlux>,
    sweeps: &SharedSweeps3,
    dt: f64,
) -> Result<Cells> {
    let integrated = integrated_fluxes(
        sweeps.faces().keys(),
        &old.fluxes,
        predicted.map(|s| &s.fluxes),
        dt,
    );
    let exchange = sweeps.exchanges(&integrated, &old.averages, predicted.map(|s| &s.averages))?;
    Ok(totals
        .iter()
        .map(|(&id, u)| {
            let delta = exchange.cell_increments[&id];
            (id, std::array::from_fn(|k| u[k] + delta[k]))
        })
        .collect())
}

pub(super) fn evolve(n: usize, steps: usize, output: &mut impl Write) -> Result<()> {
    let gas = IdealGas::new(5. / 3.)?;
    let reference = uniform(gas)?;
    let generators = sites(n, false);
    let speeds = shear_speeds(n, &generators);
    let periodic = domain(Boundary3::Periodic);
    let initial = HalfSpaceOracle3::build_indexed_periodic(periodic, &generators)?;
    let mut totals = Cells::new();
    let mut header = Encoder::new();
    header.string("openmhd-m02-periodic-shear-v1");
    header.usize(n);
    header.usize(steps);
    header.float(gas.gamma());
    header.floats(&reference);
    header.usize(initial.cells().len());
    for c in initial.cells() {
        let p = c.generator;
        let u = reference.map(|x| x * c.volume);
        header.u64(p.id.entity().counter());
        header.floats(&p.position);
        header.floats(&speeds[&p.id]);
        header.float(c.volume);
        header.floats(&u);
        totals.insert(p.id, u);
    }
    output.write_all(&header.finish())?;
    output.flush()?;
    let mut current: Option<ValidatedGeometry3> = None;
    let mut rates = prescribed_motion_rates3(&initial, &speeds, [0.; 3])?;
    let mut time = 0.;
    for j in 1..=steps {
        let end_time = j as f64 / (10 * steps) as f64;
        let dt = end_time - time;
        let mesh = current.as_ref().unwrap_or(&initial);
        let endpoints = generator_endpoints3(&initial, &speeds, end_time)?;
        let end = HalfSpaceOracle3::build_indexed_periodic(periodic, &endpoints)?;
        let next_rates = prescribed_motion_rates3(&end, &speeds, [0.; 3])?;
        let euler = SharedSweeps3::euler(mesh, &rates, &end, dt)?;
        let heun = SharedSweeps3::heun(mesh, &rates, &end, &next_rates, dt)?;
        let old = StageFlux::evaluate(mesh, &rates, &speeds, gas, &totals)?;
        let provisional = advance(&totals, &old, None, &euler, dt)?;
        let predicted = StageFlux::evaluate(&end, &next_rates, &speeds, gas, &provisional)?;
        let accepted = advance(&totals, &old, Some(&predicted), &heun, dt)?;
        let mut frame = Encoder::new();
        frame.usize(j);
        frame.floats(&[
            time,
            end_time,
            euler.max_raw_relative_defect,
            euler.max_corrected_relative_defect,
            heun.max_raw_relative_defect,
            heun.max_corrected_relative_defect,
        ]);
        frame.usize(end.cells().len());
        for cell in end.cells() {
            let p = cell.generator;
            frame.u64(p.id.entity().counter());
            frame.floats(&p.position);
            frame.float(cell.volume);
            frame.floats(&provisional[&p.id]);
            frame.floats(&accepted[&p.id]);
        }
        frame.usize(heun.faces().len());
        for (&key, h) in heun.faces() {
            let e = &euler.faces()[&key];
            face_key(&mut frame, key)?;
            frame.floats(&[e.raw, e.correction, h.raw, h.correction]);
            for endpoint in [&old, &predicted] {
                frame.floats(endpoint.motion.get(&key).unwrap_or(&[0.; 2]));
                frame.floats(endpoint.fluxes.get(&key).unwrap_or(&[0.; 8]));
            }
        }
        output.write_all(&frame.finish())?;
        output.flush()?;
        current = Some(end);
        rates = next_rates;
        totals = accepted;
        time = end_time;
    }
    Ok(())
}
