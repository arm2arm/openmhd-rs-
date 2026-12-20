//! Separate periodic bisectors from the owner box over a whole step.
//! A kinetic path needs the retained images in order. Only the public
//! audit also needs all eight minimum-time labels of an excluded image.
use super::*;

pub(in super::super) struct Active {
    pub peer: CellId,
    pub drift: Point,
    pub images: Vec<(Image3, Box<Point>)>,
}

pub(in super::super) fn path_planes(
    domain: Domain3,
    wall_velocity: Vec3,
    sites: &[Generator3],
    velocities: &[Vec3],
    owner: CellId,
    dt: f64,
    max_planes: usize,
) -> Result<Vec<Active>> {
    Ok(inventory(
        domain,
        wall_velocity,
        sites,
        velocities,
        owner,
        dt,
        max_planes,
        |g| g.active(),
    )?
    .0)
}

struct Axis {
    image: i64,
    start: D,
    floor: D,
}

// The distance from the segment [a,a+u] to 0, squared. No division,
// rounding or tolerance. A zero endpoint or sign change gives zero.
fn distance_squared(a: &D, u: &D) -> Result<D> {
    let b = a.add(u)?;
    if a.sign() != b.sign() {
        return Ok(D::zero());
    }
    let near = if a.sign() == u.sign() { a } else { &b };
    near.mul(near)
}

impl Group<'_> {
    fn axis(&self, k: usize) -> Result<Vec<Axis>> {
        let length = &self.width[k];
        let h = length.half();
        let h2 = h.mul(&h)?;
        (self.lower.0[k]..=self.upper.0[k])
            .map(|image| {
                let start = self.start[k].add(&exact_image(image).mul(length)?)?;
                let a = distance_squared(&start.sub(&h)?, &self.drift[k])?;
                let b = distance_squared(&start.add(&h)?, &self.drift[k])?;
                let minimum = if a.cmp(&b)? == Ordering::Less { a } else { b };
                let floor = minimum.sub(&h2)?;
                Ok(Axis {
                    image,
                    start,
                    floor,
                })
            })
            .collect()
    }

    fn active(self) -> Result<Active> {
        let mut images = Vec::new();
        // Keep bounded walls and all own-image aliases on the audited
        // path. Bound temporary storage even for very elongated domains.
        let small = (0..3).all(|k| self.lower.0[k].abs_diff(self.upper.0[k]) < 64);
        if self.periodic && self.peer != self.owner && small {
            let x = self.axis(0)?;
            let y = self.axis(1)?;
            let z = self.axis(2)?;
            // For relative separation d, twice the corner slack is
            // sum_k (d_k² ± L_k d_k). Complete each square at ±L_k/2.
            // Minimizing first over time and sign on each axis gives a
            // lower bound on every common-time sum. A strictly positive
            // bound excludes a contact and also excludes d=0. All other
            // images retain the exact collision and eight-corner tests.
            for i in &x {
                for j in &y {
                    let threshold = i.floor.add(&j.floor)?.neg();
                    for k in &z {
                        if k.floor.cmp(&threshold)? == Ordering::Greater {
                            continue;
                        }
                        let start = [i.start.clone(), j.start.clone(), k.start.clone()];
                        if matches!(self.decide(&start)?, PlaneDecision3::Candidate { .. }) {
                            images.push((Image3([i.image, j.image, k.image]), Box::new(start)));
                        }
                    }
                }
            }
        } else {
            for (image, decision) in self.audit()?.images() {
                if matches!(
                    decision,
                    PlaneDecision3::Candidate { .. }
                        | PlaneDecision3::Bounded
                        | PlaneDecision3::SelfContact { .. }
                ) {
                    images.push((image, Box::new(self.shifted(image)?)));
                }
            }
        }
        Ok(Active {
            peer: self.peer,
            drift: self.drift,
            images,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::EntityId;

    fn id(n: u64) -> CellId {
        CellId::new(EntityId::new(9, n))
    }

    fn site(n: u64, p: Vec3, winding: [i64; 3]) -> Generator3 {
        Generator3 {
            id: id(n),
            position: p,
            winding: Image3(winding),
        }
    }

    fn check(g: Group<'_>) -> Result<usize> {
        let all = g.audit()?;
        let expected = all
            .images()
            .filter_map(|(im, kind)| {
                matches!(
                    kind,
                    PlaneDecision3::Bounded
                        | PlaneDecision3::SelfContact { .. }
                        | PlaneDecision3::Candidate { .. }
                )
                .then_some(im)
            })
            .map(|im| Ok((im, g.shifted(im)?)))
            .collect::<Result<Vec<_>>>()?;
        let drift = g.drift.clone();
        let short = g.active()?;
        assert_eq!(all.neighbour, short.peer);
        for (x, y) in short.drift.iter().zip(drift) {
            assert_eq!(x.cmp(&y)?, Ordering::Equal);
        }
        assert_eq!(expected.len(), short.images.len());
        for ((key, point), (actual, stored)) in expected.iter().zip(&short.images) {
            assert_eq!(key, actual);
            for (x, y) in point.iter().zip(stored.iter()) {
                assert_eq!(x.cmp(y)?, Ordering::Equal);
            }
        }
        Ok(all.decisions.len())
    }

    #[test]
    fn path_planes_match_full_masks_for_winding_motion_and_raw_caps() -> Result<()> {
        let mut sites = [
            site(3, [0.25, 0.25, 0.5], [1, -3, 2]),
            site(1, [0.75, 0.5, 0.625], [-2, 1, -1]),
            site(2, [0.375, 0.125, 0.9], [0, 2, 3]),
        ];
        let mut domain = Domain3 {
            anchor: [0.; 3],
            width: [1., 0.75, 1.25],
            boundary: Boundary3::Periodic,
        };
        for velocities in [
            [[1.25, -0.5, 0.125], [-0.5, 1.25, 0.], [0.25, 0.5, -1.]],
            [[0.25, 0.375, 1.]; 3],
        ] {
            for s in &sites {
                let (counts, _) = inventory(
                    domain,
                    [0.; 3],
                    &sites,
                    &velocities,
                    s.id,
                    0.375,
                    10_000,
                    check,
                )?;
                let used = counts.iter().sum::<usize>();
                assert!(used > 100);
                assert!(matches!(
                    path_planes(domain, [0.; 3], &sites, &velocities, s.id, 0.375, used - 1),
                    Err(GeometryError3::ResourceLimit(
                        "continuous path image inventory"
                    ))
                ));
            }
        }
        domain.boundary = Boundary3::Bounded;
        for s in &mut sites {
            s.winding = Image3::ZERO;
        }
        inventory(
            domain,
            [0.; 3],
            &sites,
            &[[0.; 3]; 3],
            id(1),
            0.25,
            8,
            check,
        )?;
        domain.boundary = Boundary3::Periodic;
        domain.width[0] = 0.0625;
        for s in &mut sites {
            s.position[0] /= 16.;
        }
        inventory(
            domain,
            [0.; 3],
            &sites,
            &[[0.; 3]; 3],
            id(1),
            0.25,
            30_000,
            check,
        )?;
        Ok(())
    }

    #[test]
    fn path_planes_keep_exact_endpoint_equality_and_detect_interior_collision() -> Result<()> {
        let width = [D::one(), D::one(), D::one()];
        let one = 1_f64.to_bits();
        for (x, v, count) in [
            (f64::from_bits(one + 1), 0., 0),
            (1., 0., 1),
            (f64::from_bits(one - 1), 0., 1),
            (1.5, -0.5, 1),
            (1., 0.5, 1),
        ] {
            let g = Group {
                owner: id(1),
                peer: id(2),
                periodic: true,
                width: &width,
                lower: Image3::ZERO,
                upper: Image3::ZERO,
                count: 1,
                start: [x, 0., 0.].map(D::from_f64),
                drift: [v, 0., 0.].map(D::from_f64),
                speed_square: D::from_f64(v * v),
            };
            assert_eq!(usize::from(g.audit()?.decisions[0].kept()), count);
            assert_eq!(g.active()?.images.len(), count);
        }
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = [
            site(1, [0.25, 0.5, 0.5], [0; 3]),
            site(2, [0.75, 0.5, 0.5], [0; 3]),
        ];
        let speeds = [[0.5, 0., 0.], [-0.5, 0., 0.]];
        let error =
            owner_plane_inventory3(domain, [0.; 3], &sites, &speeds, id(1), 1., 2000).unwrap_err();
        assert_eq!(
            error,
            GeometryError3::CoincidentGenerators {
                first: id(1),
                second: id(2)
            }
        );
        assert_eq!(
            path_planes(domain, [0.; 3], &sites, &speeds, id(1), 1., 2000).err(),
            Some(error)
        );
        Ok(())
    }
}
