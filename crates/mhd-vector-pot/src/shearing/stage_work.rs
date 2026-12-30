//! Optional power accounting for a nonmagnetic, unit-depth sheet.
//! All powers are per unit area. These observations are not restart state.
use super::{
    AverageFlux, Gravity, Mesh, Rate, Reconstruction, ShearingBox, Snapshot, Sum, dot, riemann,
};
use mhd_core::{IdealGas, Primitive};

/// Actual inputs to the transport and face CFL checks at one SSPRK evaluation.
/// The two rates have units of inverse time. The solver still applies its
/// original inequalities in extensive units.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct StageLimit {
    /// Time of this trial state, before the stage update.
    pub time: f64,
    /// First cell in storage order with maximal incident area-weighted speed.
    pub cell: usize,
    /// Sum of incident face area times wave speed, divided by cell volume.
    pub signal: f64,
    /// Additive transport rate from the dissipative stencil.
    pub transport: f64,
    /// Smallest cell density in this trial state.
    pub low: f64,
    /// Largest cell density in this trial state.
    pub high: f64,
    /// Sum of twice the thermal conductance over the positive face directions.
    pub conductance: f64,
    /// Cells with first-order fluxes through all their faces, because the step would
    /// otherwise have left them without heat.
    pub repaired: usize,
}

#[derive(Default)]
pub(super) struct StageTrace {
    pub limits: [Option<StageLimit>; 3],
    pub rejection: Option<(usize, super::ContactRejectionReason)>,
}

pub(super) struct StageSample<'a> {
    /// Costs a second Riemann solve on most faces.
    pub work: Option<&'a mut StageWork>,
    pub stage: usize,
    pub trace: Option<&'a mut StageTrace>,
}

impl StageLimit {
    pub(super) fn measure(
        mesh: &Mesh,
        q: &[Primitive],
        signals: &[f64],
        bound: Option<&super::transport::TransportLimit>,
    ) -> Self {
        let mut cell = 0;
        for i in 1..signals.len() {
            if signals[i] > signals[cell] {
                cell = i;
            }
        }
        let (transport, low, high, conductance) = if let Some(b) = bound {
            (b.rate, b.low, b.high, b.conductance)
        } else {
            // Zero coefficients skip the whole dissipative stencil.
            let (low, high) = q.iter().fold((f64::INFINITY, 0_f64), |(lo, hi), p| {
                (lo.min(p.density), hi.max(p.density))
            });
            (0., low, high, 0.)
        };
        Self {
            time: mesh.time,
            cell,
            signal: signals[cell] / mesh.volume,
            transport,
            low,
            high,
            conductance,
            repaired: 0,
        }
    }
}

/// Instantaneous powers at one unweighted SSPRK evaluation. For a face carrying
/// peculiar y momentum flux F, the two lab-frame boosts give S Δx A F in
/// peculiar energy. This also holds across the radial seam in the image chart.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct StageWork {
    pub time: f64,
    /// S times the cell-centred Reynolds stress.
    pub reynolds: f64,
    /// Arithmetic mean of the reconstructed advective contributions at each face.
    pub trace_adv: f64,
    /// Corresponding pressure contribution from oblique face normals.
    pub trace_pressure: f64,
    /// Riemann flux of the reconstructed states before any low-order blend.
    pub riemann: f64,
    /// Flux actually used, including the low-order blend.
    pub face: f64,
    /// Part of the preceding power supplied by faces on the radial seam.
    pub face_seam: f64,
    /// Shear work of the applied viscous momentum transfers.
    pub viscous: f64,
    /// Independent cell-gradient evaluation of the same power.
    pub viscous_cell: f64,
    /// Partial derivative of the gravitational energy at fixed row masses.
    pub gravity: f64,
    /// Lab energy exchange at the seam, including the viscous part.
    pub seam: f64,
    /// Lab energy rate of Coriolis and tidal terms together.
    pub orbit: f64,
    /// Total lab-frame gravity work including the affine motion.
    pub gravity_work: f64,
    /// Part of gravity_work associated with affine motion.
    pub background: f64,
    /// Sum of the conserved lab energy rates before the split cooling.
    pub lab: f64,
    /// Sum after transforming each rate to its fixed local affine frame.
    pub peculiar: f64,
}

impl ShearingBox {
    /// Advance exactly one production step, also reporting each accepted
    /// stage in evaluation order (t, t + dt, t + dt/2). Multiply their
    /// powers by dt times (1/6, 1/6, 2/3). Cooling is applied separately.
    pub fn step_with_work(&mut self, dt: f64) -> Result<[StageWork; 3], String> {
        self.observe_step(dt, AverageFlux::Rusanov, None)
    }

    /// As [`Self::step_contact`], with the same three stage observations as
    /// [`Self::step_with_work`]. The face power uses the actual blended flux.
    pub fn step_contact_with_work(&mut self, dt: f64) -> Result<[StageWork; 3], String> {
        self.observe_step(dt, AverageFlux::Contact, None)
    }

    /// Follow [Self::step_contact_with_work], exposing the limits even on
    /// rejection. Slots start empty. A stage fills its slot only if it reaches
    /// the transport and face tests, in order t, t + dt, t + dt/2. Rejection
    /// retains these observations but leaves the solver unchanged.
    pub fn step_contact_with_limits(
        &mut self,
        dt: f64,
        limits: &mut [Option<StageLimit>; 3],
    ) -> Result<(), String> {
        *limits = [None; 3];
        let mut trace = StageTrace::default();
        let result = self.observe_step(dt, AverageFlux::Contact, Some(&mut trace));
        *limits = trace.limits;
        result.map(|_| ())
    }

    /// One step as in [Self::step_trace_contact_dyadic], without its clock and
    /// without the power accounting. The state is the same bit by bit. `limits` is
    /// filled as in [Self::step_contact_with_limits]. An error leaves the box unchanged.
    /// Unlike the other contact steps this one also takes a gas with a magnetic field.
    pub fn step_trace_contact_with_limits(
        &mut self,
        dt: f64,
        limits: &mut [Option<StageLimit>; 3],
    ) -> Result<(), String> {
        *limits = [None; 3];
        let mut trace = StageTrace::default();
        let result = self.advance(dt, AverageFlux::TraceContact, None, Some(&mut trace));
        *limits = trace.limits;
        result
    }

    pub(super) fn observe_step(
        &mut self,
        dt: f64,
        averages: AverageFlux,
        trace: Option<&mut StageTrace>,
    ) -> Result<[StageWork; 3], String> {
        if !matches!(self.snapshot.disc.gravity, Gravity::Sheet(_))
            || self.snapshot.config.vertical_speed != 0.
        {
            return Err("stage work requires sheet gravity and zero vertical boost".into());
        }
        let mut stages = [StageWork::default(); 3];
        self.advance(dt, averages, Some(&mut stages), trace)?;
        Ok(stages)
    }
}

impl StageWork {
    pub(super) fn measure(
        &mut self,
        mesh: &Mesh,
        snapshot: &Snapshot,
        reconstruction: &Reconstruction<'_>,
        faces: &[[f64; 9]],
        rate: &Rate,
    ) -> Result<(), String> {
        let c = snapshot.config;
        let area = c.lengths[0] * c.lengths[1];
        let shear = c.shear();
        let eos = IdealGas::new(c.gamma)?;
        let mut matter = [Sum::default(); 4];
        for (i, q) in reconstruction.values.iter().enumerate() {
            if q[5..] != [0.; 3] {
                return Err("stage work decomposition requires a nonmagnetic sheet".into());
            }
            let d = &reconstruction.slopes[i];
            let u = mesh.auxiliary(mesh.position(i)[0])[1];
            let [mass, _, py, _, energy] = rate.cells[i].conserved;
            matter[0].add(mesh.volume * shear * q[0] * q[1] * q[2]);
            matter[1].add(
                mesh.volume
                    * shear
                    * snapshot.transport.viscosity
                    * q[0]
                    * (shear - d[0][2] - d[1][1]),
            );
            matter[2].add(energy);
            matter[3].add(energy - u * py + 0.5 * u * u * mass);
        }
        [self.reynolds, self.viscous_cell, self.lab, self.peculiar] =
            matter.map(|v| v.total() / area);

        let mut transport = [Sum::default(); 5];
        for (id, row) in faces.iter().enumerate() {
            let (i, f, neighbour) = mesh.contact(id);
            if f.offset[0] == 0. {
                continue;
            }
            let j = neighbour.ok_or("missing radial neighbour")?;
            // Re-evaluate only for this diagnostic. The original flux row and
            // the payload exchanged by the production solve are unchanged.
            let states = reconstruction.pair(i, j, f.offset);
            let (a, b) = (states.left, states.right);
            let adv = |p: Primitive| p.density * p.velocity[1] * dot(p.velocity, f.normal);
            let weight = shear * f.area * f.offset[0];
            let high = riemann(eos, a, b, f.normal, [0.; 3])?;
            transport[0].add(weight * 0.5 * (adv(a) + adv(b)));
            transport[1].add(weight * 0.5 * (a.pressure + b.pressure) * f.normal[1]);
            transport[2].add(weight * high.fluid[2]);
            transport[3].add(weight * row[2]);
            if i % c.cells[0] == c.cells[0] - 1 {
                transport[4].add(weight * row[2]);
            }
        }
        [
            self.trace_adv,
            self.trace_pressure,
            self.riemann,
            self.face,
            self.face_seam,
        ] = transport.map(|v| v.total() / area);
        self.time = snapshot.time;
        let e = rate.exchange;
        self.gravity = e.shear_work / area;
        self.seam = e.seam[4] / area;
        self.orbit = e.orbit[4] / area;
        self.gravity_work = e.gravity[4] / area;
        self.background = e.background_work / area;
        Ok(())
    }
}
