# Which cosmological factors does the solver use?

Reviewed on 27 December 2026 UTC. The [fixed-mesh source](../../../crates/mhd-vector-pot/src/moving3/expansion.rs)
uses the energy and flux conventions derived below. They agree with
the final conservative system in [Pakmor & Springel, §2.2, equations
15–18](https://arxiv.org/pdf/1212.1452#page=3). Three differences from
the printed 2026 Appendix A concern the total pressure, the momentum
and energy fluxes, and the magnetic source. Keep them explicit when
comparing simulations. This review does not determine the authors'
production code or establish paper-level equivalence.

## Sources and variables

I compared pages 36–37 of [Springel, Mayer & Pakmor v1](https://arxiv.org/pdf/2609.35989v1#page=36)
with [Appendix A in HTML](https://arxiv.org/html/2609.35989v1#A1).
The PDF SHA-256 is
`6e12da18a86c57536fc26f2baf86d15d6db2e378e040a59bc9b82870b2dfcb84`.
The two versions have the same factors below. The equation labels
are A1–A6 in the PDF and 117–122 in HTML. Use v for peculiar velocity
(the earlier paper calls it u), u_g for the smoothed gauge velocity
and ε for thermal energy per unit mass. Magnetic permeability is one.
In this review the volume element is comoving and the spatial
gradient acts on x = r/a at fixed cosmic time t. Set H = ȧ/a.

    ρc = a³ρ          Pc = a³P            v = a dx/dt
    Bc = a²B          Ac = aA             φc = aφ
    q  = a v          dτ = dt/a²          γ = 5/3
    Ec = ρc ε + ρc |v|²/2 + |Bc|²/(2a)
    E* = a² Ec        P* = a²Pc           B* = √a Bc
    A* = √a Ac        φ* = a^(3/2) φc     q_g = a u_g

The ideal gas relation gives Ec's thermal term Pc/(γ−1). Flux freezing
through a comoving material surface gives constant Bc under homogeneous
expansion. The physical Maxwell stress multiplied by a³ is
(|Bc|² I/2 − Bc Bcᵀ)/a. Write Π = Pc + |Bc|²/(2a).
The pressure and magnetic terms in the ordinary MHD flux of the
starred variables then give Π* = a²Π. The project evolves these
variables in τ during the fixed-a part of its split.

## From the flux to cosmic time

Let ∂t U + ∇·F = S use x coordinates and a fixed control volume.
Divide each fixed-a flux in τ by a². In addition undo the √a
field scaling on the induction equation. For γ = 5/3 the resulting
equations, with gravity omitted, have the following fluxes.

| U | F in cosmic time | S |
| --- | --- | --- |
| ρc | ρc v/a | 0 |
| ρc q | ρc vvᵀ + Π I − Bc Bcᵀ/a | 0 |
| E* | a(Ec + Π)v − (v·Bc)Bc | ȧ \|Bc\|²/2 |
| Bc | (Bc vᵀ − v Bcᵀ)/a | 0 |
| ρc s | ρc s v/a | 0 for smooth adiabatic motion |

Here s = P/ρ^γ = P*/ρc^γ is the entropy proxy for γ = 5/3. The
specific thermodynamic entropy is cᵥ log(s/s₀) plus a constant. The
[passive ledger](../../../crates/mhd-vector-pot/src/moving3/ledger/entropy.rs)
tracks log s. A shock can produce entropy. For a comoving cell of
volume Vc the stored energy is E* Vc. Physical volumes and areas
are a³ Vc and a² times the comoving area. At a moving control surface
subtract the stored density times the surface speed. In x the speed
is v_face,pec/a per t and a v_face,pec per τ.
The momentum and energy source entries above exclude peculiar
gravity and any explicit nonadiabatic sources.

For example, the momentum flux in τ is ρc qqᵀ + Π* I − B* B*ᵀ.
For energy it is (E* + Π*)q − (q·B*)B*. In homogeneous expansion
with constant q and Bc, the thermal term in E* scales as a^(5−3γ),
the kinetic part is constant and the magnetic part is a |Bc|²/2.
Only for γ = 5/3 does the thermal term have zero derivative. A pure
source update a → b therefore adds (b−a) |Bc|²/2 per comoving
volume. In τ the instantaneous source is a² times its cosmic-time
value. The native source accumulates (b−a)/a times the old starred
magnetic energy independently of the cell update. The latter replaces
each old magnetic term by the energy of the recomputed field. The
implementation requires fixed generators, no chart translation, a
zero reference velocity, γ = 5/3 and the single total-energy closure.

| Printed v1 term | Consequence under the stated variables |
| --- | --- |
| Total pressure before A1 uses Pc + \|Bc\|²/a | Doubles the isotropic magnetic pressure even at a = 1. The energy definition on page 37 uses the half factor. |
| A2 has 1/a outside the momentum flux | With conjugate momentum stored, a factor a is missing relative to the flux above, even for zero field. |
| A3 has 1/a on the whole energy flux | The enthalpy flux needs a and the magnetic tension power needs coefficient one when written in v and Bc. |
| A3 has H \|Bc\|²/2 | At fixed nonzero Bc it integrates to log(b/a) \|Bc\|²/2. This differs from the change in the stated cell energy for an adiabatic homogeneous gas. |

The factor in A1 follows directly from dx/dt = v/a. Smooth entropy
advection in A4 and induction in A5 agree with the table. These
observations pertain to the equations as printed. No reinterpretation
of t has been applied to selected rows.

## Vector potential and gauge

Since ∇_x = a ∇_r, the physical curl relation gives Bc = ∇_x × Ac
locally. On a periodic box the curl of a periodic potential has zero
mean. The harmonic flux must be carried separately. At fixed a,
multiply A6 by a²√a to obtain the local τ equation

    ∂τ A* + ∇(q_g · A*) = q × B* + ∇φ*.

For a changing a the rescaling adds (∂τ log a) A*/2. The corresponding
source for the harmonic B* has the same half factor. The curl of
each gradient is zero in the continuum. This does not ensure that an
independent discrete divergence operator annihilates the numerical
field. For a torus, specifying the periodic gauge is a further choice.
Write B* = B₀* + curl A_per*. Use the periodic potential inside
the gauge gradient and the **total field** in the electromotive
term. With D_g = ∂τ + q_g · ∇, the fixed-a material equation becomes

    D_g A_per* = (q − q_g) × B* − (∇q_g)ᵀ A_per* + q_g × B₀* + ∇φ*.

The guide term agrees with the [stage source](../../../crates/mhd-vector-pot/src/moving3/stage.rs)
in the required zero reference frame. The auxiliary smoothing grid
origin is advected by the bulk flow during drift. Expansion alone
leaves this coordinate and the gauge offset fixed.

A6 fixes how a supplied scalar enters the gradient. It gives no independent cosmological evolution
or damping law for that scalar. Holding φc fixed during a source
substep is a project convention. The zero-scalar transverse wave
cannot establish that convention for a general gauge.

## Reproducible checks

Before executing, register exact rational substitutions for the
fluxes, ordinary limit, homogeneous source, induction and gauge terms
in [test_conventions.py](test_conventions.py). Use positive rational
square roots of a, all three coordinate directions, both zero and
nonzero fields and nonparallel velocities. Require exact equality
under the derived map and explicit counterexamples for the printed
pressure, flux and source factors. Each test runs independently on
REANA with one CPU, one thread and 1 GiB. Stage the single file and
use `python3 -B test_conventions.py Conventions.test_NAME -v`.
These algebra checks exercise no spatial solver. Retain the
[native source controls](HARMONIC.md), [failed wave ladder](RESULTS.md)
and all independent divergence diagnostics. A coupled magnetic box,
matched AREPO comparison and general cosmological cleaning test
remain open.

All [five exact substitution controls](conventions/provenance.json)
passed on REANA at `c59845356e`. At a = 1/4 with zero magnetic
field, the printed momentum and energy fluxes in the chosen normal
direction are four and sixteen times the derived ones, respectively.
At a = 1 the isotropic pressure still differs by |Bc|²/2. For the
homogeneous nonzero-field source from 1/4 to 5/16, even the lower
bound 1 − a/b on log(b/a) exceeds b−a. These checks isolate the
factors without relying on truncation or cancellation in a wave.
