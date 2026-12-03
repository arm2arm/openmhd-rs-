# State-dependent motion with a midpoint-predicted linear macro path

2026-11-22. **Unimplemented engineering alternative; not adopted, reviewed or
numerically validated.** M1 acceptance remains the first implementation
prerequisite. This proposal supplies a concrete state-dependent trajectory
choice whose physical integration stages lie on one declared linear path.
It does not certify event coverage or resolve the known alias challenge of
the limited topology controller. The full deforming, magnetized,
multicomponent galaxy-merger goal and its gates remain required.

Name the alternative `midpoint-predicted-frozen-path-v1`. Preserve
[`augmented-heun-centroid-regularized-v1`](STATE_DEPENDENT_MESH_MOTION_SPEC.md)
and its [independent review](STATE_DEPENDENT_MOTION_DESIGN_REVIEW.md) as a
different proposal. In particular this alternative does not claim to
implement SM4–SM8's stage-by-stage velocity reevaluation. Exact current and
historical identities are recorded in
[the inventory](midpoint_frozen_mesh_motion_sources.json).

## 1. Source boundary and purpose

[Springel 2009 v3](https://arxiv.org/abs/0901.4107v3), printed p.16 Eq.31,
allows fluid-following generator velocities, and p.17 Eqs.32–34 relates
generator velocities to moving-face and volume rates. The retained complete
PDF and previously extracted complete equation pages were reinspected for
this note; the official version metadata was also rechecked. These pages
provide ALE context. They do not prescribe the midpoint construction below,
the existing SM1/SM2 smooth regularizer, a vector-potential tangent solve or
this project's event controller. MF1–MF5 below are engineering derivations,
not transcriptions of AREPO or a claim of AREPO equivalence.

The reviewed augmented-Heun proposal has an Euler generator predictor rP
which generally differs from its final rH and from the end of its proposed
dense physical path. A predictor-only face therefore cannot prove coverage
of that physical path. Here a private half-step predicts one velocity array
nu. All subsequently compared physical branches use nu on the same linear
macro trajectory. The half-step is not itself a physical contribution.

## 2. Private midpoint prediction and immutable path

Use the state, units, IDs, explicit curl/target/raw/auxiliary selectors,
fixed run Vref and SM1 or separately labelled SM2 velocity law of the
parent motion proposal. No IDs, particles, source births or accepted RNG
state change inside a hydro trial. Let Z=(r,Y), Y=(Q,a,phi,o,K), and let
W(t,Z) be that fixed velocity law. At accepted (t0,Z0), select a positive
macro duration H. H is not the cell length used by SM1.

First evaluate a complete old stage with W0=W(t0,Z0). Privately take one
Euler/GCL/covariant predictor of duration delta=H/2:

```text
rM=r0+delta*W0,                  gM=Geometry(rM,t0+delta),
VM=V(gM),
aM=a0+delta*rA0+zM,             H0*zM=delta*C0^T*V0*e0,
phiM=phi0+delta*chi0,
oM=o0+delta*m0,                 KM=K0+delta*Kdot.             (MF1)
```

QP/VP in the parent SM4 predictor is here QM/VM: use its actual-volume
Euler GCL construction with duration delta, old physical rates and old
owner samples. In particular

```text
SM=delta*s0,
D*deltaSM=VM-V0-D*SM,
EM_Q=delta*XQ0-UbarM*deltaSM,
QM=Q0-D*EM_Q.
```

H0, e0, centroid/volume rates, Cdot and all old raw rates in MF1 use W0.
Build the actual gM curl and positive primitives from QM/VM and aM. Then
evaluate the velocity law once at that matching state:

```text
nu=W(t0+H/2,ZM),
r_line(t0+tau)=r0+tau*nu,             0<=tau<=H.               (MF2)
```

Store the finite nu bits, not just the law's name. Validate generator and
boundary positions, graph compatibility, operators, positive closures and
all predictor solve/mean gates. Any failure rejects the macro trial; do not
replace the failed prediction by W0, alpha=0, a rigid velocity or a floor.
Discard every predictor state/cache/correction/physical exchange after nu
has been captured. Keep its provenance and failure diagnostics. It creates
no accepted flux, source, wall impulse, allocator change or event witness.

Restart the physical integration from the unchanged Z0. Recompute the old
physical stage using **nu**, including face speeds, cvel, Vdot, Cdot[nu],
target, raw rates, auxiliary maps and tangent defect. The previously
computed old stage with W0 is not reusable as this physical stage. Run the
parent [moving covariant increment method](MOVING_MHD_STAGE_SPEC.md) on
MF2 with nu fixed by real ID for the entire attempted macro interval.

Every inner old/predicted geometry is built at its actual MF2 stage time.
The inner Heun endpoint predictor and corrected gas/potential states share
the same endpoint generator geometry because this path is prescribed and
linear. There is no separate generator corrector or final Lloyd shift.
Rates and states are still reevaluated on every physical microstep; only
the generator velocity array stays fixed. Distinct per-cell nu vectors
permit genuinely deforming three-dimensional meshes. Equal velocities,
fixed grids, planar extrusion and alpha=0 remain separately labelled
controls and cannot replace the deforming tests.

The law W is independent of H; the integration rule estimates its midpoint
value using H. That is distinct from defining a regularizer proportional to
centroid displacement divided by the current step. The law generally does
not equal nu at an arbitrary inner state. Recording W there as a diagnostic
does not authorize changing the actual path or its Cdot velocity.

## 3. Conditional smooth-order derivation

On one smooth finite-dimensional branch, write the frozen-velocity ODE as

```text
G(t,Z;nu)=(nu,F(t,Z;nu)),
Zdot=A(t,Z)=G(t,Z;W(t,Z)).
```

F includes the actual conservative rates, potential tangent rates,
auxiliary/gauge/origin rates and the matching geometry derivative. Partial
derivatives G_t and G_Z below hold nu fixed. Assume the parent's positive
closure, fixed catalogue/images/stencils/ranks/raw branches, sufficiently
smooth maps and wall motion, bounded graph and projection inverses, and
exact or appropriately controlled solves. The actual-volume predictor
changes the Euler state by O(delta^2) on such a branch, so

```text
ZM=Z0+(H/2)*A0+O(H^2),
nu=W0+(H/2)*dotW0+O(H^2),
dotW0=W_t+W_Z*A0.                                            (MF3)
```

A consistent second-order inner integration of the frozen-nu ODE over H
has expansion

```text
Z1=Z0+H*G0(nu)+(H^2/2)*(G_t+G_Z*G)0(nu)+O(H^3)
  =Z0+H*A0+(H^2/2)*(G_t+G_Z*A0+G_nu*dotW0)0+O(H^3).
```

The exact augmented ODE has

```text
A_t+A_Z*A0=(G_t+G_Z*A0+G_nu*(W_t+W_Z*A0))0,                  (MF4)
```

which matches MF3. Thus the proposed macro rule has conditional local
O(H^3), global O(H^2) for that smooth spatial ODE. Its generator update is

```text
r1=r0+H*nu
  =r0+H*W0+(H^2/2)*dotW0+O(H^3).                             (MF5)
```

For the manual scalar control r'=r, r0=1, MF1 gives rM=1+H/2 and MF2 gives
r1=1+H+H^2/2. Freezing W0 instead would omit the quadratic term. This is a
symbolic control, not an executed numerical test.

For a uniform inner step eta=H/N, a bounded smooth second-order inner
method contributes O(H*eta^2)<=O(H^3). The constant must be bounded across
the registered family; an observed small branch difference is no proof of
this bound. Each physical microstep retains its actual-volume GCL
corrector, O(eta^3) only under the parent's smooth/compatible-graph
assumptions. Fixed solve tolerances, floors, topology and all other switches
invalidate an unqualified order claim. Same-ODE order also proves no
spatial MHD consistency, magnetic mean identity, positivity, divergence,
energy partition or full-step gravity/source order.

## 4. Controller boundary, coverage and retries

The existing limited `adaptive-exchange-substeps-v1` comparisons may be
investigated **within one MF2 macro path**. Freeze H, Z0, nu, path digest,
scales and time origin before constructing its three branches. Refining an
inner branch does not rerun MF1 or reevaluate nu. Geometry at a given macro
time is therefore common across branches; their Q/a/auxiliary states and
physical rates are not. Preserve the parent's real physical Heun increments,
canonical image/time-bin ledgers, GCL separation, minimum interval,
conditioning/closure gates and typed failure behavior.

If the macro interval is rejected or shortened, discard all its physical
branches and nu, restart from the accepted snapshot, and recompute MF1 for
the new H. Nu normally changes. Different macro-step refinements therefore
have different physical paths; their differences measure trajectory and
state error together. They are not quadrature convergence on a shared
geometry movie. Use persistent IDs and matching continuous lifts, retaining
position/centroid/volume errors and the selected field-sampling meaning.
Do not silently interpolate A between branch geometries or remap Q.

For each attempted macro path the exact numerical oracle target interprets
retained r0/nu/domain/time binary64 bits as dyadic rationals. Inherit E0's
exact time tags, specified rounded cloud-evaluation recipe and separate
path-versus-actual-cloud checks. E1–E5 event coverage and accepted physical
exchange witnesses may use only stages of the selected physical branch.
An MF1 face, a discarded comparison-branch face or an oracle query is not a
witness. References must distinguish exchange on the actual MF2 numerical
path from the independently resolved augmented ODE. Neither reference can
be substituted for the other.

This removes the specific ambiguity between an off-path Euler generator
predictor and the physical branch's endpoint **by defining a different
algorithm**. It does not remove short-face aliasing. The parent's epsilon
2^-28 S20 false-pass challenge, mandatory positive-face coverage, separate
noncancelling/surface/centroid-rule exchanges, reference/root uncertainty
and all absolute/relative gates remain unchanged. The limited controller
still supplies no universal event certificate and remains insufficient for
production-merger acceptance without the independent numerical evidence
and separately reviewed coverage strategy already required by the parent.

Actual nu must pass the parent moving-face CFL checks; a bound calculated
using W0 alone is insufficient. For a constant translating cuboid, require
the entire linear generator path inside the wall chart. Exact endpoint
inclusion implies segment inclusion for this convex box in its comoving
frame, but actual rounded evaluated clouds still require the boundary
checks. SM2's instantaneous continuous wall-taper property is not a proof
that this finite frozen-velocity trial stays inside. Bounded U1–U4 and all
moving-wall operators remain separate unaccepted prerequisites.

## 5. Evidence required before adoption

The independent source/manual review must first check MF1–MF5, the
discard/recompute boundary and the frozen-macro versus outer-retry semantics.
No implementation or execution is supplied here. After M1, approved static
geometry/operators, literal independent fixture review and actual preflight:

- Extend SM-LAW/SM-STAGE with a separately labelled midpoint profile: at
  least four macro-step halvings against an independent same augmented-ODE
  reference, the existing order>=1.8/state/field gates, and the parent
  history maximum generator error<=1e-5 Lmin0 and reference uncertainty
  <=1e-10 Lmin0. Retain ZM/nu, all actual paths and exposed inner/solve floors.
- Freeze predictor-only and actual-linear-path-only face controls with
  exact rounded inputs and independent event certificates. Check that
  predictor and discarded-branch entries cannot satisfy E1–E5. Then pass
  all unchanged prescribed-path S-EVENT gates and coupled macro-refinement
  gates. S20 alias/typed-rejection controls remain mandatory.
- Pass genuine nonuniform three-dimensional deformation, GCL, centroid and
  Cdot, nonzero full-vector B, all independent divergence, mean, conditioning,
  boost, budget, positivity, partition, retry and restart gates inherited
  from the parent. A proof about MF4 cannot replace any of them.
- Record the midpoint prediction as private work with a distinct epoch,
  and each physical attempt/branch with immutable nu/path identities.
  Rejected work changes no accepted counter, source or component ledger.
  Recompute the law after accepted gravity/source operations for the next
  macro prediction; newborns receive no earlier kick and Vref stays fixed.
- Complete bounded magnetic, gravity-work, multiphase/source, equilibrium,
  domain/ambient and full live merger gates. This trajectory choice supplies
  none of those results and does not change the shared endpoint split order.

Each independent ready control runs in its own REANA workflow with explicit
CPU/memory after the relevant source preflight. Local source/hash/manual
checks of this note supply no numerical validation or M1 acceptance.

## 6. Uniform slab temporal control

The periodic box has sides $(1,3/4,3/4)$. Each transverse axis has
three evenly spaced generators, and the initial longitudinal positions
are $(1/16,5/16,11/16)$. The gas starts at rest with $\rho=1$,
$p=1/2$, $\gamma=2$ and $B=(1,1,1)$. Uniform MHD leaves the signal
speed in the centroid law at 2. Symmetry fixes the third column and
the centre $x=3/16$ of the other two columns. If $d$ is their
half-separation, their volume is $V=(1/2+d)/32$. The centroid offset
of each moving column points away from the centre with magnitude
$c=(1/2-3d)/4$.
The exact scalar motion and inverse-speed quadrature are

\[
\dot d=\frac{c}{2\sqrt{V^{2/3}+c^2}},
\qquad t(d)=\int_{1/8}^{d}\frac{2\sqrt{V(s)^{2/3}+c(s)^2}}{c(s)}\,ds.
\]

During the registered time $T=1/256$, $d$ stays in
$[1/8,1/8+T/16]$. The speed is below $1/16$ there, since
$V^{1/3}>0.26$ and $c\le 1/32$. For $g=V^{2/3}+c^2$ on the larger
interval $[0.125,0.126]$ the bounds
$0.26<\sqrt g<0.29$, $|g'|<0.128$, $|g''|<1.18$ and $c\ge0.0305$
give

\[
\left|\left(2\sqrt g/c\right)''\right|
\le \frac{|g''|}{c\sqrt g}
 + \frac{|g'|^2}{2c g^{3/2}}
 + \frac{2|g'||c'|}{c^2\sqrt g}
 + \frac{4\sqrt g(c')^2}{c^3}
 <32768.
\]

Use the composite midpoint rule with 1,024 subintervals for this time
integral, with the corresponding second-derivative error bound and
60-decimal-digit arithmetic. The independent reader bisects the
enclosed travel time and converts any remaining time uncertainty to
a position interval using the speed bound.

Run the coupled midpoint solver with 1, 2, 4, 8 and 16 equal macro
steps to $T$, each in its own REANA workflow. Require all nested
intervals, stable cell identities and zero windings. The history
generator error must stay within $10^{-5}$ of the smallest box side.
The reference interval width must stay below $10^{-13}$ in code
units to resolve the finest error. Uniform primitives and volumes
from the observed columns must agree within $10^{-10}$. Require
terminal generator convergence order at least 1.8 on each halving,
using the lower coarse error and the upper fine error. Acquire and
read the first case before the remaining four start. This is the
smooth uniform slab slice of SM-STAGE. The full three-dimensional
trajectory and topology controls remain separate.
[Native slab driver](../../crates/mhd-vector-pot/examples/m2c-midpoint-slab.rs) ·
[Independent scalar reference](../../benchmarks/m2/motion/review_midpoint_slab.py)

The original one-step pilot completed in 70.12 native seconds. Its
independent review enclosed the generator endpoint error near
$1.11417\times10^{-9}$ with a maximum reference interval width of
$2.70\times10^{-15}$. The largest primitive and geometry-volume errors
were $6.44\times10^{-15}$ and $2.60\times10^{-18}$. The first reviewer
submission stopped before job creation because REANA interpreted a
shell placeholder. A direct Python launch reviewed the same native
trace. The host corrected its exit-receipt check before releasing
the four finer cases. The full temporal order requires their outputs.
[Actual pilot, failed launch and four independent refinement starts](../../tests/reference/m2c_oblique_wave/c02-midpoint-order-pilot-20261203/verification.json)

All four finer cases finished one macro step and returned the
`materialized event clouds` resource limit while certifying the next
path. No temporal order was measured. Their last accepted positions
still form a Cartesian product. Some cells in a column have different
fluid-velocity words. The `--diagnose-motion` selection records
the initial and frozen velocity words, private midpoint coordinates,
volumes and centroid offsets before checking the next path.
[Original four failures and accepted prefixes](../../tests/reference/m2c_oblique_wave/c02-midpoint-order-second-step-failures-20261203/verification.json)

The instrumented two-step replay reproduced every original physical
record. Within a second-step starting layer, the largest spread in
the recorded frozen velocity was $6.94\times10^{-18}$. The separate
REANA reader replayed the multiply and add rounding on all 20-bit
clock nodes. It found 124 interior nodes where a starting layer
split into different coordinate words. Both endpoints and all
nodes of the finest regular 1,024-step grid kept each layer
intact. The endpoint geometry and regular sample grid alone
therefore miss these changes. The accepted-path coverage gate and
the failed temporal verdict still apply.
[Native velocity words and independent clock replay](../../tests/reference/m2c_oblique_wave/c02-midpoint-rounded-layers-20261203/verification.json)

A separate audit used the original second-step position and velocity words.
It verified that the rounded coordinate layers stay ordered without a seam
crossing over the interval. At every unsplit clock node the point set is
therefore the same Cartesian product topology with its original 81 face
keys. The audit rebuilt the 124 split clouds with the all-pairs supported
geometry used by the physical stage. All 124 rebuilt successfully.
The continuous certificate requires 157 keys, including 76 additional
ones. The rounded clouds expose only 16 of those 76, even when every key
is allowed to use the whole clock instead of its certified component.
The independent reader reproduced the exact list of split nodes. A
separate moving product control retained all 81 continuous keys.
Increasing the number of clouds searched cannot supply a witness for any
of the 60 absent keys on this registered path and clock.
[Native audit and independent tick comparison](../../tests/reference/m2c_oblique_wave/c02-midpoint-clock-coverage-20261203/verification.json)

### Rounded endpoint motion comparator

The opt-in `midpoint-rounded-endpoint-frozen-path-v1` evaluates the same
MF1 predictor and centroid regularization. For each lifted coordinate it
selects the original rounded macro endpoint and constructs a new chord
to that endpoint:

```text
x1 = RN(x0 + RN(H ν))
ν_chord H = x1 - x0              (exact dyadic equality)
x_chord(s) = x0 + s H ν_chord    (0 ≤ s ≤ 1)
```

The new path differs from the predictor's line at fraction $s$ by
$s[x_1-(x_0+H\nu)]$. The endpoint difference is bounded coordinatewise by
the sum of the half-ulp bounds of the two rounding operations. A chord
speed outside binary64, or a drift that fails to replay the rounded
endpoint words and winding, rejects the step. The trial starts from the
accepted geometry and rebuilds all rates and the kinetic certificate with
the chord speed. Each continuous component still needs its
own admissible clock witness and physical exchange. The original profile
and its failed verdict retain their original definitions.

First run the two-macro-step manufactured slab, which reaches the interval
that exhausted the original witness search. The independent reader must
verify the recorded predicted and chord velocities, exact endpoint and
rounding bounds, all 81 product faces, the three physical schedules and
the original positivity, uniform-state, volume and history limits. After
that pilot, run the remaining 1, 4, 8 and 16 counts in separate REANA
workflows. The original lower order bound of 1.8 on each adjacent halving
applies to the full new ladder. This experiment targets the uniform slab
with dyadic macro intervals. General coupled and moving-target validation
are separate.

The two-step pilot completed in 136.32 native seconds with 81 certified
faces per macro step. Both steps integrated all 256, 512 and 1,024
interval branches. The independent scalar reference bounded the final
generator error near $2.77975\times10^{-10}$. The largest endpoint rounding
perturbation was $2.40\times10^{-17}$, and the maximum uniform-primitive
and geometry-volume errors were $3.11\times10^{-15}$ and
$1.73\times10^{-18}$. The corrected review checked the original native
trace after a reader variable error. The four remaining counts were
released after the pilot review passed.
[Two-step pilot, three controls and release evidence](../../tests/reference/m2c_oblique_wave/c02-midpoint-rounded-pilot-20261203/verification.json)

All five registered refinements passed the independent uniform-slab
review. All 31 macro steps kept 81 certified product faces and completed
their three physical schedules. The lower convergence orders were
2.00294, 2.00143, 2.00054 and 1.99958. The endpoint error bound fell
from $1.11418\times10^{-9}$ to $4.33783\times10^{-12}$. Across the ladder
the maximum primitive error was $6.44\times10^{-15}$, the maximum
volume error was $2.61\times10^{-18}$ and the largest chord endpoint
rounding perturbation was $2.66\times10^{-17}$. A separate REANA control
changed one bit in a recorded chord speed and reached the exact endpoint
rejection. This passes the registered uniform-slab temporal check for
the rounded-endpoint profile. General state-dependent motion and the
coupled moving-MHD gates remain open.
[Complete refinement ladder and independent reader control](../../tests/reference/m2c_oblique_wave/c02-midpoint-rounded-ladder-20261203/verification.json)
