use super::*;
use galaxy_sim::voronoi::WALL;
use std::fs::File;
use std::io::BufWriter;

pub(super) struct History {
    pub file: BufWriter<File>,
    mass: Vec<f64>,
}

impl History {
    pub fn new(path: &str, p: &[Parcel]) -> Result<Self> {
        println!(
            "step,time,mass,lz,energy,min_mass,min_sigma,min_pressure,offset,trial_offset,corrected_offset,rms_dv,max_dv,net_change,initial_change,retries"
        );
        let mut file = BufWriter::new(File::create(path)?);
        file.write_all(b"DISK0001")?;
        file.write_all(&(p.len() as u32).to_le_bytes())?;
        Ok(Self {
            file,
            mass: p.iter().map(|p| p.m).collect(),
        })
    }
    fn row(&mut self, values: &[f64]) -> Result<()> {
        for &v in values {
            self.file.write_all(&(v as f32).to_le_bytes())?;
        }
        Ok(())
    }
    #[allow(clippy::too_many_arguments)]
    pub fn record(
        &mut self,
        step: usize,
        time: f64,
        p: &mut [Parcel],
        sigma: &mut [f64],
        gas: Option<&Gas>,
        t: Tracking,
        save: bool,
    ) -> Result<()> {
        let mut mass = 0.;
        let mut lz = 0.;
        let mut energy = 0.;
        let mut small = f64::INFINITY;
        let mut thin = f64::INFINITY;
        let mut low = f64::INFINITY;
        let mut change = 0.;
        if save {
            self.file.write_all(&time.to_le_bytes())?;
        }
        if let Some(gas) = gas {
            assert_eq!(gas.added, 0.);
            let volume = gas.mesh.shapes.iter().map(|s| s.volume).sum::<f64>();
            assert!((volume / DOMAIN.volume() - 1.).abs() < 1e-9);
        }
        for (i, q) in p.iter_mut().enumerate() {
            let mut center = q.x;
            if let Some(gas) = gas {
                let c = &gas.cells[i];
                *q = Parcel {
                    x: gas.sites[i],
                    v: c.velocity(),
                    m: c.mass,
                    u: c.thermal() / c.mass,
                };
                center = gas.center(i);
                sigma[i] = c.mass / gas.mesh.shapes[i].volume;
            }
            let pos = sub(q.x, ORIGIN);
            let r = sub(center, ORIGIN);
            let pressure = (GAMMA - 1.) * sigma[i] * q.u;
            assert!(
                q.m > 0.
                    && sigma[i] > 0.
                    && pressure > 0.
                    && pressure.is_finite()
                    && q.v[2].abs() < 1e-9
            );
            mass += q.m;
            lz += q.m * (r[0] * q.v[1] - r[1] * q.v[0]);
            energy += q.m
                * (q.u + 0.5 * dot(q.v, q.v) + 0.5 * V * V * (1. + dot(r, r) / (CORE * CORE)).ln());
            small = small.min(q.m);
            thin = thin.min(sigma[i]);
            low = low.min(pressure);
            change += 0.5 * (q.m - self.mass[i]).abs() / MASS;
            if save {
                self.row(&[
                    pos[0], pos[1], q.v[0], q.v[1], q.m, sigma[i], pressure, r[0], r[1],
                ])?;
            }
        }
        if save {
            let mut edges = Vec::new();
            if let Some(gas) = gas {
                for face in &gas.mesh.faces {
                    if face.right == WALL {
                        continue;
                    }
                    // The single layer is exactly 1 kpc deep. Each vertical
                    // rectangle cuts the midplane in this line segment.
                    let c = shift(
                        sub(gas.sites[face.left as usize], ORIGIN),
                        1.,
                        face.from_left,
                    );
                    let [nx, ny, nz] = face.normal;
                    assert!(nz.abs() < 1e-10 && dot(face.offset, face.normal) > 0.);
                    let (dx, dy) = (0.5 * face.area * ny, -0.5 * face.area * nx);
                    edges.push([c[0] - dx, c[1] - dy, c[0] + dx, c[1] + dy]);
                }
            }
            self.file.write_all(&(edges.len() as u32).to_le_bytes())?;
            for edge in edges {
                self.row(&edge)?;
            }
            self.file.flush()?;
        }
        let rms = gas.map_or(0., |g| offset(&g.mesh, g));
        assert!(energy.is_finite() && lz.is_finite() && (mass / MASS - 1.).abs() < 1e-9);
        println!(
            "{step},{time},{mass},{lz},{energy},{small},{thin},{low},{rms},{},{},{},{},{},{change},{}",
            t.before,
            t.after,
            t.slip2.sqrt(),
            t.max_slip,
            t.change,
            t.retries
        );
        Ok(())
    }
}
