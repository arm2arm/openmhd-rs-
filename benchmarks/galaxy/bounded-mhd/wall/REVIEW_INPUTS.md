# Conducting wall pressure and flux checks for the isolated disc

Proposed on 27 December 2026 UTC. Subject to independent review before
execution. This packet fixes inputs for the W1–W5 algebra only. The
boundary fit, moving stage and physical reflection are separate gates.

## Source and input identity

Use the [pressure contract](../../../../docs/galaxy/WALL_RIEMANN_SPEC.md)
and [conducting profile](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md)
from 48d2cd14947e437cdcbb8f5066093c63f623e497. The SHA-256 digests of the
two specifications in that order are
`0afaf920c3eef58ae3ffe8b9d1f9d1db13455f480057e82bb76001620b1d6bdd` and
`2d5c189ab185f9e7db753fea344eb087efee7bf45163916cdf2f431869c2c14a`.

[incidents.jsonl](incidents.jsonl) is the authoritative list of 252
incident states. SHA-256 is
`53a2e366ac6278fb57b97dffcd9a9e289146d9f18928a8a178452eb3c35b3a19`.
[inputs.py](inputs.py) serializes the 14 incident states, six signed
normal directions and three joint boosts. Convert each hex value to
binary64 exactly. Use density and incident thermal pressure 1, code
permeability 1 and gamma 5/3. No sources. The wall speed and gas velocity
are both laboratory velocities. Do not repair their rounding by recovering
the intended normal speed from the case name. The two threshold cases
per orientation and boost require strict rejection of positive gas.
Rounding can put their exact input on either side of the threshold.
All other expected branches are predictions that the oracle must check.

Use domain [0,1]³, area 1, point at the centre of the selected unit
face, moment origin at the box centre plus (1/8, −1/4, 1/16), time 0,
quadrature interval 1/32, weight 1. The wall moves with the entire box.
Use gas ID 0000000000000001000000000000002a, geometry epoch 5, state
epoch 8, time epoch 13, and patch (axis, outward sign). Associate each
wall exchange with its input digest. Do not allocate an exterior ID.

## Independent comparison

Run [reference.py](reference.py) once per literal with Python's decimal
arithmetic at 115 and 145 digits. The fan uses W2 with q = u³. Split
the interval so the linear argument of the square root increases by at
most a factor two. About each midpoint, the dimensionless expansion
variable has magnitude at most 1/3. Integrate even terms of the binomial
series over the symmetric interval. The ratios of successive integrated
absolute terms are at most 1/9, so after a term below 10⁻⁹⁷ the remaining
sum is below 10⁻⁹⁷/8 before multiplying by the panel scale.

For the shock, use momentum to eliminate total pressure from the W4
energy jump. Write h = r − 1 and T = h P₀ + r a². At unit density,
h times the post-shock thermal pressure is T − h m r². Multiply the
specific energy jump by h r and solve for r on [1,4]. The two roots
use bisection with 320 halvings on their respective physical intervals.
The oracle must report positive pressure and density outside vacuum and
agreement of the two decimal calculations to 10⁻⁸⁵ absolute. Keep the
reference uncertainty limit of 10⁻¹³ of incident pressure and fast speed.
The independent reviewer must check the error budget and the literal
threshold classification before these data can qualify a production solve.

## Candidate gates

Use a separate fresh REANA workflow for each case of each phase. Request
one CPU and 2 GiB for five minutes with one native and one Rayon thread.
Verify the immutable scripts, input and binary hashes first. Retain the
branch, bracket, iteration and uncertainty records, shock speed or fan
speeds, stationary and moving-frame flux, wall impulse, work, torque,
normal EMF and signed gas and support ledgers. Apply laboratory work only
once. Keep raw mirrored HLL and HLLD traction and completion pressures
separate. Report the negative receding HLL control at a = −1.

Require the reference state, entropy and conservation jump comparisons
of W1–W5 to 10⁻¹⁰ in incident units. Require both the velocity residual
over max(fast speed, |a|) and the enclosing total pressure width over
initial total pressure to be at most 10⁻¹². Verify oracle enclosure, exact
zero mass, tracer and induction flux, and rotation, boost, impulse,
torque, work and EMF identities within 10⁻¹² of fixed incident scales.
The cold and metal fractions are 1/4 and 1/64. Compare density in
initial density units, field in sqrt(initial total pressure) units,
pressure in initial total pressure units, velocity in the above velocity
units. Use their dimensional products with unit length, area and the
specified time weight for the integrated exchanges. Record absolute
errors too. Do not clip negative traction or replace an uncertain
physical pressure with the interior solver's completion.

For separate rejection cases use rest-xp-0 and change exactly one input.
All must reject with no committed state or ledger change. Change geometry
epoch to 4, state epoch to 7, time epoch to 12, patch to x minus, gamma
to 1.4, code permeability to 2, density to zero, thermal pressure to −1,
normal field to 1/8 or normal velocity to the largest finite binary64.
For forced uncertainty use double-xp-0 and limit bisection to zero
iterations. For vacuum and threshold use the corresponding rows of
the incident file. Preserve every failure and stop dependent work.
