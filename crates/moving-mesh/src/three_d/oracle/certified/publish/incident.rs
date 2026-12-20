//! Incident ranks already have both polygons. Compare one digest per
//! peer over the same ordered faces, including all thin-face fan data.
//! No vertex positions, triangle data or vertex counts enter the gather.
use super::*;

pub(super) fn write_pair(out: &mut Encoder, right: u32, image: Image3) -> Wire<()> {
    let [x, y, z] = image.0;
    if image.0.iter().any(|k| !(-1..=1).contains(k)) {
        return Err("unrepresentable incident image".into());
    }
    out.u64(27 * u64::from(right) + ((x + 1) * 9 + (y + 1) * 3 + z + 1) as u64);
    Ok(())
}

pub(super) fn read_pair(input: &mut Decoder<'_>) -> Wire<(usize, Image3)> {
    let packed = input.u64()?;
    let right = u32::try_from(packed / 27).map_err(|_| "invalid incident owner")?;
    let code = (packed % 27) as i64;
    Ok((
        right as usize,
        Image3([code / 9 - 1, code / 3 % 3 - 1, code % 3 - 1]),
    ))
}

// Symmetry is tested on bits, not numerical equality. Preserve a
// nonsymmetric rounding difference and signed zero without conversion.
fn halves(value: &Tensor3) -> (Vec3, Vec3, bool) {
    let upper = [value[0][1], value[0][2], value[1][2]];
    let lower = [value[1][0], value[2][0], value[2][1]];
    (
        upper,
        lower,
        lower.map(f64::to_bits) == upper.map(f64::to_bits),
    )
}

pub(super) fn tensor_bytes(value: &Tensor3) -> usize {
    if halves(value).2 { 49 } else { 73 }
}

pub(super) fn write_tensor(out: &mut Encoder, value: &Tensor3) {
    let (upper, lower, same) = halves(value);
    out.boolean(same);
    out.floats(&[value[0][0], value[1][1], value[2][2]]);
    out.floats(&upper);
    if !same {
        out.floats(&lower);
    }
}

pub(super) fn read_tensor(input: &mut Decoder<'_>) -> Wire<Tensor3> {
    let same = input.boolean()?;
    let [a, b, c] = vector(input)?;
    let upper = vector(input)?;
    let [d, e, f] = if same { upper } else { vector(input)? };
    Ok([[a, upper[0], upper[1]], [d, b, upper[2]], [e, f, c]])
}

fn manifests(
    patch: &LocalSupportedGeometry3,
    cut: SupportCut<'_>,
    ranks: usize,
) -> Wire<Vec<Vec<u8>>> {
    if cut.rank >= ranks
        || patch.faces.len() != patch.support.planes.len()
        || patch.faces.len() != patch.support.translations.len()
    {
        return Err("bad incident fan inventory".into());
    }
    let mut stamps = vec![None; ranks];
    for (j, f) in patch.faces.iter().enumerate() {
        let n = mesh(f.checked_polygon())?.len();
        if n > 256
            || patch.support.planes[j].planes.len() != n
            || f.polygon.iter().flatten().any(|x| !x.is_finite())
            || f.local_fan.as_ref().is_some_and(|fan| {
                fan.offsets.len() != n
                    || fan.triangle_areas.len() != n - 2
                    || fan
                        .offsets
                        .iter()
                        .flatten()
                        .chain(&fan.centroid)
                        .any(|x| !x.is_finite())
                    || fan
                        .triangle_areas
                        .iter()
                        .any(|a| !a.is_finite() || *a <= 0.)
            })
        {
            return Err("incomplete incident fan".into());
        }
        let left = f.left as usize;
        let right = f.right.ok_or("missing periodic fan neighbour")? as usize;
        let a = *cut.owners.get(left).ok_or("invalid left fan owner")?;
        let b = *cut.owners.get(right).ok_or("invalid right fan owner")?;
        if a >= ranks || b >= ranks || (a != cut.rank && b != cut.rank) {
            return Err("misrouted incident fan".into());
        }
        if a == b {
            continue;
        }
        let other = if a == cut.rank { b } else { a };
        let prefix = stamps[other].unwrap_or(patch.generation);
        let row = face_record::<FULL>(f, patch.support.translations[j])?;
        stamps[other] = Some(digest(&[&prefix, &f.left.to_le_bytes(), &row]));
    }
    Ok(stamps
        .into_iter()
        .map(|s| s.map_or_else(Vec::new, |v| v.to_vec()))
        .collect())
}

pub(super) fn compare(
    patch: &LocalSupportedGeometry3,
    cut: SupportCut<'_>,
    layout: &dyn Exchange,
    team: Option<&RankTeam>,
) -> Wire<usize> {
    let ranks = layout.rank_count().get();
    let stamps = agree(layout, on_team(team, || manifests(patch, cut, ranks)))?;
    let incoming = agree(layout, layout.direct_messages(&stamps))?;
    agree(
        layout,
        if incoming == stamps {
            Ok(incoming.iter().map(Vec::len).sum::<usize>() + 8 * (ranks - 1))
        } else {
            Err("incident owners disagree on the published fan".into())
        },
    )
}

#[cfg(test)]
mod tests {
    use super::super::super::tests::fixture;
    use super::*;
    use mhd_parallel::layout::LocalLayout;

    #[test]
    fn exact_metric_words_preserve_images_asymmetry_and_signed_zero() -> Wire<()> {
        for x in -1..=1 {
            for y in -1..=1 {
                for z in -1..=1 {
                    let image = Image3([x, y, z]);
                    let mut e = Encoder::new();
                    write_pair(&mut e, u32::MAX, image)?;
                    let bytes = e.finish();
                    let mut d = Decoder::new(&bytes);
                    assert_eq!(read_pair(&mut d)?, (u32::MAX as usize, image));
                    d.finish()?;
                }
            }
        }
        for low in [-0., 0., 1.0e-24] {
            let t = [[1., -0., 2.], [low, 3., 4.], [2., 4., 5.]];
            let mut out = Encoder::new();
            write_tensor(&mut out, &t);
            let bytes = out.finish();
            let mut d = Decoder::new(&bytes);
            let decoded = read_tensor(&mut d)?;
            d.finish()?;
            assert_eq!(
                decoded.map(|r| r.map(f64::to_bits)),
                t.map(|r| r.map(f64::to_bits))
            );
            assert_eq!(bytes.len(), if low.is_sign_negative() { 49 } else { 73 });
        }
        Ok(())
    }

    #[test]
    fn incident_manifest_rejects_bad_routing_and_changed_vertices() -> Wire<()> {
        let (domain, sites) = fixture();
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let layout = LocalLayout(NonZeroUsize::MIN);
        let pair = cloud
            .clipping(true)
            .paired(&[77; 32], &[0; 8], 0, &layout, None, false)?
            .unwrap();
        let mut patch = pair.patch;
        let mut owners = [0; 8];
        let index = patch
            .faces
            .iter()
            .position(|f| f.right != Some(f.left))
            .unwrap();
        let right = patch.faces[index].right.unwrap() as usize;
        owners[right] = 1;
        // The complete local fixture includes faces not touching the
        // selected pair. Isolate a single boundary between the two ranks.
        patch.faces.swap(0, index);
        patch.support.translations.swap(0, index);
        patch.support.planes.swap(0, index);
        patch.faces.truncate(1);
        patch.support.translations.truncate(1);
        patch.support.planes.truncate(1);
        let stamp = |p: &LocalSupportedGeometry3, rank| {
            manifests(
                p,
                SupportCut {
                    owners: &owners,
                    rank,
                },
                3,
            )
        };
        let first = stamp(&patch, 0)?;
        assert_eq!(first[1].len(), 32);
        assert!(first[0].is_empty() && first[2].is_empty());
        assert_eq!(first[1], stamp(&patch, 1)?[0]);
        assert!(stamp(&patch, 2).is_err());
        patch.faces[0].polygon[0][0] += 1.;
        assert_ne!(first[1], stamp(&patch, 1)?[0]);
        patch.faces[0].polygon.clear();
        assert!(stamp(&patch, 0).is_err());
        Ok(())
    }
}
