# TreePM with individual steps on the 64³ nonlinear snapshot

Use the [eight-interval comparison](RESULTS.md#holding-the-pm-clock-fixed)
from 1713 only if it passed both position and velocity limits. Repeat on
the 1711 optimized binary with identical η = 0.0025, PM 512³, cap 0.0025,
maximum bin 12, 0.01 comoving Mpc/h softening and identical source and
output scale factors. Keep the reciprocal short-range octree open (θ = 0)
or enable its quadrupole criterion at θ = 0.15 or 0.3. Run three
simultaneous 8-core cases. Retain all measured errors.

Require each to use mixed clocks on every interval, preserve masses and
IDs and have normalized momentum drift below 10⁻¹⁰. Require the fully
opened run to match the direct bucket bin populations and pair kick
counts, with RMS position error below 10⁻¹⁰ box lengths and relative
velocity error below 10⁻¹⁰ against those buckets. All three are subject
to both original absolute limits against the 61-step shared reference.
Measure the difference of each finite opening against the open tree.
Do not infer a multipole interaction count from total pair coverage.
Distinguish a trajectory check from verification of scaling or full
cosmological power. A companion 16-core shared-clock run at 0.00015625
measures the sensitivity of the 61-step reference. Report its effect
on decisions independently and keep the original calibration.
