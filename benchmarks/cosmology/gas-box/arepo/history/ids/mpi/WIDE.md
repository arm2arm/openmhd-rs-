# Active steering control

Before execution. The regular lattice can leave both steering corrections
inactive. Test the same step-63 manufactured fixture at the same clock
with one deterministic gas-site change. Let h = 50/16 in Mpc/h. Within
each adjacent x pair, move the even gas site by +5h/16 and the odd site
by −5h/16. Every x midpoint stays fixed. The original periodic cubic
Voronoi cells, centres, volumes and gas integrals remain correct.
The narrow pair separation is 3h/8, so the face statistic is
2/(√π × 3/8) = 3.009, above the 2.25 full-steering value in 66c498447.
Do not change any dark word, label or clock. Rebind the two companion
checksums to this separately manufactured input on REANA. Require
matching sites, expected original positions, unchanged native dark
rows, exact grouped initial IDs and matching non-clock bytes between
the input epochs. Record the four new file hashes before using them.

Only after fixture and ordinary step-64 controls succeed, run four
independent three-rank REANA jobs under the [same limits](PROTOCOL.md).
Compare the untouched steering binary's default gas output against
the combination with tracking, and the direct collapsing binary's
default against the combination with explicit collapsing and tracking.
Require exact native pairs within each motion, successful read of the
tracked pairs and complete ID permutations. Compare the output gas
sites against the same regular run after removing the initial x offset
and the uniform translation. Report whether any site actually moves
differently under the two motions. No physics accuracy or steering
performance threshold. No further steps.
