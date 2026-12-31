//! Direct gas temperature diagnostic. The only stdout bytes are f64 K values.

use galaxy_ism::{
    cooling::{COLDEST_EXTENDED, HOTTEST_EXTENDED, Primordial},
    radiation::Background,
};
use sha2::{Digest, Sha256};
use std::io::{self, BufRead, BufWriter, Read, Write};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [profile, epoch] = args.as_slice() else {
        return Err("usage: temperature {zero|synthetic} SCALE_FACTOR".into());
    };
    let a: f64 = epoch.parse()?;
    let uv = match profile.as_str() {
        "zero" => Background::zero(),
        "synthetic" => Background::synthetic(0.05)?,
        _ => return Err("unknown radiation profile".into()),
    };
    let gas = Primordial::new(uv.rates_at(a)?, a.recip() - 1.)?
        .with_cold_gas()
        .with_hot_gas();

    let mut input = io::stdin().lock();
    let mut output = BufWriter::new(io::stdout().lock());
    let mut pairs = Sha256::new();
    let mut kelvin = Sha256::new();
    let mut cells = 0_u64;
    let mut pair = [0_u8; 16];
    while !input.fill_buf()?.is_empty() {
        input
            .read_exact(&mut pair)
            .map_err(|e| format!("record {} read failed: {e}", cells + 1))?;
        let rho = f64::from_le_bytes(pair[..8].try_into()?);
        let u = f64::from_le_bytes(pair[8..].try_into()?);
        let t = gas
            .temperature(rho, u)
            .map_err(|_| format!("record {} has no supported thermal state", cells + 1))?;
        if !(COLDEST_EXTENDED..=HOTTEST_EXTENDED).contains(&t) {
            return Err(format!("record {} returned invalid temperature", cells + 1).into());
        }
        let bytes = t.to_le_bytes();
        output.write_all(&bytes)?;
        pairs.update(pair);
        kelvin.update(bytes);
        cells += 1;
    }
    output.flush()?;
    let id = sha2::digest::Output::<Sha256>::from(uv.identity());
    eprintln!(
        concat!(
            r#"{{"model":"kwh96-cold-hot-v1","profile":"{}","a":{:.17e},"cells":{},"#,
            r#""uv_sha256":"{:x}","input_sha256":"{:x}","output_sha256":"{:x}"}}"#
        ),
        profile,
        a,
        cells,
        id,
        pairs.finalize(),
        kelvin.finalize()
    );
    Ok(())
}
