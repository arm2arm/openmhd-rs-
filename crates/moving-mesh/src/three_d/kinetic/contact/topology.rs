//! Exhaustive owner-cell face presence on a checked affine halfspace path.
mod enclosure;
use super::{
    KineticCell3, KineticCellPath3, OwnerConstraint3,
    predicates::{KineticHalfspaces3, KineticPredicate3, PlaneColumn3},
};
use crate::three_d::{
    GeometryError3,
    kinetic::{CircuitRoots3, DyadicRoot3, Result},
};
use std::{
    cmp::Ordering,
    collections::{BTreeMap, BTreeSet},
};

/// Bounds for one exhaustive owner path, after the image inventory check.
/// Root occurrences count every predicate separately, including simultaneous roots.
#[derive(Clone, Copy, Debug)]
pub struct FaceTopologyLimits3 {
    pub fraction_bits: u8,
    pub max_minors: usize,
    pub max_root_occurrences: usize,
    pub max_basis_checks: usize,
}

#[derive(Debug)]
pub struct TopologyRootMember3 {
    pub rows: Vec<OwnerConstraint3>,
    pub columns: Vec<PlaneColumn3>,
    pub predicate: KineticPredicate3,
    pub root_index: usize,
    pub root: DyadicRoot3,
    sign_slot: usize,
}

#[derive(Debug)]
pub struct FaceTopologyEvent3 {
    /// Equal endpoints denote an exact dyadic time. Otherwise the root is
    /// strictly inside this open bracket on the common fractional scale.
    pub bounds: [u64; 2],
    pub members: Vec<TopologyRootMember3>,
    pub positive_faces: BTreeSet<OwnerConstraint3>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct FacePresenceComponent3 {
    /// Indices into the path's event array, including the two macro endpoints.
    pub start: usize,
    pub end: usize,
    pub start_positive: bool,
    pub end_positive: bool,
}

#[derive(Debug)]
pub struct OwnerFaceTopology3 {
    pub(super) fraction_bits: u8,
    pub(super) duration: f64,
    pub minor_count: usize,
    pub persistent_minors: usize,
    pub basis_checks: usize,
    pub(super) events: Vec<FaceTopologyEvent3>,
    pub(super) components: BTreeMap<OwnerConstraint3, Vec<FacePresenceComponent3>>,
}

impl OwnerFaceTopology3 {
    pub fn fraction_bits(&self) -> u8 {
        self.fraction_bits
    }

    pub fn events(&self) -> &[FaceTopologyEvent3] {
        &self.events
    }

    pub fn components(&self) -> &BTreeMap<OwnerConstraint3, Vec<FacePresenceComponent3>> {
        &self.components
    }

    /// The indexed pairer uses completed positive components. For each
    /// endpoint keep its isolator and the same algebraic authority that the
    /// full event uses for root comparisons.
    pub(crate) fn retain_component_endpoints(mut self) -> Self {
        let mut used = vec![false; self.events.len()];
        for component in self.components.values().flatten() {
            used[component.start] = true;
            used[component.end] = true;
        }

        let old_events = std::mem::take(&mut self.events);
        let mut renumber = vec![0; old_events.len()];
        for (i, mut event) in old_events.into_iter().enumerate() {
            if !used[i] {
                continue;
            }
            renumber[i] = self.events.len();
            event.positive_faces.clear();
            if event.bounds[0] == event.bounds[1] {
                event.members = Vec::new();
            } else {
                event.members.truncate(1);
                event.members.shrink_to_fit();
            }
            self.events.push(event);
        }
        for component in self.components.values_mut().flatten() {
            component.start = renumber[component.start];
            component.end = renumber[component.end];
        }
        self
    }
}

impl KineticCellPath3 {
    /// Classify positive-area faces at every root and on every open sign cell.
    ///
    /// The complete finite inventory is already checked by the path constructor.
    /// This reference enumerates all orders of minors of [a_x,a_y,a_z,b].
    /// Roots of different predicates in one bin are ordered algebraically.
    pub fn face_topology(&self, limits: FaceTopologyLimits3) -> Result<OwnerFaceTopology3> {
        self.classify_topology(limits, MinorScope::Exhaustive)
    }

    fn classify_topology(
        &self,
        limits: FaceTopologyLimits3,
        scope: MinorScope,
    ) -> Result<OwnerFaceTopology3> {
        limits.validate()?;
        let count = minor_count(self.indices.len(), limits.max_minors)?;
        let halfspaces = self.predicate_rows(1.0)?;
        let keys: Vec<_> = halfspaces.constraints().collect();
        let mut inventory = MinorInventory::new(&keys, count);
        let mut roots = Vec::new();
        enumerate_minors(&halfspaces, &mut inventory, &mut roots, limits, scope)?;
        let mut events = event_batches(roots, limits.fraction_bits)?;
        let mut remaining = limits.max_basis_checks;
        let components = inventory.classify(&mut events, &mut remaining)?;
        Ok(OwnerFaceTopology3 {
            fraction_bits: limits.fraction_bits,
            duration: self.duration,
            minor_count: inventory.first_open_signs.len(),
            persistent_minors: inventory.persistent_minors,
            basis_checks: limits.max_basis_checks - remaining,
            events,
            components,
        })
    }
}

impl FaceTopologyLimits3 {
    fn validate(self) -> Result<()> {
        if !(1..=60).contains(&self.fraction_bits)
            || self.max_minors == 0
            || self.max_root_occurrences == 0
            || self.max_basis_checks == 0
        {
            return Err(GeometryError3::ResourceLimit("owner topology limits"));
        }
        Ok(())
    }
}

impl KineticCellPath3 {
    // When the exact fixed-support proof succeeds, each positive facet is
    // present throughout. Unrelated minor roots need no physical stage.
    pub(crate) fn face_components(
        &self,
        limits: FaceTopologyLimits3,
    ) -> Result<OwnerFaceTopology3> {
        limits.validate()?;
        let initial = self.at(0, 0)?;
        if !self.fixed_vertex_supports(&initial)? {
            let reduced = self.restrict_to_possible_contacts(&initial)?;
            let path = reduced.as_ref().unwrap_or(self);
            if minor_count(path.rows.len(), limits.max_minors).is_ok() {
                return path.classify_topology(limits, MinorScope::FaceBases);
            }
            let narrower = path.restrict_by_swept_enclosures(limits.max_minors)?;
            return narrower
                .as_ref()
                .unwrap_or(path)
                .classify_topology(limits, MinorScope::FaceBases);
        }
        let faces: BTreeSet<_> = self
            .indices
            .iter()
            .filter(|(_, row)| initial.facets.contains(row))
            .map(|(&key, _)| key)
            .collect();
        let endpoints = [0, 1u64 << limits.fraction_bits];
        let events = endpoints
            .into_iter()
            .map(|tag| FaceTopologyEvent3 {
                bounds: [tag; 2],
                members: Vec::new(),
                positive_faces: faces.clone(),
            })
            .collect();
        let components = faces
            .into_iter()
            .map(|key| {
                (
                    key,
                    vec![FacePresenceComponent3 {
                        start: 0,
                        end: 1,
                        start_positive: true,
                        end_positive: true,
                    }],
                )
            })
            .collect();
        Ok(OwnerFaceTopology3 {
            fraction_bits: limits.fraction_bits,
            duration: self.duration,
            minor_count: 0,
            persistent_minors: 0,
            basis_checks: 0,
            events,
            components,
        })
    }
}

impl KineticCellPath3 {
    /// An outer cell uses the six enclosing planes and every initial facet.
    /// A discarded plane is strictly inactive even on that larger cell
    /// throughout the path. Since each slack is affine in position, testing
    /// all certified outer vertices suffices. Persistent contacts are retained.
    fn restrict_to_possible_contacts(&self, initial: &KineticCell3<'_>) -> Result<Option<Self>> {
        let mut keep: BTreeSet<_> = (0..6).chain(initial.facets.iter().copied()).collect();
        if keep.len() == self.rows.len() {
            return Ok(None);
        }
        let outer = self.subset(&keep);
        let boundary = outer.at(0, 0)?;
        if !outer.fixed_vertex_supports(&boundary)? {
            return Ok(None);
        }
        let mut by_row: Vec<_> = outer
            .indices
            .iter()
            .map(|(&key, &row)| (row, key))
            .collect();
        by_row.sort_unstable_by_key(|&(row, _)| row);
        let full = self.predicate_rows(1.0)?;
        for vertex in &boundary.vertices {
            let basis = full.vertex_basis(vertex.defining.map(|row| by_row[row].1))?;
            let sign = basis.determinant.sign_at_dyadic(0, 0)?;
            for (&key, &row) in &self.indices {
                if !keep.contains(&row) && basis.slack(key)?.strict_sign(0, 1, 0)? != sign {
                    keep.insert(row);
                }
            }
        }
        Ok((keep.len() < self.rows.len()).then(|| self.subset(&keep)))
    }

    fn subset(&self, keep: &BTreeSet<usize>) -> Self {
        let remap: BTreeMap<_, _> = keep
            .iter()
            .enumerate()
            .map(|(i, &source)| (source, i))
            .collect();
        let indices = self
            .indices
            .iter()
            .filter_map(|(&key, source)| remap.get(source).map(|&row| (key, row)))
            .collect();
        let rows = keep
            .iter()
            .map(|&source| self.rows[source].clone())
            .collect();
        Self {
            duration: self.duration,
            owner: self.owner,
            boundary: self.boundary,
            width: self.width.clone(),
            sites: self.sites.clone(),
            rows,
            indices,
        }
    }
}

/// Number of square subdeterminants, with orders 1 through 4.
fn minor_count(planes: usize, limit: usize) -> Result<usize> {
    let overflow = GeometryError3::ResourceLimit("owner topology minor inventory");
    let mut total = 0usize;
    let mut row_choices = 1usize;
    for (i, column_choices) in [4, 6, 4, 1].into_iter().enumerate() {
        row_choices = row_choices
            .checked_mul(planes - i)
            .ok_or(overflow.clone())?
            / (i + 1);
        total = total
            .checked_add(
                row_choices
                    .checked_mul(column_choices)
                    .ok_or(overflow.clone())?,
            )
            .ok_or(overflow.clone())?;
        if total > limit {
            return Err(overflow);
        }
    }
    Ok(total)
}

#[derive(Default)]
struct PhaseVertices {
    by_basis: BTreeMap<[usize; 3], Vec<usize>>,
    by_active_set: BTreeMap<Vec<usize>, usize>,
}

impl PhaseVertices {
    fn replace(&mut self, basis: [usize; 3], active: Option<Vec<usize>>) -> Result<()> {
        if self.by_basis.get(&basis) == active.as_ref() {
            return Ok(());
        }
        if let Some(previous) = self.by_basis.remove(&basis) {
            let count =
                self.by_active_set
                    .get_mut(&previous)
                    .ok_or(GeometryError3::InvalidTopology(
                        "missing cached kinetic vertex",
                    ))?;
            *count -= 1;
            if *count == 0 {
                self.by_active_set.remove(&previous);
            }
        }
        if let Some(next) = active {
            *self.by_active_set.entry(next.clone()).or_default() += 1;
            self.by_basis.insert(basis, next);
        }
        Ok(())
    }

    fn positive_faces(&self, keys: &[OwnerConstraint3]) -> Result<BTreeSet<OwnerConstraint3>> {
        if self.by_active_set.len() < 4 {
            return Err(GeometryError3::InvalidTopology(
                "owner path cell lost dimension",
            ));
        }
        let mut incidences = vec![Vec::new(); keys.len()];
        for (vertex, active) in self.by_active_set.keys().enumerate() {
            for &plane in active {
                incidences[plane].push(vertex);
            }
        }
        let mut face_vertices = BTreeSet::new();
        let mut positive = BTreeSet::new();
        for (key, vertices) in keys.iter().zip(incidences) {
            // Three different extreme vertices cannot be collinear. Each
            // supporting plane with at least three has a positive-area face.
            if vertices.len() >= 3 {
                if !face_vertices.insert(vertices) {
                    return Err(GeometryError3::InvalidTopology(
                        "ambiguous positive kinetic face",
                    ));
                }
                positive.insert(*key);
            }
        }
        Ok(positive)
    }
}

struct MinorInventory<'a> {
    keys: &'a [OwnerConstraint3],
    normal_triples: BTreeMap<[usize; 3], usize>,
    augmented_quads: BTreeMap<[usize; 4], usize>,
    first_open_signs: Vec<i8>,
    persistent_minors: usize,
}

impl<'a> MinorInventory<'a> {
    fn new(keys: &'a [OwnerConstraint3], count: usize) -> Self {
        Self {
            keys,
            normal_triples: BTreeMap::new(),
            augmented_quads: BTreeMap::new(),
            first_open_signs: Vec::with_capacity(count),
            persistent_minors: 0,
        }
    }

    fn basis_vertex(
        &self,
        basis: [usize; 3],
        signs: &[i8],
        remaining: &mut usize,
    ) -> Result<Option<Vec<usize>>> {
        // Charge an upper bound for each basis evaluation before touching it.
        *remaining = remaining
            .checked_sub(self.keys.len())
            .ok_or(GeometryError3::ResourceLimit("owner topology basis checks"))?;
        let orientation = signs[self.normal_triples[&basis]];
        if orientation == 0 {
            return Ok(None);
        }
        let mut active = Vec::new();
        for peer in 0..self.keys.len() {
            if basis.contains(&peer) {
                active.push(peer);
                continue;
            }
            let [a, b, c] = basis;
            let mut quad = [a, b, c, peer];
            quad.sort_unstable();
            // Move j from [T,j] into canonical row order. The oriented
            // augmented determinant is the Cramer slack numerator.
            let odd = basis.iter().filter(|&&row| row > peer).count() % 2 == 1;
            let det = if odd { -orientation } else { orientation };
            let slack = signs[self.augmented_quads[&quad]] * det;
            if slack < 0 {
                return Ok(None);
            }
            if slack == 0 {
                active.push(peer);
            }
        }
        Ok(Some(active))
    }

    fn changed_bases(&self, event: &FaceTopologyEvent3) -> Result<BTreeSet<[usize; 3]>> {
        use PlaneColumn3::{X, Y, Z};
        let index = |key| {
            self.keys.binary_search(key).map_err(|_| {
                GeometryError3::InvalidTopology("root uses an unknown owner constraint")
            })
        };
        let mut bases = BTreeSet::new();
        for member in &event.members {
            match member.rows.as_slice() {
                [a, b, c] if member.columns == [X, Y, Z] => {
                    bases.insert([index(a)?, index(b)?, index(c)?]);
                }
                [a, b, c, d] => {
                    let [a, b, c, d] = [index(a)?, index(b)?, index(c)?, index(d)?];
                    bases.extend([[a, b, c], [a, b, d], [a, c, d], [b, c, d]]);
                }
                _ => {}
            }
        }
        Ok(bases)
    }

    fn classify(
        &self,
        events: &mut [FaceTopologyEvent3],
        remaining: &mut usize,
    ) -> Result<BTreeMap<OwnerConstraint3, Vec<FacePresenceComponent3>>> {
        let last = events.len() - 1;
        let mut signs = self.first_open_signs.clone();
        let mut vertices = PhaseVertices::default();
        let mut left = BTreeSet::new();
        let mut active = BTreeMap::new();
        let mut components: BTreeMap<_, Vec<_>> = BTreeMap::new();
        for (index, event) in events.iter_mut().enumerate() {
            let touched = self.changed_bases(event)?;
            let previous: Vec<_> = event
                .members
                .iter()
                .map(|root| std::mem::replace(&mut signs[root.sign_slot], 0))
                .collect();
            // At zero, build every basis with all endpoint roots set to zero.
            // Thereafter only the listed Cramer polynomials can change a basis.
            if index == 0 {
                for &basis in self.normal_triples.keys() {
                    vertices.replace(basis, self.basis_vertex(basis, &signs, remaining)?)?;
                }
            } else {
                for &basis in &touched {
                    vertices.replace(basis, self.basis_vertex(basis, &signs, remaining)?)?;
                }
            }
            let at = vertices.positive_faces(self.keys)?;
            for (root, sign) in event.members.iter().zip(previous) {
                signs[root.sign_slot] = if index > 0 && root.root.multiplicity % 2 == 1 {
                    -sign
                } else {
                    sign
                };
            }
            let right = if index == last {
                BTreeSet::new()
            } else {
                for basis in touched {
                    vertices.replace(basis, self.basis_vertex(basis, &signs, remaining)?)?;
                }
                vertices.positive_faces(self.keys)?
            };
            if at
                .iter()
                .any(|key| !left.contains(key) && !right.contains(key))
            {
                return Err(GeometryError3::InvalidTopology(
                    "isolated positive kinetic face",
                ));
            }
            for key in &left {
                if !(at.contains(key) && right.contains(key)) {
                    let (start, start_positive) = active.remove(key).ok_or(
                        GeometryError3::InvalidTopology("missing open face component"),
                    )?;
                    components
                        .entry(*key)
                        .or_default()
                        .push(FacePresenceComponent3 {
                            start,
                            end: index,
                            start_positive,
                            end_positive: at.contains(key),
                        });
                }
            }
            for key in &right {
                if !(at.contains(key) && left.contains(key)) {
                    active.insert(*key, (index, at.contains(key)));
                }
            }
            event.positive_faces = at;
            left = right;
        }
        Ok(components)
    }
}

#[derive(Clone, Copy)]
enum MinorScope {
    Exhaustive,
    FaceBases,
}

fn enumerate_minors(
    halfspaces: &KineticHalfspaces3,
    inventory: &mut MinorInventory<'_>,
    roots: &mut Vec<TopologyRootMember3>,
    limits: FaceTopologyLimits3,
    scope: MinorScope,
) -> Result<()> {
    use PlaneColumn3::{Offset, X, Y, Z};
    let n = inventory.keys.len();
    let all_columns = [X, Y, Z, Offset];
    let mut normal_polynomials = Vec::new();
    // A vertex basis changes rank at a normal triple's zero. Its
    // feasibility and active rows change at zeros of the corresponding
    // augmented quadruples (Cramer slack numerators). These are all the
    // signs consumed by the phase sweep for positive-area facets.
    let masks = (1_u8..16)
        .filter(|mask| matches!(scope, MinorScope::Exhaustive) || matches!(*mask, 0b0111 | 0b1111));
    for order in 1..=4 {
        let columns_for_order: Vec<_> = masks
            .clone()
            .filter(|mask| mask.count_ones() as usize == order)
            .collect();
        if columns_for_order.is_empty() {
            continue;
        }
        let mut row_indices: Vec<_> = (0..order).collect();
        loop {
            let rows: Vec<_> = row_indices.iter().map(|&i| inventory.keys[i]).collect();
            for &mask in &columns_for_order {
                let slot = inventory.first_open_signs.len();
                if mask == 0b0111 {
                    inventory
                        .normal_triples
                        .insert([row_indices[0], row_indices[1], row_indices[2]], slot);
                }
                if mask == 0b1111 {
                    inventory.augmented_quads.insert(
                        [
                            row_indices[0],
                            row_indices[1],
                            row_indices[2],
                            row_indices[3],
                        ],
                        slot,
                    );
                }
                let columns: Vec<_> = all_columns
                    .into_iter()
                    .enumerate()
                    .filter(|(i, _)| mask & (1 << i) != 0)
                    .map(|(_, column)| column)
                    .collect();
                let predicate = match (scope, row_indices.as_slice()) {
                    (MinorScope::FaceBases, &[_, _, _]) => {
                        let normal = halfspaces.minor(&rows, &columns)?;
                        // In the indexed path the first slots are exactly the
                        // normal triples in this order. Keep their unscaled
                        // polynomials for the subsequent offset expansions.
                        debug_assert_eq!(normal_polynomials.len(), slot);
                        normal_polynomials.push(normal.clone());
                        normal
                    }
                    (MinorScope::FaceBases, &[a, b, c, d]) => {
                        let triples = [[b, c, d], [a, c, d], [a, b, d], [a, b, c]];
                        halfspaces.augmented_minor_from_normals(
                            [a, b, c, d].map(|i| inventory.keys[i]),
                            triples.map(|triple| {
                                &normal_polynomials[inventory.normal_triples[&triple]]
                            }),
                        )?
                    }
                    _ => halfspaces.minor(&rows, &columns)?,
                };
                if predicate.coefficients().next().is_none() {
                    inventory.persistent_minors += 1;
                    inventory.first_open_signs.push(0);
                    continue;
                }
                let sign = predicate.strict_sign(0, 1, 0)?;
                if sign != 0 {
                    inventory.first_open_signs.push(sign);
                    continue;
                }
                let CircuitRoots3::Isolated {
                    first_open_sign,
                    roots: isolated,
                    ..
                } = predicate.roots(limits.fraction_bits)?
                else {
                    return Err(GeometryError3::InvalidTopology("nonzero persistent minor"));
                };
                if isolated.len() > limits.max_root_occurrences - roots.len() {
                    return Err(GeometryError3::ResourceLimit(
                        "owner topology root occurrences",
                    ));
                }
                inventory.first_open_signs.push(first_open_sign);
                roots.extend(isolated.into_iter().enumerate().map(|(root_index, root)| {
                    TopologyRootMember3 {
                        rows: rows.clone(),
                        columns: columns.clone(),
                        predicate: predicate.clone(),
                        root_index,
                        root,
                        sign_slot: slot,
                    }
                }));
            }
            let Some(i) = (0..order).rfind(|&i| row_indices[i] < n - order + i) else {
                break;
            };
            row_indices[i] += 1;
            for k in i + 1..order {
                row_indices[k] = row_indices[k - 1] + 1;
            }
        }
    }
    Ok(())
}

fn event_batches(mut roots: Vec<TopologyRootMember3>, bits: u8) -> Result<Vec<FaceTopologyEvent3>> {
    roots.sort_unstable_by_key(|r| (r.root.lower, r.root.upper, r.sign_slot));
    let event = |bounds| FaceTopologyEvent3 {
        bounds,
        members: Vec::new(),
        positive_faces: BTreeSet::new(),
    };
    let mut events = vec![event([0, 0])];
    let mut first_in_bin = 0;
    'roots: for root in roots {
        let bounds = [root.root.lower, root.root.upper];
        if events.last().unwrap().bounds != bounds {
            first_in_bin = events.len();
            events.push(event(bounds));
            events.last_mut().unwrap().members.push(root);
            continue;
        }
        if bounds[0] == bounds[1] {
            events.last_mut().unwrap().members.push(root);
            continue;
        }
        // Open brackets may contain several roots of different predicates.
        // Merge only after exact equality and preserve the order of every
        // distinct event for the sign sweep.
        let mut lower = first_in_bin;
        let mut upper = events.len();
        while lower < upper {
            let middle = lower + (upper - lower) / 2;
            let authority = &events[middle].members[0].predicate;
            match root
                .predicate
                .compare_roots_in_bin(authority, bounds, bits)?
            {
                Ordering::Less => upper = middle,
                Ordering::Greater => lower = middle + 1,
                Ordering::Equal => {
                    events[middle].members.push(root);
                    continue 'roots;
                }
            }
        }
        let mut distinct = event(bounds);
        distinct.members.push(root);
        events.insert(lower, distinct);
    }
    let end = [1_u64 << bits; 2];
    if events.last().unwrap().bounds != end {
        events.push(event(end));
    }
    Ok(events)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{Boundary3, Domain3, Generator3, Image3};
    use galaxy_types::{CellId, EntityId};

    #[test]
    fn groups_simultaneous_events_and_orders_distinct_roots_in_one_enclosure() {
        let domain = Domain3 {
            anchor: [-2.; 3],
            width: [4.; 3],
            boundary: Boundary3::Bounded,
        };
        let [owner, a, b] = [1, 2, 3].map(|i| CellId::new(EntityId::new(1, i)));
        let sites = [
            Generator3 {
                id: owner,
                position: [2.0_f64.powi(-66), 0., 0.],
                winding: Image3::ZERO,
            },
            Generator3 {
                id: a,
                position: [0.25, 0.25, 0.],
                winding: Image3::ZERO,
            },
            Generator3 {
                id: b,
                position: [0.5, -0.25, 0.],
                winding: Image3::ZERO,
            },
        ];
        let path = KineticCellPath3::new(
            domain,
            [0.; 3],
            &sites,
            &[[0.; 3], [-0.75, 0., 0.], [-1.5, 0., 0.]],
            owner,
            1.,
            16,
        )
        .unwrap();
        let halfspaces = path.predicate_rows(1.).unwrap();
        // a meets the owner's x coordinate first. The same predicate in two
        // slots models a simultaneous root with separate sign-sweep entries.
        let roots: Vec<_> = [b, a, a]
            .into_iter()
            .enumerate()
            .map(|(sign_slot, peer)| {
                let rows = vec![OwnerConstraint3::Neighbour(peer, Image3::ZERO)];
                let columns = vec![PlaneColumn3::X];
                let predicate = halfspaces.minor(&rows, &columns).unwrap();
                let CircuitRoots3::Isolated { roots, .. } = predicate.roots(60).unwrap() else {
                    panic!("expected an isolated crossing");
                };
                assert_eq!(roots.len(), 1);
                TopologyRootMember3 {
                    rows,
                    columns,
                    predicate,
                    root_index: 0,
                    root: roots[0],
                    sign_slot,
                }
            })
            .collect();
        assert_eq!(roots[0].root, roots[1].root);
        let events = event_batches(roots, 60).unwrap();
        assert_eq!(events.len(), 4);
        assert!(events[0].members.is_empty() && events[3].members.is_empty());
        assert_eq!(events[1].bounds, events[2].bounds);
        assert_eq!(
            events[1]
                .members
                .iter()
                .map(|row| row.sign_slot)
                .collect::<Vec<_>>(),
            [1, 2]
        );
        assert_eq!(events[2].members[0].sign_slot, 0);
    }
}
