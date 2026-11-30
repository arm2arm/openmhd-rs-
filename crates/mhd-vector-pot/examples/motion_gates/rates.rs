use super::*;

pub(super) fn motion(
    n: usize,
    product: bool,
    boundary: Boundary3,
    difference: Option<u32>,
    output: &mut impl Write,
) -> Result<()> {
    let generators = sites(n, product);
    let speeds: Velocities = generators
        .iter()
        .map(|p| {
            let w = if difference.is_some() {
                std::array::from_fn(|k| {
                    [0.05, 0.04, 0.03][k] * (std::f64::consts::TAU * p.position[k]).sin()
                })
            } else {
                RIGID
            };
            (p.id, w)
        })
        .collect();
    let mesh = HalfSpaceOracle3::build_motion_epoch(domain(boundary), &generators)?;
    let times = match difference {
        None => vec![0., 0.625, 1.375, 5.25],
        Some(denom) => {
            let h = 1. / f64::from(denom);
            vec![-h, 0., h]
        }
    };
    let mut header = Encoder::new();
    header.string("openmhd-m01-owner-rates-v1");
    header.usize(n);
    header.boolean(product);
    header.boolean(boundary == Boundary3::Periodic);
    header.u64(u64::from(difference.unwrap_or(0)));
    header.usize(times.len());
    output.write_all(&header.finish())?;
    for time in times {
        let moved;
        let g = if time == 0. {
            &mesh
        } else {
            moved = rebuild(&mesh, &speeds, time)?;
            &moved
        };
        let rates = prescribed_motion_rates3(g, &speeds, [0.; 3])?;
        let mut out = Encoder::new();
        out.float(time);
        out.usize(g.cells().len());
        for (i, cell) in g.cells().iter().enumerate() {
            let p = cell.generator;
            let rate = rates.cell(g.cell_ref(i)?)?;
            out.u64(p.id.entity().counter());
            out.floats(&p.position);
            for k in p.winding.0 {
                out.i32(i32::try_from(k)?);
            }
            out.floats(&speeds[&p.id]);
            out.float(cell.volume);
            out.floats(&cell.centroid_offset);
            out.float(rate.volume_rate);
            out.floats(&rate.centroid_velocity);
        }
        out.usize(g.faces().len());
        for (i, f) in g.faces().iter().enumerate() {
            face_key(&mut out, f.key)?;
            let rate = rates.face(g.face_ref(i)?)?;
            out.float(f.area);
            out.floats(&f.normal);
            out.floats(&f.centroid_offset);
            out.float(rate.normal_speed);
            out.float(rate.volume_flux);
        }
        output.write_all(&out.finish())?;
        output.flush()?;
    }
    Ok(())
}
