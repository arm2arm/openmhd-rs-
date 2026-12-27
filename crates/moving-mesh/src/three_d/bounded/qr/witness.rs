//! Diagnostic record of an already completed QR. Only the integer proof
//! endpoints are serialized alongside the binary64 observations. The
//! independent decimal replay is a separate step.

use super::weighted::Refusal;
use super::{Audit, Endpoint, Error, Factor, Kind, Matrix, Result, Value, Verdict, ZERO, decision};
use std::collections::BTreeSet;
use std::fmt::{self, Display, Write};

#[cfg(test)]
mod tests;

impl Factor {
    /// Return one complete JSON object, without a trailing newline.
    /// A failed admission decision still has a witness. Invalid or
    /// incomplete audit data returns an error without exposing a prefix.
    pub fn witness_json(&self) -> Result<String> {
        render(self.kind, &self.audit, Some(&self.slots))
    }
}

impl Refusal {
    /// A weighted fit retains the completed, rejected factor's audit but
    /// discards its storage slots. Earlier arithmetic or rank failures,
    /// and failures during map assembly, have no such witness.
    pub fn witness_json(&self) -> Result<String> {
        let (kind, audit) = match self {
            Self::Constraint(a) => (Kind::Constraints, a),
            Self::Reduced(a) => (Kind::Reduced, a),
            _ => return Err(Error::InvalidInput),
        };
        require(audit.metrics.verdict != Verdict::Admissible)?;
        render(kind, audit, None)
    }
}

fn require(condition: bool) -> Result<()> {
    condition.then_some(()).ok_or(Error::InvalidInput)
}

fn shape(matrix: &Matrix, rows: usize, columns: usize) -> bool {
    matrix.len() == rows && matrix.iter().all(|row| row.len() == columns)
}

fn check_value(x: &Value) -> Result<()> {
    require(x.score == 0. || x.score.is_normal())?;
    let (lo, hi) = x.proof().endpoints();
    for p in [lo, hi] {
        let (sign, exp, words) = p.parts();
        require(
            (-1..=1).contains(&sign)
                && exp == -288
                && words.len() == 16
                && (sign == 0) == words.iter().all(|&w| w == 0),
        )?;
    }
    require(lo.exact()?.cmp(&hi.exact()?)?.is_le())?;
    // Check the display hull, but never feed it into a proof operation.
    let [l, h] = x.proof().binary()?;
    require(x.bounds == [l.min(x.score), h.max(x.score)])
}

fn validate(kind: Kind, a: &Audit, slots: Option<&[usize]>) -> Result<Vec<usize>> {
    let n = a.sizes.len();
    let m = a.unit.first().ok_or(Error::InvalidInput)?.len();
    let metrics = &a.metrics;
    require(
        (1..=30).contains(&n)
            && n <= m
            && m <= if kind == Kind::Constraints {
                30
            } else {
                3 * 256
            }
            && shape(&a.unit, n, m)
            && a.steps.len() == n
            && a.pivots.len() == n
            && shape(&a.r, n, n)
            && shape(&metrics.inverse, n, n)
            && metrics.rho.len() == n,
    )?;
    match kind {
        Kind::Constraints => require(
            shape(&a.z, m, m - n)
                && a.null_signs.len() == m - n
                && a.null_signs.iter().all(|s| matches!(s, -1 | 1)),
        )?,
        Kind::Reduced => require(a.z.is_empty() && a.null_signs.is_empty())?,
    }
    for matrix in [&a.unit, &a.r, &a.z, &metrics.inverse] {
        matrix.iter().flatten().try_for_each(check_value)?;
    }
    for x in a.sizes.iter().chain(&metrics.rho).chain([
        &metrics.norm_r,
        &metrics.norm_inverse,
        &metrics.kappa_f,
    ]) {
        check_value(x)?;
        require(x.score > 0. && x.bounds[0] >= 0.)?;
    }

    // The first score row is in original input order even if the first
    // pivot was a tie or the IDs are sparse. Replay just the slot swaps.
    require(a.steps[0].scores.len() == n)?;
    let ids: Vec<_> = a.steps[0].scores.iter().map(|&(id, _)| id).collect();
    require(ids.iter().collect::<BTreeSet<_>>().len() == n)?;
    let mut order: Vec<_> = (0..n).collect();
    for (i, step) in a.steps.iter().enumerate() {
        require(
            step.scores.len() == n - i
                && step.v.len() == m - i
                && matches!(step.beta_sign, -1 | 1)
                && a.sizes[i].bounds[0] > 0.
                && a.r[i][i] == step.tail
                && a.r[i][..i].iter().all(|&x| x == ZERO)
                && metrics.inverse[i][..i].iter().all(|&x| x == ZERO),
        )?;
        step.v.iter().try_for_each(check_value)?;
        require(step.v[0].score * f64::from(step.beta_sign) < 0.)?;
        for x in [&step.tail, &step.vv, &step.tau] {
            check_value(x)?;
            require(x.bounds[0] > 0.)?;
        }
        let mut winner = 0;
        for (j, &(id, score)) in step.scores.iter().enumerate() {
            require(id == ids[order[i + j]] && (score == 0. || (score > 0. && score.is_normal())))?;
            let (best_id, best) = step.scores[winner];
            if score > best || (score == best && id < best_id) {
                winner = j;
            }
        }
        require(step.scores[winner] == (a.pivots[i], step.tail.score))?;
        order.swap(i, i + winner);
    }
    require(slots.is_none_or(|s| s == order))?;
    let ratios = metrics.rho.iter().map(|x| x.bounds).collect::<Vec<_>>();
    require(
        decision::classify(&ratios, 1, metrics.kappa_f.bounds, a.r[0][0].bounds) == metrics.verdict,
    )?;
    Ok(ids)
}

// All strings are fixed labels, decimal indices or hex digits. Keep the
// output in a private buffer until every field has been written.
fn render(kind: Kind, a: &Audit, slots: Option<&[usize]>) -> Result<String> {
    let ids = validate(kind, a, slots)?;
    let mut out = String::new();
    write_json(&mut out, kind, &ids, a).map_err(|_| Error::InvalidInput)?;
    Ok(out)
}

fn array<T>(
    out: &mut String,
    items: impl IntoIterator<Item = T>,
    item: impl Fn(&mut String, T) -> fmt::Result,
) -> fmt::Result {
    out.push('[');
    for (i, x) in items.into_iter().enumerate() {
        if i != 0 {
            out.push(',');
        }
        item(out, x)?;
    }
    out.push(']');
    Ok(())
}

fn integer(out: &mut String, x: impl Display) -> fmt::Result {
    write!(out, "{x}")
}

fn endpoint(out: &mut String, p: &Endpoint) -> fmt::Result {
    let (sign, exp, words) = p.parts();
    write!(out, "[{sign},{exp},")?;
    array(out, words, integer)?;
    out.push(']');
    Ok(())
}

fn points(out: &mut String) -> impl FnMut(fmt::Arguments<'_>, &Value) -> fmt::Result {
    let mut separator = "";
    move |key, x| {
        write!(out, r#"{separator}"{key}":["{:016x}","#, x.score.to_bits())?;
        separator = ",";
        let (lo, hi) = x.proof().endpoints();
        endpoint(out, lo)?;
        out.push(',');
        endpoint(out, hi)?;
        out.push(']');
        Ok(())
    }
}

fn write_json(out: &mut String, kind: Kind, ids: &[usize], a: &Audit) -> fmt::Result {
    let kind = match kind {
        Kind::Constraints => "constraints",
        Kind::Reduced => "reduced",
    };
    write!(out, r#"{{"kind":"{kind}","ids":"#)?;
    array(out, ids, integer)?;
    out.push_str(r#","pivots":"#);
    array(out, &a.pivots, integer)?;
    out.push_str(r#","scores":"#);
    array(out, &a.steps, |out, step| {
        array(out, &step.scores, |out, &(id, score)| {
            write!(out, r#"[{id},"{:016x}"]"#, score.to_bits())
        })
    })?;
    out.push_str(r#","beta_signs":"#);
    array(out, a.steps.iter().map(|s| s.beta_sign), integer)?;
    out.push_str(r#","null_signs":"#);
    array(out, &a.null_signs, integer)?;
    out.push_str(r#","cuts":{"#);
    let metrics = &a.metrics;
    {
        let mut cut = points(out);
        for (j, col) in a.unit.iter().enumerate() {
            cut(format_args!("size.{j}"), &a.sizes[j])?;
            for (i, x) in col.iter().enumerate() {
                cut(format_args!("unit.{j}.{i}"), x)?;
            }
        }
        for (i, step) in a.steps.iter().enumerate() {
            cut(format_args!("tail.{i}"), &step.tail)?;
            cut(format_args!("vv.{i}"), &step.vv)?;
            cut(format_args!("tau.{i}"), &step.tau)?;
        }
        for (i, row) in a.r.iter().enumerate() {
            for (j, x) in row.iter().enumerate().skip(i) {
                cut(format_args!("R.{i}.{j}"), x)?;
            }
        }
        for (i, row) in a.z.iter().enumerate() {
            for (j, x) in row.iter().enumerate() {
                cut(format_args!("Z.{i}.{j}"), x)?;
            }
        }
        for j in 0..ids.len() {
            for (i, row) in metrics.inverse.iter().enumerate().rev() {
                cut(format_args!("inv.{i}.{j}"), &row[j])?;
            }
        }
        cut(format_args!("norm.R"), &metrics.norm_r)?;
        cut(format_args!("norm.inv"), &metrics.norm_inverse)?;
    }
    out.push_str(r#"},"metrics":{"#);
    {
        let mut metric = points(out);
        metric(format_args!("kappa_F"), &metrics.kappa_f)?;
        for (i, x) in metrics.rho.iter().enumerate() {
            metric(format_args!("rho.{i}"), x)?;
        }
    }
    let verdict = match metrics.verdict {
        Verdict::Admissible => "admissible",
        Verdict::RankRatio => "rank-ratio",
        Verdict::Condition => "condition",
        Verdict::BoundaryQRDecisionUnresolved => "BoundaryQRDecisionUnresolved",
    };
    write!(out, r#"}},"verdict":"{verdict}"}}"#)
}
