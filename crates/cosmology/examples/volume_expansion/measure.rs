//! Observations only. No transport estimate feeds the conservative update.
use super::*;

pub(super) fn row(out: &mut String, head: &str, keys: &str, values: &[f64]) -> Result<()> {
    out.push_str(head);
    columns(out, keys, values)?;
    out.push('\n');
    Ok(())
}

fn columns(out: &mut String, keys: &str, values: &[f64]) -> Result<()> {
    check(
        keys.split_whitespace().count() == values.len(),
        "diagnostic schema",
    )?;
    for (key, x) in keys.split_whitespace().zip(values) {
        check(x.is_finite(), "nonfinite diagnostic")?;
        write!(out, " {key}={x:.17e}")?;
    }
    Ok(())
}

pub(super) struct Force {
    pub value: VolumeTreePm,
    pub nodes: usize,
    pub entries: usize,
    pub u_gas: f64,
    pub gas: Vec3,
    pub dm: Vec3,
    pub half_m_phi: f64,
    pub a_max: f64,
}

impl Force {
    pub fn solve(
        pm: &ParticleMesh,
        state: &PeriodicMhd3,
        dm: &[Point],
        depth: u32,
    ) -> Result<Option<Self>> {
        let g = state.geometry();
        let m: Vec<_> = state.cells().iter().map(|c| c.conserved[0]).collect();
        check(m.len() == N && dm.len() == N, "volume force inventory")?;
        let map = pm.treepm_volume_long(g, NODE_LIMIT)?;
        let value = match map.treepm_reference(g, &m, dm, 1., depth, WORK_LIMIT) {
            Ok(f) => f,
            // Only a rejected, optional refinement can leave the measurement absent.
            Err(cosmology::Error::Allocation) if depth == 1 => return Ok(None),
            Err(e) => return Err(e.into()),
        };
        let forces = &value.acceleration;
        check(
            [
                forces.gas.len(),
                forces.particles.len(),
                value.gas_potential.len(),
                value.particle_potential.len(),
            ] == [N; 4],
            "incomplete force or potential",
        )?;
        // Keep gas self binding. The diagonal subtraction belongs only to point stencils.
        let u_gas = map.energy(g, &m, &[], 1.)?.deposited + value.short_gas;
        let gas = from_fn(|k| m.iter().zip(&forces.gas).map(|(m, a)| m * a[k]).sum());
        let dark = from_fn(|k| {
            dm.iter()
                .zip(&forces.particles)
                .map(|(p, a)| p.mass() * a[k])
                .sum()
        });
        let half_m_phi = 0.5
            * m.into_iter()
                .chain(dm.iter().map(Point::mass))
                .zip(value.gas_potential.iter().chain(&value.particle_potential))
                .map(|(m, phi)| m * phi)
                .sum::<f64>();
        let a_max = forces
            .gas
            .iter()
            .chain(&forces.particles)
            .map(|&a| norm(a))
            .fold(0., f64::max);
        let field = Self {
            nodes: map.node_bound(),
            entries: map.rows().iter().map(Vec::len).sum(),
            value,
            u_gas,
            gas,
            dm: dark,
            half_m_phi,
            a_max,
        };
        check(
            field.net() <= 2e-11 && field.identity().abs() <= 2e-11,
            "reciprocity or binding identity",
        )?;
        Ok(Some(field))
    }
    pub fn base(pm: &ParticleMesh, gas: &PeriodicMhd3, dm: &[Point]) -> Result<Self> {
        Self::solve(pm, gas, dm, 0)?.ok_or_else(|| "missing base field".into())
    }
    fn net(&self) -> f64 {
        norm(from_fn(|k| self.gas[k] + self.dm[k]))
    }
    fn identity(&self) -> f64 {
        self.value.energy() - self.half_m_phi
    }

    fn details(&self, out: &mut String, i: usize, side: &str) -> Result<()> {
        let f = &self.value;
        for (species, field, phi) in [
            ("gas", &f.acceleration.gas, &f.gas_potential),
            ("dm", &f.acceleration.particles, &f.particle_potential),
        ] {
            for (id, (&[x, y, z], &p)) in field.iter().zip(phi).enumerate() {
                row(
                    out,
                    &format!("FIELD i={i} side={side} species={species} id={id}"),
                    "x y z phi",
                    &[x, y, z, p],
                )?;
            }
        }
        Ok(())
    }

    pub(super) fn write(&self, out: &mut String, i: usize, side: &str) -> Result<()> {
        let f = &self.value;
        let [gx, gy, gz] = self.gas;
        let [dx, dy, dz] = self.dm;
        row(
            out,
            &format!(
                "FORCE i={i} side={side} nodes={} entries={} evaluations={}",
                self.nodes, self.entries, f.evaluations
            ),
            "pm_energy diagonal short_gas short_cross short_points u u_gas half_m_phi gx gy gz dx dy dz net a_max",
            &[
                f.deposited,
                f.particle_diagonal,
                f.short_gas,
                f.short_cross,
                f.short_points,
                f.energy(),
                self.u_gas,
                self.half_m_phi,
                gx,
                gy,
                gz,
                dx,
                dy,
                dz,
                self.net(),
                self.a_max,
            ],
        )?;
        self.details(out, i, side)
    }

    pub fn refinement(&self, base: &Force, i: usize, out: &mut String) -> Result<()> {
        let errors = |a: &[Vec3], b: &[Vec3]| {
            let mut sum = 0.;
            let mut max = 0_f64;
            for (x, y) in a.iter().flatten().zip(b.iter().flatten()) {
                sum += (x - y).powi(2);
                max = max.max((x - y).abs());
            }
            [(sum / N as f64).sqrt(), max]
        };
        let (a, b) = (&self.value.acceleration, &base.value.acceleration);
        let [gas_rms, gas_max] = errors(&a.gas, &b.gas);
        let [dm_rms, dm_max] = errors(&a.particles, &b.particles);
        row(
            out,
            &format!("REFINE status=ok evaluations={}", self.value.evaluations),
            "gas_rms gas_max dm_rms dm_max du u half_m_phi net identity",
            &[
                gas_rms,
                gas_max,
                dm_rms,
                dm_max,
                self.value.energy() - base.value.energy(),
                self.value.energy(),
                self.half_m_phi,
                self.net(),
                self.identity(),
            ],
        )?;
        self.details(out, i, "refine")
    }
}

// Integral of the fundamental against a uniform cell, with the point limit at width=0.
pub(super) fn mode(x: f64, width: f64, mass: f64) -> [f64; 2] {
    let a = PI * width;
    let v = 2. * mass * if width == 0. { 1. } else { a.sin() / a };
    [v * (TAU * x).cos(), v * (TAU * x).sin()]
}

pub(super) struct Sample {
    pub text: String,
    pub eg: f64,
    pub kd: f64,
    pub mass: [f64; N],
    pub volume_change: f64,
}

impl Sample {
    pub fn read(state: &State) -> Result<Self> {
        Self::snapshot(
            state.gas.synchronized(),
            &state.points,
            state.setup,
            state.step,
            &digest(&state.save()?),
            None,
        )
    }

    pub(super) fn snapshot(
        gas: &PeriodicMhd3,
        points: &[Point],
        setup: Setup,
        i: usize,
        sha: &str,
        fields: Option<&magnetic::Fields>,
    ) -> Result<Self> {
        let a = setup.a(i);
        check(
            gas.cells().len() == N && gas.geometry().cells().len() == N && points.len() == N,
            "synchronized inventory",
        )?;
        let mut body = String::new();
        let mut mass = [0.; N];
        let mut p = [0.; 3];
        let mut mg = 0.;
        let mut md = 0.;
        let (mut eg, mut kd) = (0., 0.);
        let (mut rho_min, mut p_min) = (f64::INFINITY, f64::INFINITY);
        let (mut rho_error, mut p_error, mut q_max) = (0_f64, 0_f64, 0_f64);
        let mut volume_change = 0_f64;
        let mut entropy = 0.;
        let (mut gas_mode, mut dm_mode) = ([0.; 2], [0.; 2]);
        for (id, c) in gas.geometry().cells().iter().enumerate() {
            let cell = &gas.cells()[id];
            let q = gas.primitives()[id];
            check(
                c.generator.id.entity() == EntityId::new(1, id as u64)
                    && c.incidences.len() == 6
                    && (fields.is_some_and(|f| f.guide)
                        || (cell.potential == [0.; 3]
                            && cell.phi == 0.
                            && gas.field()[id] == [0.; 3]))
                    && q.density > 0.
                    && q.pressure > 0.,
                "invalid product-cell state",
            )?;
            let [m, px, py, pz, e] = cell.conserved;
            let [x, y, z] = c.generator.position;
            let [cx, cy, cz]: Vec3 = from_fn(|k| c.generator.position[k] + c.centroid_offset[k]);
            // Plane motion preserves axis-aligned boxes, so Jxx/V = width_x²/12.
            let width = (12. * c.central_second_moment()?[0][0] / c.volume).sqrt();
            check(width > 0. && width < 1., "invalid cell width")?;
            mass[id] = m;
            mg += m;
            eg += e;
            for (v, u) in p.iter_mut().zip([px, py, pz]) {
                *v += u;
            }
            for (v, u) in gas_mode.iter_mut().zip(mode(cx, width, m)) {
                *v += u;
            }
            rho_min = rho_min.min(q.density);
            p_min = p_min.min(q.pressure);
            rho_error = rho_error.max((q.density / MG - 1.).abs());
            p_error = p_error.max((q.pressure / PRESSURE - 1.).abs());
            entropy += m * (q.pressure.ln() - GAMMA * q.density.ln());
            q_max = q_max.max(norm(q.velocity));
            volume_change = volume_change.max((c.volume * N as f64 - 1.).abs());
            write!(body, "GAS i={i} id={id}")?;
            columns(
                &mut body,
                "x y z cx cy cz volume width mass px py pz energy pressure",
                &[
                    x, y, z, cx, cy, cz, c.volume, width, m, px, py, pz, e, q.pressure,
                ],
            )?;
            if let Some(fields) = fields {
                columns(
                    &mut body,
                    "ax ay az phi bx by bz wx wy wz div_ls div_face div_limited",
                    &fields.cells[id],
                )?;
            }
            body.push('\n');
        }
        for (id, point) in points.iter().enumerate() {
            let m = point.mass();
            let q = point.canonical_momentum();
            let [x, y, z] = point.position();
            check(
                point.id().entity() == EntityId::new(2, id as u64)
                    && m == MD / N as f64
                    && [x, y, z].into_iter().all(|v| (0.0..1.0).contains(&v)),
                "invalid particle state",
            )?;
            md += m;
            kd += 0.5 * m * dot(q, q);
            for (v, u) in p.iter_mut().zip(q) {
                *v += m * u;
            }
            for (v, u) in dm_mode.iter_mut().zip(mode(x, 0., m)) {
                *v += u;
            }
            q_max = q_max.max(norm(q));
            row(
                &mut body,
                &format!("DM i={i} id={id}"),
                "x y z mass qx qy qz",
                &[x, y, z, m, q[0], q[1], q[2]],
            )?;
        }
        check(
            (mg / MG - 1.).abs() <= 1e-10 && (md / MD - 1.).abs() <= 1e-10 && norm(p) <= 1e-10,
            "mass or combined momentum",
        )?;
        if !setup.offset {
            check(
                rho_error.max(p_error).max(q_max) <= 1e-10,
                "homogeneous gas or particle drift",
            )?;
        }
        let mut text = format!("STATE i={i} sha={sha}");
        columns(
            &mut text,
            "tau a mg md px py pz eg kd rho_min p_min p_phys_min rho_error p_error q_max entropy volume_change gas_cos gas_sin dm_cos dm_sin",
            &[
                gas.time(),
                a,
                mg,
                md,
                p[0],
                p[1],
                p[2],
                eg,
                kd,
                rho_min,
                p_min,
                p_min / a.powi(5),
                rho_error,
                p_error,
                q_max,
                entropy / mg,
                volume_change,
                gas_mode[0] / mg,
                gas_mode[1] / mg,
                dm_mode[0] / md,
                dm_mode[1] / md,
            ],
        )?;
        if let Some(fields) = fields {
            columns(
                &mut text,
                "bx by bz eb div_ls div_face div_limited",
                &fields.summary,
            )?;
        }
        text.push('\n');
        text.push_str(&body);
        Ok(Self {
            text,
            eg,
            kd,
            mass,
            volume_change,
        })
    }
}

pub(super) struct Step {
    pub open: Force,
    pub close: Force,
    pub faces: MovingTransfers3,
    pub gas_work: f64,
    pub dm_work: f64,
    pub work_error: f64,
    pub gcl: f64,
}

#[derive(Default, Clone, Copy)]
pub(super) struct Totals {
    pub work_error: f64,
    pub mass_error: f64,
    pub transported: f64,
    pub expansion: f64,
    pub defect: f64,
}

impl Step {
    pub fn record(
        &self,
        run: &State,
        old: &Sample,
        new: &Sample,
        sums: &mut Totals,
    ) -> Result<String> {
        let i = run.step;
        let t = run.setup.interval(i - 1)?;
        let mut text = String::new();
        self.open.write(&mut text, i, "open")?;
        self.close.write(&mut text, i, "close")?;
        if !run.setup.offset {
            check(
                self.open.a_max.max(self.close.a_max) <= 1e-10,
                "uniform force",
            )?;
        } else if i == 1 {
            check(norm(self.open.gas) > 1e-10, "missing initial exchange")?;
        }
        check(
            self.faces.len() == 3 * N && self.gcl <= 1e-12,
            "moving face inventory or GCL",
        )?;
        let mut inflow = [0.; N];
        let (mut transported, mut face_work) = (0., 0.);
        let phi = |j: usize| {
            0.5 * (t.a * self.open.value.gas_potential[j] + t.b * self.close.value.gas_potential[j])
        };
        for (key, f) in &self.faces {
            let FaceKey3::Interior {
                lo,
                hi,
                hi_image: Image3([ix, iy, iz]),
            } = key
            else {
                return Err("nonperiodic face".into());
            };
            let lo = lo.entity().counter() as usize;
            let hi = hi.entity().counter() as usize;
            check(
                lo < hi && hi < N && f.posts == 1,
                "unexpected owner or repeated face",
            )?;
            let m = f.conserved[0];
            inflow[lo] -= m;
            inflow[hi] += m;
            face_work += m * (phi(lo) - phi(hi));
            transported += m.abs();
            row(
                &mut text,
                &format!("FACE i={i} lo={lo} hi={hi} ix={ix} iy={iy} iz={iz}"),
                "mass volume",
                &[m, f.swept_volume],
            )?;
        }
        let mass_error: f64 = (0..N)
            .map(|j| (new.mass[j] - old.mass[j] - inflow[j]).abs())
            .sum();
        let (u0, u1) = (self.open.value.energy(), self.close.value.energy());
        let expansion = 0.5 * (t.b - t.a) * (u0 + u1);
        let dgas = new.eg - old.eg;
        let ddm = new.kd - old.kd;
        let defect = dgas + ddm + 0.5 * (t.a + t.b) * (u1 - u0);
        sums.expansion += expansion;
        sums.defect += defect;
        sums.transported += transported;
        sums.mass_error += mass_error;
        sums.work_error += self.work_error;
        check(
            sums.mass_error <= 1e-10
                && sums.work_error <= 1e-10
                && (dgas - self.gas_work).abs() <= 1e-10
                && (ddm - self.dm_work).abs() <= 1e-10,
            "mass transfer or kick work",
        )?;
        row(
            &mut text,
            &format!("STEP i={i}"),
            "k0 drift k1 gas_work dm_work work_error transported face_work mass_error gcl expansion defect",
            &[
                t.k0,
                t.drift,
                t.k1,
                self.gas_work,
                self.dm_work,
                self.work_error,
                transported,
                face_work,
                mass_error,
                self.gcl,
                expansion,
                defect,
            ],
        )?;
        text.push_str(&new.text);
        Ok(text)
    }
}
