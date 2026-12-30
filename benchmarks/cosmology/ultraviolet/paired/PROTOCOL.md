# Paired source clocks for #546

Freeze this numerical comparison before submission. The first
[UV runs](../README.md) changed the number of source steps and hence
the opportunities for drawing stellar particles. Compare zero and public
synthetic UV at the same accepted scale factors and with the same initial
seed. No change to the pressure threshold, radiation model, solver, gravity
blocks, star or wind parameters. Use the previously tested direct H/He
binary from `9f183e1c2` and the [same two parents](../../cooling-tables/coupled/parents/PROVENANCE.md).
The private history is excluded.

Use the 27 accepted scale factors of the archived [fine history](../evidence/cases.json)
as one schedule. The other bisects every interval in scale factor starting
at 0.2. Both include the K08 seeding time of 0.202 and end at 0.205.
The illuminated runs retain the 0.001 dex upper bound. Use the unmodified
driver's end time and restart for each interval. Require one accepted
particle-block step per endpoint, exactly matching the requested binary64
epoch, with all eight ranks completing. Retain the usual gravity, gas and
UV stability checks. Any extra accepted step invalidates that comparison.

Run each trajectory in one independent REANA workflow with 8 CPUs, 24 GiB,
eight MPI processes and one thread per rank. At 64³ gas and 64³ dark
particles, use seeds 17, 18 and 19 for both schedules and backgrounds.
At 32³ use seed 17 for each schedule and background as a density control.
Check seed 17 at 64³ on the original schedule against the earlier uninterrupted
fine history. Require identical gas, dark and stellar row digests and
source table for that replay. Record any mismatch before interpreting
differences. The [volume checks](../PROTOCOL.md) still apply to every case,
including a maximum relative baryon error of 10⁻⁹. Require the scaled source
energy residual ≤ 10⁻⁹ and zero accumulated photoheating in dark runs.

Report each pair's change in final gas thermal energy, gross stellar
formation, actual particle births and seeded sink growth. Use
`(illuminated − dark) / dark` for relative changes. Mark zero denominators
undefined. Compare both clock choices for each seed and each field.
Report the range and arithmetic mean across seeds for each schedule,
retaining individual measurements. A zero birth count or small number of
draws cannot establish a converged cosmic star formation rate. Matching
the steps fixes draw opportunities, not whether a cell crosses the density
threshold. Gravity bins still respond to local conditions. No threshold
for physical acceptance is defined by this numerical comparison.
