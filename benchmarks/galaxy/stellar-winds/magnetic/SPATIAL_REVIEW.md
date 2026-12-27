# Independent review of the fivefold magnetic start

**Stop both production runs.** I reviewed the original driver at `fe362cd2`,
the full-mesh diagnostic at `7d18db53`, the local patch at `4d4485b9` and
the registrations, logs, receipts and reducer at `a139e8ff`. This is a
source and recorded-evidence review only. I ran no numerical cases.

## What fails at frame zero

The two archived checkpoint hashes match the respective first movie rows.
The loader checks the hydro round trip, seed header, checksum, common
`e57aee83…adb08` payload and ordered identities. Both receipts match the
runner and record exit 1 with an explicit resolution failure in each log.
Agreement is expected on the same initial gas, before feedback diverges.

The 600 pc seed reached 2.62149 times the thermal pressure in the atmosphere.
At 125 pc the analytic field vanishes at atmospheric centroids, but the full
vertical support near the peak spans a median 1.33 h in 1,556 disc cells,
with h = V^(1/3). Both logs reject 104 active stencils over 256 owners.
Holding the successful fits fixed, filling the zero placeholders cannot reduce
the 0.860688 μG peak, 56.5577 atmospheric pressure ratio, 6.43434 energy
ratio or atmospheric energy of 2.08780 times the entire reference. It can
remove at most one unit from relative vector L1 of 5.01890, since all
missing reference magnitudes together contribute at most the denominator.
Each violation alone suffices under `RESOLUTION.md`.

The partial gradient and face divergence scores (0.60630, 0.57268) can
change in either direction when neighbours are filled. Even the complete
analytic samples give 1.01771 and 0.98251. These are independent discrete
sampling warnings. Only the fitted scores carry the 0.1 gate. The evidence
does not establish impossibility for every toroidal profile or operator.

## Algebra and scoring

I found no sign, scale or indexing error explaining the rejection. In
`magnetic.rs`, curl gives `2 C f (-y,x,0) / [R²(1-s)²]`. At fixed s the
largest radius is in the plane, where stationarity gives `1-3s²=0`.
The peak is 10⁻¹¹ T, the field unit is `1000 sqrt(μ₀ M/L³)` T and the
energy unit is `M × 10⁶` J for code pressure `B²/2`. The original
`models.rs::assemble` makes zero metal mass a valid atmosphere tag here.
`Gas::primitive` uses the original thermal energy and γ = 5/3.

`resolution.rs` uses actual volume centroids, unique two-ring owners
within 4h, a free quadratic intercept, fourth-root row scaling for O1,
and the correct curl divided by h. The two divergence measures use the
trace of the area/centroid-distance² weighted fit and outward signed
arithmetic face flux over volume, with zero wall flux. Both use
`Σ V h |div B| / Σ V |B|` on the field being measured.

Three reporting gaps matter before claiming a pass. `gas.rs::gradients`
silently returns zero on failed inversion. Count and reject such cases.
Report atmospheric energy over fitted energy too (about 32.45% here),
keeping the gate over reference energy. The patch CLI prints
`PATCH MEASURED` on successful measurement even for out-of-limit scores.
Apply every `PATCH.md` limit separately to each row. The paired logs
contain no patch verdict.

## Gauge and fixed-resolution prospects

The patch includes zero-field samples and fits the neighbours needed by
both divergence stencils. Its four-spacing horizontal core shrinks with
refinement, so it only probes the peak region on synthetic meshes.
The signed quadrature implements `χ = −∫₀ᶻ A_z du` via its gradient, giving
`A′ = (∫₀ᶻ B_y du, −∫₀ᶻ B_x du, 0)`. Its constant-in-z tails generally
violate tangential A at the top and bottom. For new initial data use
`A + ∇(wχ)` with smooth w equal to one near the disc and zero in an open
wall collar. Retain `χ∇w`, check the transition on the real mesh and
respect B7 for any evolution equivalence claim. Gauge alone leaves the
analytic divergence scores unchanged. The fitted curl of a gradient can
be nonzero.

One physical alternative worth screening is a newly registered smooth
flared annulus. In `models.rs` the gas height H grows as `exp(r/(3 kpc))`
between its clamps. For equal mass, midplane `h ~ (2mH/Σgas)^(1/3)`,
so H/h improves outward until H saturates. Check actual centroid clearance
and stencil widths there first. Construct `A_z(r,z) = ∫ᵣ^∞ Bφ(t,z) dt`
for a smooth compact annular profile, including its inner potential plateau.
Keep the same 0.1 μG peak, both sealed samples, zero analytic atmospheric
field and every full-mesh screen. This changes the physical profile.

**A seed change alone cannot clear the proposed production map.** Under
`BOUNDARY_MHD_SPEC.md` §§7.1 and 8.1, the 104 overfull supports are a
geometry lower bound. Both larger supports are supersets. Returning zero
before counting an all-zero stencil is diagnostic only. The full curl,
gradient and adjoints require maps at every owner. Audit all owner counts
independently before pursuing a replacement. If confirmed, no gauge or
profile fixes that capacity failure on these sites under O1. Truncation
or skipping ambient owners would change the method. Bounded moving MHD,
gravity, sources and restart qualification remain open independently.
