# Late gravity inside the spline radius

The [earlier periodic reference](../RESULTS.md) missed every target
inside spline support. A [separate difference test](../../softening/RESULTS.md)
found 1,197 such pairs at ε = 0.01 comoving Mpc/h. Their large
sensitivity to softening does not measure absolute force error.

## Target selection

Use only the positions and sorted IDs of the [same state](../../LATE.md)
at a = 1. Select the following sets before reducing the force packets.

* **Close** includes both endpoints of every pair with periodic distance
  strictly below 2.8 ε. Require 2,339 distinct particles and 2,394
  directed neighbours. Reject coincident particles.
* **Dense** includes the 128 particles outside that set with the
  smallest distance to the 32nd other particle, breaking ties by lower
  ID. The neighbor search includes the whole population. The choice of
  32 is a local density proxy. There is no halo identification.

Use a periodic Euclidean tree in the physical box of side 100 comoving
Mpc/h. Retain the nearest and 32nd distances, overlap count and ID in
ID order. Independently enumerate the close pairs by the [sparse cell
method](../../softening/check.py). Check the effect of performing the
subtraction before or after conversion to box units on the compact
pair contribution −G m d F(r/h)/r³. Compare the enclosed fractions
with the existing three-node radial quadrature. Report sensitivity,
without changing either reference or adding tolerance cuts.

## Force comparison

Use the [same two Ewald sums](../EWALD.md), physical units, spline,
tail bound below 10⁻¹⁰ in units of GM/L² and full set of 262,144
sources. Require agreement of the two splits at relative vector RMS
≤ 2 × 10⁻⁹ in each set with αL = 6 as reference. Only then score
the [nine archived TSC captures](../PROTOCOL.md) against each split
separately in each set. Keep the 0.05 relative vector RMS limit for
each comparison, with the direct sum in the denominator. Preserve
failures. Also report the RMS reference amplitude, dimensional RMS
and quantiles of the error magnitude, response, coherence and signed
samples. A large pair acceleration can suppress the relative error.
The dense set probes a different population and is no unbiased
estimate of the full volume. No timestep or trajectory is tested.

## Execution

Require the original reference and softening controls plus all
[selection controls](test_close.py) on REANA before measuring. Run
each new control separately on one CPU with 1 GiB and one thread.
Use Python with NumPy and SciPy. Stage the unchanged [ewald.py](../ewald.py)
beside [close_force.py](close_force.py) in each job. Use single-threaded
BLAS and OpenMP throughout.

    python3 -B test_close.py Selection.METHOD -v

Freeze the target manifest by running the following on the archived
snapshot, without using any force values.

    python3 -B close_force.py select initial.csv > targets.json

For each split A = 4, 6, divide the close IDs into five consecutive
parts by NumPy array_split, and retain the dense set in one part.
Use one independent REANA workflow per part and split with 1 CPU,
1 thread, 4 GiB and a 900 second limit. Supply initial.csv and
targets.json with both source files. PART is close-0 through close-4
or dense-0. Launch all twelve concurrently.

    timeout 900 python3 -B close_force.py A PART

Store stdout and the run receipts in logs. The [reader](reduce_close.py)
uses the original catalogue and the nine signed packets from the
[mesh comparison](../PROTOCOL.md#execution). A nonzero exit must be
investigated without dropping targets.

    python3 -B reduce_close.py initial.csv NATIVE_DIR --samples samples.json.gz > results.json
