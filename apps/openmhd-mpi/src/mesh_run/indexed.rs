use super::{MpiLayout, Result, partition, save};
use galaxy_types::CellId;
use mhd_parallel::{layout::Layout, partition::Partition};
use moving_mesh::three_d::{
    Domain3, Generator3, HalfSpaceOracle3, ValidatedGeometry3, generator_endpoints3, motion_io,
};
use std::{collections::BTreeMap, io::Write, path::Path, time::Instant};

struct IndexedExport {
    domain: Domain3,
    sites: Vec<Generator3>,
    prescribed: BTreeMap<CellId, [f64; 3]>,
    weights: BTreeMap<CellId, u64>,
    mesh: Vec<u8>,
    loads: Vec<u8>,
    time: f64,
}

impl IndexedExport {
    fn read(path: &str) -> Result<Self> {
        let catalogue = motion_io::parse_catalog(&std::fs::read_to_string(path)?)?;
        let mut mesh = Vec::new();
        let mut loads = Vec::new();
        writeln!(mesh, "{}", motion_io::HEADER)?;
        writeln!(loads, "step,id,owner,clipping_predicates")?;
        Ok(Self {
            domain: catalogue.domain,
            sites: catalogue.generators,
            prescribed: catalogue
                .flow
                .into_iter()
                .map(|(id, gas)| (id, gas.velocity))
                .collect(),
            weights: BTreeMap::new(),
            mesh,
            loads,
            time: 0.0,
        })
    }

    fn commit(
        &mut self,
        epoch: usize,
        assembled: (ValidatedGeometry3, Vec<u64>),
        assign: &Partition,
        step: Option<f64>,
        out: &Path,
    ) -> Result<()> {
        let (geometry, work) = assembled;
        motion_io::write_epoch(&mut self.mesh, epoch, self.time, &geometry)?;
        for (cell, &cost) in geometry.cells().iter().zip(&work) {
            let id = cell.generator.id.entity();
            writeln!(self.loads, "{epoch},{id},{},{cost}", assign.owner(id)?)?;
        }
        if let Some(step) = step {
            let end = self.time + step;
            if !end.is_finite() || end <= self.time {
                return Err("invalid mesh clock".into());
            }
            self.sites = generator_endpoints3(&geometry, &self.prescribed, step)?;
            self.weights = self
                .sites
                .iter()
                .zip(work)
                .map(|(site, cost)| (site.id, cost))
                .collect();
            self.time = end;
        } else {
            std::fs::create_dir(out)?;
            save(out, "mesh.csv", &self.mesh)?;
            save(out, "ownership.csv", &self.loads)?;
        }
        Ok(())
    }
}

fn agree_export<T>(layout: &MpiLayout<'_>, local: Result<T>) -> Result<T> {
    let collective = layout.agree(if local.is_ok() {
        b"valid indexed export state"
    } else {
        b"invalid indexed export state"
    });
    let value = local?;
    collective?;
    Ok(value)
}

pub(super) fn export(layout: &MpiLayout<'_>, file: &str, steps: &[f64], out: &Path) -> Result<()> {
    let mut root = agree_export(
        layout,
        if layout.rank() == 0 {
            IndexedExport::read(file).map(Some)
        } else {
            Ok(None)
        },
    )?;
    for epoch in 0..=steps.len() {
        let assign = agree_export(
            layout,
            root.as_ref()
                .map(|state| partition(state.domain, &state.sites, &state.weights, layout))
                .transpose(),
        )?;
        let input = root
            .as_ref()
            .zip(assign.as_ref())
            .map(|(state, assign)| (state.domain, state.sites.as_slice(), assign));
        let start = Instant::now();
        let received_before = layout.bytes_received.get();
        let assembled = HalfSpaceOracle3::build_indexed_scattered_layout(input, layout)?;
        eprintln!(
            "openmhd-indexed-mesh rank={} epoch={epoch} tessellation_seconds={:.9}",
            layout.rank(),
            start.elapsed().as_secs_f64()
        );
        eprintln!(
            "openmhd-indexed-catalogue rank={} epoch={epoch} coordinates={} total={} catalogue_bytes={}",
            layout.rank(),
            assembled.local_coordinates,
            assembled.total_coordinates,
            assembled.received_catalogue_bytes
        );
        eprintln!(
            "openmhd-indexed-export rank={} epoch={epoch} assembled={} geometry_bytes={}",
            layout.rank(),
            assembled.root.is_some(),
            layout.bytes_received.get()
                - received_before
                - assembled.received_catalogue_bytes as u64
        );
        agree_export(
            layout,
            match (root.as_mut(), assembled.root, assign.as_ref()) {
                (Some(state), Some(mesh), Some(assign)) => {
                    state.commit(epoch, mesh, assign, steps.get(epoch).copied(), out)
                }
                (None, None, None) => Ok(()),
                _ => Err("inconsistent indexed export assembly".into()),
            },
        )?;
    }
    Ok(())
}
