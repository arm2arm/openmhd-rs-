//! Dissipative terms on a unit-depth periodic shearing sheet.
//!
//! Use the *same* skew-adjoint first derivatives as the residual curl for
//! both factors of magnetic diffusion. The symmetric stress and its divergence
//! use the same pair. See benchmarks/discs/sheet-transport/PROTOCOL.md.
use super::{Config, Exchange, Mesh, Rate, Sum, Values, parallel, plus};
use mhd_core::{Primitive, Vec3, cross, dot};
use std::num::NonZeroUsize;

/// Constant physical coefficients in code units (magnetic permeability and
/// specific gas constant equal to one). All three default to zero.
#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub struct Transport {
    /// Magnetic diffusivity eta, in length squared per time.
    pub resistivity: f64,
    /// Kinematic shear viscosity nu, in length squared per time.
    pub viscosity: f64,
    /// Fourier conductivity kappa, multiplying the gradient of p / density.
    pub conductivity: f64,
}

/// Values from the actual dissipative stencil, before the time-step test.
pub(super) struct TransportLimit {
    pub rate: f64,
    pub low: f64,
    pub high: f64,
    pub conductance: f64,
}

struct Local {
    stress: [Vec3; 2],
    potential_rate: Vec3,
    temperature: f64,
    /// Ohmic heat, then the nine parts of the viscous heat.
    heat: [f64; 10],
}

const GRAIN: NonZeroUsize = NonZeroUsize::new(64).unwrap();

impl Transport {
    pub(super) fn validate(self, config: Config) -> Result<(), String> {
        if [self.viscosity, self.resistivity, self.conductivity]
            .iter()
            .any(|v| !v.is_finite() || *v < 0.)
        {
            return Err("invalid sheet transport coefficient".into());
        }
        if self != Self::default() && (config.cells[2] != 1 || config.lengths[2] != 1.) {
            return Err("sheet transport requires a single layer of unit depth".into());
        }
        Ok(())
    }

    pub(super) fn validate_heat(self, exchange: Exchange) -> Result<(), String> {
        for (k, heat) in [
            (self.viscosity, exchange.viscous_heat),
            (self.resistivity, exchange.ohmic_heat),
        ] {
            if !(heat.is_finite() && heat >= 0.) || (k == 0. && heat != 0.) {
                return Err("invalid shearing dissipation history".into());
            }
        }
        Ok(())
    }

    /// The gradients contain peculiar velocities and the physical B.
    /// Include the affine shear in the Newtonian stress. In particular a
    /// laminar shear heats at rho nu S², supplied through the radial seam.
    fn local(self, shear: f64, q: Primitive, d: &[Values; 3]) -> Local {
        let j = [d[1][7], -d[0][7], d[0][6] - d[1][5]];
        let potential_rate = j.map(|x| -self.resistivity * x);
        let mut heat = [0.; 10];
        heat[0] = -dot(j, potential_rate);

        let mut grad = d.map(|r| [r[1], r[2], r[3]]);
        grad[0][1] -= shear;
        let trace = (grad[0][0] + grad[1][1]) / 3.;
        let mu = self.viscosity * q.density;
        let stress: [Vec3; 3] = std::array::from_fn(|a| {
            std::array::from_fn(|b| {
                let twice = grad[a][b] + grad[b][a] - if a == b { 2. * trace } else { 0. };
                // Contract as a sum of squares. Include the zz component
                // of the deviator even though every z derivative vanishes.
                heat[1 + 3 * a + b] = 0.5 * mu * twice * twice;
                mu * twice
            })
        });
        Local {
            stress: [stress[0], stress[1]],
            potential_rate,
            temperature: q.pressure / q.density,
            heat,
        }
    }

    /// Add each transfer once in its positive image chart. For D = sum
    /// w (right - left), an edge carries w (a_i b_j + a_j b_i) into i,
    /// so the cell receives a_i D b + b_i D a without a product rule.
    /// This gives v.div(Pi) + Pi:grad(v) and B.curl(A') - A'.curl(B).
    /// The two positive heat terms therefore belong inside the energy flux.
    pub(super) fn add_rates(
        self,
        mesh: &Mesh,
        q: &[Primitive],
        slopes: &[[Values; 3]],
        rate: &mut Rate,
        viscous_work: Option<&mut Sum>,
    ) -> Result<TransportLimit, String> {
        let c = mesh.config;
        let mut heat = [Sum::default(); 2];
        let mut low = f64::INFINITY;
        let mut high = 0.0_f64;
        let local = parallel::map(q.len(), |i| self.local(c.shear(), q[i], &slopes[i]));
        // The heat is one long sum in a fixed order. Meanwhile the team does the rest.
        let sum = || {
            for (p, item) in q.iter().zip(&local) {
                for &part in &item.heat[1..] {
                    heat[1].add(part);
                }
                heat[0].add(item.heat[0]);
                low = low.min(p.density);
                high = high.max(p.density);
            }
        };
        let transfer = || self.transfer(mesh, q, &local, rate, viscous_work);
        let (_, conductance) = parallel::join(sum, transfer);
        rate.exchange.ohmic_heat = mesh.volume * heat[0].total();
        rate.exchange.viscous_heat = mesh.volume * heat[1].total();
        self.validate_heat(rate.exchange)?;

        // Each centred gradient symbol is bounded by 1/h even when the
        // radial difference interpolates two rows. The trace-free symmetric
        // stress has operator norm 2 mu. Bound in the mass-weighted norm.
        let k2 = mesh.spacing[0].recip().powi(2) + mesh.spacing[1].recip().powi(2);
        let viscous = 2. * self.viscosity * high / low;
        let thermal = (c.gamma - 1.) * conductance / (mesh.volume * low);
        Ok(TransportLimit {
            rate: k2 * (self.resistivity + viscous) + thermal,
            low,
            high,
            conductance,
        })
    }

    /// Adds the transfers through all faces and returns the conductance of a cell.
    fn transfer(
        self,
        mesh: &Mesh,
        q: &[Primitive],
        local: &[Local],
        rate: &mut Rate,
        mut viscous_work: Option<&mut Sum>,
    ) -> f64 {
        let c = mesh.config;
        if self.resistivity != 0. {
            parallel::update_indexed(&mut rate.cells, GRAIN, |i, cell| {
                cell.potential = plus(cell.potential, 1., local[i].potential_rate);
            });
        }
        let mut conductance = 0.;
        let mut seam_work = Sum::default();
        for &face in &mesh.faces {
            let (axis, weight) = mesh.horizontal_weight(face);
            let volume_weight = mesh.volume * weight;
            let k = self.conductivity * face.area / dot(face.normal, face.offset);
            conductance += 2. * k;
            // What cell i receives from its neighbour j through this face.
            let transfers = parallel::map(local.len(), |i| {
                let a = &local[i];
                let j = mesh.adjacent(i, face.shift);
                let b = &local[j];
                let jump = if axis == 0 && i % c.cells[0] == c.cells[0] - 1 {
                    c.shear() * c.lengths[0]
                } else {
                    0.
                };
                let mut image = q[j].velocity;
                image[1] -= jump;
                let momentum = plus(a.stress[axis], 1., b.stress[axis]).map(|x| volume_weight * x);
                let work = dot(q[i].velocity, b.stress[axis]) + dot(image, a.stress[axis]);
                let magnetic = cross(a.potential_rate, q[j].magnetic)[axis]
                    + cross(b.potential_rate, q[i].magnetic)[axis];
                let energy =
                    volume_weight * (work + magnetic) + k * (b.temperature - a.temperature);
                let transfer = [0., momentum[0], momentum[1], momentum[2], energy];
                // The receiver's own chart is boosted by +S Lx. There is
                // no mass flux, so only the linear work term survives.
                (transfer, -jump * momentum[1])
            });
            if let Some(sum) = &mut viscous_work {
                for (transfer, _) in &transfers {
                    // This transfer is added to i and subtracted from j.
                    // Subtracting the local affine velocity gives (U_j-U_i) Δp_y.
                    sum.add(-c.shear() * face.offset[0] * transfer[2]);
                }
            }
            if axis == 0 {
                // It is zero in the other columns.
                for (_, extra) in transfers.iter().skip(c.cells[0] - 1).step_by(c.cells[0]) {
                    seam_work.add(*extra);
                }
            }
            // Add in the order of the transfers, for the same rounding with any team.
            let back = face.shift.map(|v| -v);
            parallel::update_indexed(&mut rate.cells, GRAIN, |cell, out| {
                let from = mesh.adjacent(cell, back);
                let give = |q| plus(q, 1., transfers[cell].0);
                let take = |q| {
                    let (transfer, extra) = &transfers[from];
                    let mut q = plus(q, -1., *transfer);
                    q[4] += extra;
                    q
                };
                out.conserved = if cell <= from {
                    take(give(out.conserved))
                } else {
                    give(take(out.conserved))
                };
            });
        }
        rate.exchange.seam[4] += seam_work.total();
        conductance
    }
}

#[cfg(test)]
mod tests;
