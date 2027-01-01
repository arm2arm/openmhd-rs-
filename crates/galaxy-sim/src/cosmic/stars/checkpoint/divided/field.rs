//! Common magnetic metadata. Only owned potentials and energies go on disk.
use super::{BAD, Carried, Error, Heat, Input, Output, Settings, StellarField, Universe};

pub(super) fn encode(
    run: &Universe,
    settings: Settings<'_>,
    out: &mut Output,
) -> Result<(), Error> {
    match (settings.seed, run.carried(), run.field_ids()) {
        (None, None, None) => Ok(()),
        (Some(_), Some(b), Some(ids)) => {
            let heat = b.heat.as_ref().ok_or(BAD)?;
            let gas = &run.gas;
            if run.field_clock != settings.clock
                || !b.force
                || !b.damped
                || !b.careful
                || b.potential.len() != gas.len()
                || heat.energy.len() != gas.len()
                || ids.len() != gas.own().len()
                || gas
                    .own()
                    .zip(ids)
                    .any(|(i, &id)| gas.name(i) != id as usize)
            {
                return Err(BAD);
            }
            out.number(b.linear);
            out.put(&b.mean);
            out.put(&[b.work, b.grown, b.growth, heat.given, heat.taken]);
            Ok(())
        }
        _ => Err(BAD),
    }
}

pub(super) fn decode(
    input: &mut Input<'_>,
    settings: Settings<'_>,
    a: f64,
) -> Result<Option<Carried>, Error> {
    let Some(seed) = settings.seed else {
        return Ok(None);
    };
    let model = StellarField {
        seed,
        clock: settings.clock,
    };
    let linear = input.number()?;
    let mean: [f64; 3] = input.get()?;
    let [work, grown, growth, given, taken] = input.get()?;
    let z = model.mean_z(a);
    // Repeated expansion multiplies the mean by sqrt(a_new/a_old).
    if !z.is_finite()
        || mean[0] != 0.
        || mean[1] != 0.
        || (mean[2] - z).abs() > 1e-10 * z.abs()
        || growth < 0.
        || given < 0.
        || taken < 0.
    {
        return Err(BAD);
    }
    Ok(Some(Carried {
        potential: Vec::new(),
        mean,
        linear,
        work,
        grown,
        growth,
        force: true,
        damped: true,
        careful: true,
        heat: Some(Heat {
            energy: Vec::new(),
            given,
            taken,
        }),
    }))
}
