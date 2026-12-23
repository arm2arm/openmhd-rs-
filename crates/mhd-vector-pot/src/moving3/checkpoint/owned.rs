//! Divide native parent clipping and accepted face solves across the
//! restart layout. The certificate replay and static fits are still common.
use super::*;
use parallel::{
    layout::{Exchange, Layout},
    partition::{Curve, Partition, Site},
};
use std::cell::Cell;

/// How to rebuild the last synchronized mesh before replaying local clocks.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum ParentAssembly3 {
    #[default]
    Replicated,
    /// Partition Voronoi clips and Riemann solves, preserving global scatter order.
    Distributed,
    /// Also reconstruct in serial and compare all cells, faces and magnetic rows.
    Audit,
}

#[derive(Clone, Copy, Debug)]
pub struct ParentWork3 {
    pub cells: usize,
    pub faces: usize,
    pub local_clips: usize,
    pub local_solves: usize,
    pub clips: ClipCensus3,
    pub clipping: Duration,
    pub assembly: Duration,
    pub audit: Duration,
}

fn agree<T>(layout: &dyn Exchange, value: Result<T>) -> Result<T> {
    layout.agree_bytes(&[u8::from(value.is_ok())])?;
    value
}

impl DecodedParent {
    fn placement(&self, layout: &dyn Exchange) -> Result<Vec<usize>> {
        PeriodicMhd3::validate_initial_model(self.domain, &self.model)?;
        let sites = self
            .sites
            .iter()
            .map(|g| Site {
                id: g.id.entity(),
                position: g.position,
                weight: 1,
            })
            .collect::<Vec<_>>();
        let part = Partition::with_curve(
            &sites,
            self.domain.anchor,
            self.domain.width,
            layout.rank_count(),
            layout.rank_curve(),
        )?;
        sites
            .iter()
            .map(|site| part.owner(site.id).map_err(Into::into))
            .collect()
    }
}

// There is exactly one face exchange in a keyed, unrouted stage. A rank
// failing during local preparation must still meet its peers at the same
// agreement before they can post any Riemann jobs.
struct FaceJobs<'a> {
    layout: &'a dyn Exchange,
    rank: usize,
    count: Cell<Option<usize>>,
}

impl Exchange for FaceJobs<'_> {
    fn rank_curve(&self) -> Curve {
        self.layout.rank_curve()
    }
    fn rank_count(&self) -> NonZeroUsize {
        self.layout.rank_count()
    }
    fn agree_bytes(&self, bytes: &[u8]) -> std::result::Result<(), String> {
        self.layout.agree_bytes(bytes)
    }
    fn exchange(
        &self,
        owners: &[usize],
        compute: &(dyn Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync),
    ) -> std::result::Result<Vec<Vec<u8>>, String> {
        if self
            .count
            .replace(Some(owners.iter().filter(|&&id| id == self.rank).count()))
            .is_some()
        {
            return Err("unexpected second parent flux exchange".into());
        }
        self.layout.agree_bytes(&[1])?;
        self.layout.exchange(owners, compute)
    }
}

impl PeriodicMhd3 {
    pub(in super::super) fn restore_parent<L: Layout>(
        bytes: &[u8],
        layout: &L,
        team: Option<&parallel::RankTeam>,
        mode: ParentAssembly3,
    ) -> Result<(Self, Vec<u8>, Option<ParentWork3>)> {
        layout.agree(&[match mode {
            ParentAssembly3::Replicated => 0,
            ParentAssembly3::Distributed => 1,
            ParentAssembly3::Audit => 2,
        }])?;
        if mode == ParentAssembly3::Replicated {
            let (sim, metadata) = agree(layout, Self::from_checkpoint(bytes))?;
            return Ok((sim, metadata, None));
        }
        // Never allow a mismatched native file, even one with a valid seal,
        // to select different controls or a different collective path.
        layout.agree(&mhd_io::digest(&[bytes]))?;
        let data = agree(layout, Self::decode_parent(bytes, 0.))?;
        let owners = agree(layout, data.placement(layout))?;
        let DecodedParent {
            domain,
            sites,
            velocity,
            translation,
            model,
            methods,
            saved,
            mut states,
            metadata,
            expected,
            writer: _,
        } = data;
        let start = Instant::now();
        let (support, clips) = HalfSpaceOracle3::build_supported_owned_periodic(
            domain, &sites, &owners, layout, team,
        )?;
        let clipping = start.elapsed();
        let start = Instant::now();
        let cells = sites.len();
        let faces = support.geometry().faces().len();
        let local_clips = if support.is_cartesian_product() {
            0
        } else {
            owners.iter().filter(|&&r| r == layout.rank()).count()
        };
        let prepare = || -> Result<_> {
            if support.geometry().cells().len() != cells
                || clips.owners
                    != if support.is_cartesian_product() {
                        0
                    } else {
                        cells
                    }
            {
                return Err("incomplete rebuilt parent".into());
            }
            let state = support
                .geometry()
                .cells()
                .iter()
                .zip(&sites)
                .map(|(c, site)| {
                    if c.generator.id != site.id {
                        return Err("invalid restored generator order");
                    }
                    states.remove(&site.id).ok_or("missing restored integral")
                })
                .collect::<std::result::Result<Vec<_>, _>>()?;
            let epoch = Arc::new(Epoch::from_support(
                support,
                &velocity,
                methods,
                translation,
            )?);
            let field =
                epoch.magnetic_field(model.mean_field, state.iter().map(|s| s.potential))?;
            Ok((epoch, state, field))
        };
        let (epoch, state, field) = agree(
            layout,
            match team {
                Some(t) => t.install(prepare),
                None => prepare(),
            },
        )?;
        let jobs = FaceJobs {
            layout,
            rank: layout.rank(),
            count: Cell::new(None),
        };
        let staged = Self::finish_assembly_on(
            epoch,
            velocity,
            model,
            methods,
            Some(saved),
            (state, field),
            Some(&jobs),
        );
        let Some(local_solves) = jobs.count.get() else {
            // Pair with the agreement in FaceJobs::exchange, then follow
            // the same terminal agreement as ranks that reached the call.
            let error = staged
                .err()
                .unwrap_or_else(|| "missing parent face exchange".into());
            let rejected = layout.agree(&[0]).map_err(Into::into).and(Err(error));
            return agree(layout, rejected);
        };
        let sim = agree(layout, staged)?;
        let assembly = start.elapsed();
        let start = Instant::now();
        let checked = (|| -> Result<()> {
            if sim.derived_witness() != expected {
                return Err("3D restart derived-state mismatch".into());
            }
            if mode == ParentAssembly3::Audit {
                let (serial, tag) = Self::from_checkpoint(bytes)?;
                if tag != metadata {
                    return Err("parent metadata changed".into());
                }
                sim.compare_parent(&serial)?;
            }
            Ok(())
        })();
        agree(layout, checked)?;
        let work = ParentWork3 {
            cells,
            faces,
            local_clips,
            local_solves,
            clips,
            clipping,
            assembly,
            audit: start.elapsed(),
        };
        Ok((sim, metadata, Some(work)))
    }

    fn compare_parent(&self, serial: &Self) -> Result<()> {
        let mesh = self.geometry();
        let baseline = serial.geometry();
        let rows = self.epoch.magnetic.samples();
        let reference = serial.epoch.magnetic.samples();
        if mesh.cells().len() != baseline.cells().len()
            || mesh.faces().len() != baseline.faces().len()
            || !rows.same_stencils(reference, false)
            || self.epoch.support.is_cartesian_product()
                != serial.epoch.support.is_cartesian_product()
        {
            return Err("changed parent mesh or stencil keys".into());
        }
        for (c, d) in mesh.cells().iter().zip(baseline.cells()) {
            if !same_cell(c, d) {
                return Err("changed parent cell or incidence".into());
            }
        }
        for (j, (a, b)) in mesh.faces().iter().zip(baseline.faces()).enumerate() {
            if !a.same_metrics(b)
                || !a
                    .polygon
                    .iter()
                    .map(|p| p.map(f64::to_bits))
                    .eq(b.polygon.iter().map(|p| p.map(f64::to_bits)))
                || self.epoch.support.vertex_supports(mesh.face_ref(j)?)?
                    != serial
                        .epoch
                        .support
                        .vertex_supports(baseline.face_ref(j)?)?
            {
                return Err("changed parent polygon, surface or support".into());
            }
            let key = |(i, w): (usize, f64)| (i, w.to_bits());
            if !rows
                .face_weights(j)?
                .into_iter()
                .map(key)
                .eq(reference.face_weights(j)?.into_iter().map(key))
            {
                return Err("changed parent magnetic interpolation row".into());
            }
        }
        Ok(())
    }
}

fn same_cell(a: &CellGeometry3, b: &CellGeometry3) -> bool {
    // A restart comparison always requires two complete geometries.
    let (Ok(ma), Ok(mb)) = (a.central_second_moment(), b.central_second_moment()) else {
        return false;
    };
    a.generator.id == b.generator.id
        && a.generator.winding == b.generator.winding
        && a.generator.position.map(f64::to_bits) == b.generator.position.map(f64::to_bits)
        && a.volume.to_bits() == b.volume.to_bits()
        && a.centroid_offset.map(f64::to_bits) == b.centroid_offset.map(f64::to_bits)
        && ma.map(|row| row.map(f64::to_bits)) == mb.map(|row| row.map(f64::to_bits))
        && a.surface_area.to_bits() == b.surface_area.to_bits()
        && a.bounding_radius.to_bits() == b.bounding_radius.to_bits()
        && a.minimum_generator_face_distance.to_bits()
            == b.minimum_generator_face_distance.to_bits()
        && a.incidences.len() == b.incidences.len()
        && a.incidences.iter().zip(&b.incidences).all(|(l, r)| {
            (l.face, l.sign, l.neighbour) == (r.face, r.sign, r.neighbour)
                && l.chart_translation.map(f64::to_bits) == r.chart_translation.map(f64::to_bits)
        })
}
