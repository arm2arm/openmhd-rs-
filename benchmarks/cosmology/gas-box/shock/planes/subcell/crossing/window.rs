// Included only in the temporary REANA test build of the collision example.
#[cfg(test)]
mod crossing {
    use super::*;
    use std::fs::{File, read_to_string};

    #[test]
    fn record_two_crossings() -> Result<()> {
        let input = read_to_string("restart.txt")?;
        let mut lines = input.lines();
        let args: Vec<_> = lines
            .next()
            .ok_or("missing N and R")?
            .split_whitespace()
            .map(String::from)
            .collect();
        let (n, rate) = schedule(&args)?;
        let steps = n * rate;
        let mut state = State::new(n);
        let grid = Grid::new(&state, steps, Law::StrainVelocity)?;
        for i in 0..n {
            let values = lines
                .next()
                .ok_or("missing layer")?
                .split_whitespace()
                .map(str::parse::<f64>)
                .collect::<std::result::Result<Vec<_>, _>>()?;
            let [x, q, e] = values.as_slice() else {
                return Err("invalid restart record".into());
            };
            state.x[i] = *x;
            state.q[i] = *q;
            state.internal[i] = *e;
        }
        if lines.next().is_some() || (state.energy(grid.mass) - grid.energy).abs() > 1e-11 {
            return Err("invalid restart energy or inventory".into());
        }
        let mut out = BufWriter::new(File::create("observed.txt")?);
        let first = steps / 2;
        state.frame(&mut out, first)?;
        for step in (first + 1)..=(first + 8 * rate) {
            state = grid.advance(&state, step, &mut out)?;
            state.frame(&mut out, step)?;
        }
        out.flush()?;
        Ok(())
    }
}
