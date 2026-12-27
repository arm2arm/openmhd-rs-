# How the initial field changes core rotation

The vertical field reduced the final specific angular momentum
relative to the zero-field partner in all eight pairs. The core
still gained specific angular momentum on 16³ with self-gravity.
The [previous change of sign](../RESULTS.md#the-sign-of-the-specific-angular-momentum-change-depends-on-resolution)
persists. A paired difference and an absolute change answer
different questions.

## Same gas, gravity and clock

Write j = Lz/M for the fixed cube [3/8,5/8)³. The first two columns
give 100(j₁/j₀ − 1) at t = 1/8 for positive spin. The next column
subtracts the zero-field change from the guide change. The initial
masses and momenta matched exactly across the two field choices
at each resolution. Reversing the spin reproduced the normalized terms and
the transport diagnostics to within 4.45 × 10⁻¹⁶.

| Gravity | Grid | Zero field | Bz = 1/8 | Guide minus zero, percentage points |
|---|---:|---:|---:|---:|
| On | 8³ | +0.28524% | −0.28402% | −0.56926 |
| On | 16³ | +4.77675% | +4.55204% | −0.22471 |
| Off | 8³ | −3.10310% | −3.74338% | −0.64027 |
| Off | 16³ | −0.40403% | −0.61304% | −0.20901 |

With self-gravity on, adding the field changed the mass gain from
5.9480% to 5.9152% on 8³ and from 10.5794% to 10.5659% on 16³.
The corresponding gains in axial angular momentum were 6.2502%
and 5.6144% on 8³, and 15.8615% and 15.5989% on 16³. Magnetic
energy in the cube rose by 10.1634% and 16.5160% in the guide
cases. No mass flowed out of either z face with gravity on. This
fixed region exchanges mass through other faces. Its field energy
does not track a particular parcel.

## Where the difference enters

Use the [signed decomposition](../specific.py) of the angular
momentum and mass increments for each case before subtraction.
The table gives the guide-minus-zero contributions in percentage
points. The lever-arm term shifts face impulses to cell centres.

| Gravity | Grid | Boundary | Lever arms | Direct torque | Mass |
|---|---:|---:|---:|---:|---:|
| On | 8³ | −0.60442 | +0.00579 | +0.00012 | +0.02925 |
| On | 16³ | −0.23398 | −0.00181 | +0.00007 | +0.01101 |
| Off | 8³ | −0.64245 | −0.00994 | 0 | +0.01211 |
| Off | 16³ | −0.20759 | −0.00064 | 0 | −0.00077 |

Boundary transport dominates the difference. It contains the full
numerical momentum flux, including changes in gas motion. Subtracting
the gravity-off contrast from the gravity-on contrast gives +0.07101
points on 8³ and −0.01570 on 16³. Even the sign of that interaction
depends on resolution. This short periodic test cannot establish
a converged magnetic braking rate, a separate Maxwell torque, an
escaping wind or high-contrast collapse.

## Checks and replay

The [52 REANA records](rows/provenance.json) from 27 December 2026
UTC include 13 exact Rust tests, 23 reader controls and all sixteen
histories on one release built at `37f04ba34a`. The [registered
comparison](PROTOCOL.md) used the same MHD update in each field pair.
Every guide log and native face digest reproduced the corresponding
32-step record from the earlier study. The largest initial integral
error was below 8.68 × 10⁻¹⁹. Initial pressures matched exactly.
All zero-field histories retained zero field and zero divergence
in the least-squares trace, arithmetic face and limited face
measurements. The largest cell-step residual was below 2.78 × 10⁻¹⁶.
The signed j budgets closed within 8.92 × 10⁻¹⁶ in fractional units.

Use `python3 -B contrast.py rows | cmp - results.json` here to
verify the paired [reduction](results.json), including both signs.
The compact case records include both regions and identify the
native streams held in each workflow. Repeating the face-by-face
reduction requires those streams.
