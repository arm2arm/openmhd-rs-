//! B10 mirror comparators, separate from the physical wall pressure.
//! Retain the complete face-frame conservative vectors, including signed
//! intermediate pressure when the fallback state is inadmissible.
use super::{Incident, Patch};
use crate::{IdealGas, State, dot, face_signals, hlld, physical_flux};

#[derive(Clone, Debug)]
pub struct Mirror {
    pub patch: Patch,
    pub hll: [f64; 8],
    pub hlld: [f64; 8],
    pub signal: [f64; 8],
    pub hll_traction: f64,
    pub hlld_traction: f64,
    pub hlld_fallback: bool,
    pub hll_p: f64,
    pub hlld_p: f64,
    pub signal_p: f64,
}

fn signed_pressure(eos: IdealGas, u: State) -> f64 {
    let momentum = [u[1], u[2], u[3]];
    let magnetic = [u[5], u[6], u[7]];
    (eos.gamma() - 1.0) * (u[4] - 0.5 * (dot(momentum, momentum) / u[0] + dot(magnetic, magnetic)))
}

/// Construct the symmetric wall-frame exterior for diagnostics only. Bn
/// vanishes on input. There is no exterior mesh cell or ledger entry.
pub fn mirror(q: Incident) -> Result<Mirror, String> {
    q.validate(q.owner)
        .map_err(|e| format!("invalid comparator state {e:?}"))?;
    let eos = IdealGas::new(q.gamma)?;
    let normal = q.owner.patch.outward();
    let mut left = q.gas;
    left.velocity = std::array::from_fn(|i| left.velocity[i] - q.wall[i]);
    let mut right = left;
    right.velocity[q.owner.patch.axis()] *= -1.0;
    let face = face_signals(eos, left, right, normal, [0.0; 3])?;
    let (l, r, sl, sr) = (face.l, face.r, face.sl, face.sr);
    if sl >= 0.0 || sr <= 0.0 {
        return Err("unrepresentable mirror signals".into());
    }
    let p = left.pressure + 0.5 * dot(face.lq.magnetic, face.lq.magnetic);
    let fl = physical_flux(l, p);
    let fr = physical_flux(r, p);
    let hll_flux: State =
        std::array::from_fn(|i| (sr * fl[i] - sl * fr[i] + sl * sr * (r[i] - l[i])) / (sr - sl));
    let hll: State = std::array::from_fn(|i| (sr * r[i] - sl * l[i] - fr[i] + fl[i]) / (sr - sl));
    let signal = std::array::from_fn(|i| (sr * l[i] - sl * r[i]) / (sr - sl));
    let candidate = hlld(eos, l, r, [sl, sr], [p, p], 1.0, &mut ());
    let (flux, selected) = candidate.unwrap_or((hll_flux, hll));
    let hll_p = signed_pressure(eos, hll);
    let hlld_p = signed_pressure(eos, selected);
    let signal_p = signed_pressure(eos, signal);
    if !hll
        .into_iter()
        .chain(selected)
        .chain(signal)
        .chain(flux)
        .chain(hll_flux)
        .chain([hll_p, hlld_p, signal_p])
        .all(f64::is_finite)
        || hll[0] <= 0.0
        || selected[0] <= 0.0
        || signal[0] <= 0.0
    {
        return Err("unrepresentable mirror diagnostics".into());
    }
    Ok(Mirror {
        patch: q.owner.patch,
        hll,
        hlld: selected,
        signal,
        hll_traction: hll_flux[1],
        hlld_traction: flux[1],
        hlld_fallback: candidate.is_none(),
        hll_p,
        hlld_p,
        signal_p,
    })
}
