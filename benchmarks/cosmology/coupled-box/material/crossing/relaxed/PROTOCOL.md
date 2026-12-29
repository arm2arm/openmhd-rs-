# Can an iteration change recover the missing coarse endpoint?

Registered on 27 December 2026 UTC after the [step 173 stop](../RESULTS.md#the-final-group-stopped-at-the-iteration-limit)
and [pressure sensitivity measurement](../iteration/RESULTS.md).
Keep the failed result, cutoff, clocks, forces, pressure, entropy
and energy criteria intact. Change only the trial gas velocities
inside the nonlinear solver. This comparison uses the 64-layer
pair. No change is made to the original stream command.

## Fixed algorithm

Use the [same expanding sheet](../PROTOCOL.md), initialization,
units, binary64 state, labels, quadratic pressure, consistent
mass matrix, field path and ordered gas layers. At every iteration
first compute the entire original candidate F(q), including the
particle velocities. Check the original maximum absolute change
over both species against 5 × 10⁻¹³. If it passes, take F(q) in
full and re-evaluate the loads on its drift as before. If it fails,
replace the trial gas velocities by q + 0.8[F(q) − q] and the trial
particle velocities by their full candidate. No more than 32
iterations are permitted. Require the previous quadrature, drift,
impulse, energy, particle, symmetry and entropy checks at every step.

At the last accepted coarse boundary the pressure-only linearization
had eigenvalues from about −0.5174 to zero. This change maps those
values into approximately [−0.214,0.2]. The coefficient was chosen
after observing that boundary. The argument ignores gravitational
derivatives and does not predict the rejected update. No tuning
during the comparison.

## Two releases

Run CLOCK = 192 and 384 concurrently. First run END = 128. Compare
with the two completed 64-layer [original histories](../through-128.json).
After all processes, archives and engineering criteria pass, run
both from the seed to END = 192. Require exact raw prefix identity
within the new build through the earlier terminal state. Exclude
only the count in the header and the shorter completion marker.
Any failure stops the sequence. Retain partial records.

The new command uses the existing STREAM_V1 wire format. Distinguish
it from the original by the command and binary in each receipt.
Verify each input and output digest. Require the original initial
label and field records byte for byte. Measure the differences over
all common accepted states, including velocities, mass densities,
pressures, entropy, widths and coordinates for both species where
applicable. For the failed run stop the comparison at the last
accepted step. Record all iteration counts and undamped changes, the
last matched state and the common 16-interval density comparison
between clocks. Changes with iteration and the existing shock
diagnostics are measurements. No new physical threshold is defined.

## Execution

Use one locked offline Linux release with LTO off and 16 codegen
units, formatting and strict Clippy. Require each Rust material test
and each new Python reader method separately on REANA. Stage Python
utilities flat. Use one CPU and thread per case including BLAS,
OpenMP, Rayon and the Rust test runner, 1 GiB for Python and 2 GiB
for Rust. Submit all ready peers concurrently. Preserve all receipts.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_compare.py Compare.test_NAME -v
python3 -B test_relaxed.py Relaxed.test_NAME -v
timeout 1800 ./solver relaxed 64 CLOCK END
python3 -B relaxed.py rows --through END
~~~
