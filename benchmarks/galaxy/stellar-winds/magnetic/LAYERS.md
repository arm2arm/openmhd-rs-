# Vertical resolution and horizontal spacing

Registered 27 December 2026 after the [two failed full-mesh checks](SUPPORT.md).
The owner agreed to keeping the fivefold collisionless sample and both
feedback prescriptions while redesigning the gas mesh. Preserve the same
compact potential, physical scale lengths of 9 kpc and 125 pc and the
0.1 μG toroidal peak. Keep all [old results](README.md) on record.

## First local question

Can a fine vertical spacing represent the field with fewer cells in the
disc plane? At the same radius and with the same method as the [local
ladder](PATCH.md), cross 40, 60, 80 and 100 pc horizontal spacing with 5
and 10 pc vertical spacing. Each patch has 16 × 16 columns. Use enough
vertical layers to cover ±150 pc plus six extra layers on either side.
Use the same full-volume centroid fit, central four horizontal spacings,
vertical cut, immediate neighbours and two independent divergence operators.
Use the original compact vertical potential only.

For each of these eight choices run three independent cases.

* **regular** uses centred sites in the rectangular lattice.
* **columns** moves each column by at most 10% of its in-plane spacing
  in each horizontal direction. Each vertical line stays straight. The
  z positions are fixed.
* **perturbed** moves every site independently by at most 10% of the
  vertical spacing in each of the three directions. This small departure
  from exact layering tests the sensitivity to alignment. It cannot
  establish robustness during differential rotation.

Use the original deterministic stream. Draw in x, y, z order for the
perturbed layout, and once per column in x, y order for columns. Reuse
the original fixed, nonperiodic synthetic gas with γ = 5/3 and code
density and pressure one. Each job is a geometric measurement at time zero.

Apply the same limits as the isotropic patch, including peak error at
most 1%, relative volume-weighted vector L1 at most 0.1, magnetic energy
ratio between 0.9 and 1.1 and both integrated divergence ratios at most
0.1. Reject a missing, singular or overfull stencil. A spacing pair must
pass in all three layouts to advance. Among passing choices, prefer the
largest nominal volume. Preserve every failed measurement. An isotropic
control, a repeated-column check and the original source controls on
REANA precede the 24 separate jobs, each with one CPU and thread, 4 GiB
and serial native libraries.

This local study alone cannot select a production mesh. A revised
whole-box setup also needs mass, metal, momentum and energy accounting,
unchanged collisionless initial states, atmospheric resolution and
leakage checks, complete owner maps, magnetic coupling gates and matched
nonmagnetic controls before either magnetic galaxy evolves.
