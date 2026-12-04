use super::{MpiLayout, Result, partition, save};
use galaxy_types::{CellId, EntityId};
use mhd_io::{Decoder, Encoder};
use mhd_parallel::layout::Layout;
use moving_mesh::three_d::{Generator3, HalfSpaceOracle3, Image3, generator_endpoints3, motion_io};
use std::{collections::BTreeMap, io::Write, path::Path, time::Instant};

pub(super) fn export(
    layout: &MpiLayout<'_>,
    catalog: motion_io::MotionCatalog,
    steps: &[f64],
    out: &Path,
) -> Result<()> {
    let prescribed = catalog
        .flow
        .iter()
        .map(|(&id, gas)| (id, gas.velocity))
        .collect();
    let mut sites = catalog.generators;
    let mut weights = BTreeMap::new();
    let mut mesh = Vec::new();
    let mut loads = Vec::new();
    if layout.rank() == 0 {
        writeln!(mesh, "{}", motion_io::HEADER)?;
        writeln!(loads, "step,id,owner,clipping_predicates")?;
    }

    let mut time = 0.0;
    for epoch in 0..=steps.len() {
        let assign = partition(catalog.domain, &sites, &weights, layout)?;
        let start = Instant::now();
        let received_before = layout.bytes_received.get();
        let assembled =
            HalfSpaceOracle3::build_indexed_root_layout(catalog.domain, &sites, &assign, layout)?;
        eprintln!(
            "openmhd-indexed-mesh rank={} epoch={epoch} tessellation_seconds={:.9}",
            layout.rank(),
            start.elapsed().as_secs_f64()
        );
        eprintln!(
            "openmhd-indexed-export rank={} epoch={epoch} assembled={} geometry_bytes={}",
            layout.rank(),
            assembled.is_some(),
            layout.bytes_received.get() - received_before
        );

        // Only the writer converts exact owner packets to the global geometry. The
        // next partition needs just wrapped generator positions and measured weights.
        let update = assembled
            .map(|(geometry, work)| -> Result<Vec<u8>> {
                motion_io::write_epoch(&mut mesh, epoch, time, &geometry)?;
                for (cell, &cost) in geometry.cells().iter().zip(&work) {
                    let id = cell.generator.id.entity();
                    writeln!(loads, "{epoch},{id},{},{cost}", assign.owner(id)?)?;
                }
                let Some(&step) = steps.get(epoch) else {
                    std::fs::create_dir(out)?;
                    save(out, "mesh.csv", &mesh)?;
                    save(out, "ownership.csv", &loads)?;
                    return Ok(Vec::new());
                };
                if !((time + step).is_finite() && time + step > time) {
                    return Err("invalid mesh clock".into());
                }
                let next = generator_endpoints3(&geometry, &prescribed, step)?;
                let mut payload = Encoder::new();
                payload.usize(next.len());
                for (site, cost) in next.into_iter().zip(work) {
                    let id = site.id.entity();
                    payload.u64(id.namespace());
                    payload.u64(id.counter());
                    payload.floats(&site.position);
                    for image in site.winding.0 {
                        payload.u64(image as u64);
                    }
                    payload.u64(cost);
                }
                Ok(payload.finish())
            })
            .transpose()
            .map_err(|error| error.to_string());
        let mut payloads = layout.packets(&[0], |_| {
            update
                .clone()?
                .ok_or_else(|| "missing indexed geometry on the export rank".into())
        })?;
        let next = payloads.pop().ok_or("missing mesh export receipt")?;
        let Some(&step) = steps.get(epoch) else {
            return Ok(());
        };
        let mut input = Decoder::new(&next);
        let count = input.count(72)?;
        if count != sites.len() {
            return Err("incomplete indexed geometry endpoints".into());
        }
        sites.clear();
        weights.clear();
        for _ in 0..count {
            let id = CellId::new(EntityId::new(input.u64()?, input.u64()?));
            let position = input.floats()?;
            let winding = Image3([
                input.u64()? as i64,
                input.u64()? as i64,
                input.u64()? as i64,
            ]);
            let cost = input.u64()?;
            if !catalog.flow.contains_key(&id) || cost == 0 || weights.insert(id, cost).is_some() {
                return Err("invalid indexed geometry endpoint owner".into());
            }
            sites.push(Generator3 {
                id,
                position,
                winding,
            });
        }
        input.finish()?;
        time += step;
    }
    Ok(())
}
