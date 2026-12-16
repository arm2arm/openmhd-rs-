//! Direct owner-only geometry for a periodic Cartesian product.
use super::*;

impl HalfSpaceOracle3 {
    pub(in super::super) fn try_local_product(
        domain: Domain3,
        input: &[Generator3],
        owners: &[usize],
        rank: usize,
        epoch: &[u8; 32],
    ) -> Result<Option<(LocalSupportedGeometry3, LloydCensus3)>> {
        // The collective caller verified the input order, cut and periodicity.
        let sites = checked_inputs(domain, input, Self::MAX_PRODUCT_GENERATORS)?;
        let Some(grid) = Product::identify(domain, &sites)? else {
            return Ok(None);
        };
        let mut indices = Vec::new();
        let mut cells = Vec::new();
        let mut total = Sum::default();
        for (i, &site) in sites.iter().enumerate() {
            if owners[i] == rank {
                let cell = grid.cell(i, site)?;
                total.add(cell.volume);
                indices.push(i);
                cells.push(cell);
            } else {
                // Preserve the full-domain compensated sum in original ID
                // order without allocating a remote cell or exchanging sums.
                let [x, y, z] = grid.bounds(i);
                total.add(x.width.mul(&y.width)?.mul(&z.width)?.rounded_binary64()?);
            }
        }
        let expected = domain.width[0] * domain.width[1] * domain.width[2];
        let residual = (total.get() / expected - 1.).abs();
        if !expected.is_finite() || expected <= 0. || !residual.is_finite() || residual > 1e-10 {
            return Err(GeometryError3::NumericalValidation {
                quantity: "domain volume closure",
                residual,
            });
        }

        // A positive side has a unique source in the Cartesian grid, even
        // if its canonical left cell has a higher grid address. Add a
        // negative side only when its positive source lives on another rank.
        let mut rows = Vec::with_capacity(indices.len() * 6);
        for &i in &indices {
            for axis in 0..3 {
                rows.push(grid.positive_face(i, axis, &sites, None)?);
                let mut step = [0; 3];
                step[axis] = -1;
                let (previous, _) = grid.neighbour(i, step);
                if owners[previous] != rank {
                    rows.push(grid.positive_face(previous, axis, &sites, None)?);
                }
            }
        }
        rows.sort_unstable_by_key(|(f, _)| f.key);
        let mut faces = Vec::<SharedFace3>::with_capacity(rows.len());
        let mut support = LocalSupport3 {
            planes: Vec::with_capacity(rows.len()),
            translations: Vec::with_capacity(rows.len()),
            ..Default::default()
        };
        for (face, planes) in rows {
            if faces.last().is_some_and(|last| last.key == face.key) {
                return Err(GeometryError3::InvalidTopology(
                    "duplicate local product face",
                ));
            }
            let FaceKey3::Interior { lo, hi, hi_image } = face.key else {
                return Err(GeometryError3::InvalidTopology(
                    "bounded local product face",
                ));
            };
            let id = faces.len() as u32;
            let left = face.left as usize;
            let right = face
                .right
                .ok_or(GeometryError3::InvalidTopology("incomplete product pair"))?
                as usize;
            if let Ok(i) = indices.binary_search(&left) {
                cells[i].incidences.push(FaceIncidence3 {
                    face: id,
                    sign: 1,
                    neighbour: Some((hi, hi_image)),
                    chart_translation: [0.; 3],
                });
            }
            if let Ok(i) = indices.binary_search(&right) {
                cells[i].incidences.push(FaceIncidence3 {
                    face: id,
                    sign: -1,
                    neighbour: Some((lo, hi_image.checked_neg()?)),
                    chart_translation: face.normal.map(|n| -n * (2. * face.plane_distance)),
                });
            }
            support
                .translations
                .push(face.normal.map(|n| -n * (2. * face.plane_distance)));
            faces.push(face);
            support.planes.push(FaceSupport3 { planes });
        }
        if cells.iter().any(|c| c.incidences.len() != 6) {
            return Err(GeometryError3::InvalidTopology(
                "incomplete local product cell",
            ));
        }
        let length = domain.width.into_iter().fold(0., f64::max);
        validate_shared(&mut cells, &faces, length, &mut GeometryQuality3::default())?;
        let cost = LloydCensus3 {
            global_cells: sites.len(),
            global_faces: 3 * sites.len(),
            local_cells: cells.len(),
            incident_faces: faces.len(),
            ..Default::default()
        };
        Ok(Some((
            LocalSupportedGeometry3 {
                domain,
                product: true,
                generation: *epoch,
                site_count: sites.len(),
                indices,
                cells,
                faces,
                support,
            },
            cost,
        )))
    }
}
