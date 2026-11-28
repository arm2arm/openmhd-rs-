# Which moving image planes can cut a 3D Voronoi cell?

For one real owner \(i\), the affine path of each relative periodic-image position is \(d(s)=x_j-x_i+L(w_j-w_i+n)+sH(v_j-v_i)\) for \(0\le s\le1\). Here \(w_i\) is the stored integer winding of the primary-box position \(x_i\), and \(n\) is an additional trajectory-image offset. The bisector inequality in owner coordinates is \(2d\cdot y\le d\cdot d\). Six axis images of the owner enclose \(|y_a|\le L_a/2\). [Finite-plane specification, CL2–CL3](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md#2-a-finite-complete-plane-inventory)

The enclosing box gives the finite image bound \(R_2=L_x+L_y+L_z\). If \(q_a\) is the relative path before adding \(nL\), keep the closed index range from \(\lceil(-R_2-\max q_a)/L_a\rceil\) to \(\lfloor(R_2-\min q_a)/L_a\rfloor\) on each axis. An exact integer search computes both endpoints. It rejects an unrepresentable image or an exhausted plane budget. In a translating bounded cuboid the inventory consists of the other real generators and the six physical walls. Affine wall clearance must be strictly positive at both endpoints. The pair collision check solves for a common zero of all three separation coordinates throughout the interval.

## Exact decision on the enclosing box

The smallest slack at a fixed time is \(g(s)=|d(s)|^2-\sum L_a|d_a(s)|\). A linear functional attains its maximum at a box corner, so \(g\) is also the minimum of the eight quadratics \(Q_\sigma(s)=|d(s)|^2-\sum\sigma_a L_a d_a(s)\). For \(Q=As^2+Bs+C\), \(A=|H(v_j-v_i)|^2\ge0\). The minimum occurs at the start if \(B\ge0\), at the end if \(2A+B\le0\), or in the interior, where its sign is that of \(4AC-B^2\). A plane is discarded only if all eight minima are strictly positive. At equality it remains a candidate. Each decision records its image and either a witness corner or the endpoint/interior selection for every corner. Redundant own-image edge and point contacts have separate records.

## Registered comparisons

Use all 108 original bounded and periodic S20 trajectories, all 69 owners on every path, and the complete raw integer-image product for each ordered pair. The executable receives only the original binary64 path, image and domain words, a constant zero wall velocity, and a per-owner budget of 100,000 planes. Retain the ordered decisions and the wall identities. Require exact coverage of every raw image and exact agreement with an independent calculation of the box slack on intervals split at the coordinate zeros of \(d(s)\). Check the complete eight-corner witness for each strictly pruned moving plane and the recorded nonpositive witness for every retained candidate. The D–E zero-image competitor must survive in both owner charts on all paths. All six axis permutations in each of the 18 trajectory groups must reproduce the counts. One workflow per native test and per path uses one CPU and 2 GiB after a separately recorded build.

Eight native controls cover own-image contact dimension and exact budget, last-bit equality, an interior-only contact missed at both endpoints, paths exceeding one box and extreme common winds, unsampled collision and a one-ulp near miss, translating walls, all oriented positive faces of a separately built eight-cell mesh, and invalid inputs. The three polynomial controls continue to run with the same build.

The next geometric decision is whether a candidate plane is an actual positive-area face after clipping by the other planes. This inventory and the [five-site event clock](CIRCUITS.md) supply inputs for that decision.

## Measured plane choices

The native inventory and the independent rational calculation agreed for all 7,452 owner trajectories on 54 periodic and 54 bounded paths. On the periodic paths the inventory examined 61,821,036 image planes. Of the 60,546,744 planes belonging to other generators, 56,849,256 (93.89%) stayed strictly outside the owner's enclosing box for the entire timestep. The other 3,697,488 remained eligible for clipping. The plane between D and E survived in both orientations on every path, including the shortest contact. All 18 groups reproduced their counts under all six axis permutations.

![Three-dimensional image positions viewed from one cell and counts of the independently checked plane decisions](../../../tests/reference/m2_kinetic_planes/ff2b0abfd6/planes.png)

The periodic totals also include the owner's own images. On the bounded paths every owner retained its 68 other real generators and six physical walls. This gives 253,368 pair constraints and 22,356 wall constraints. Confirming a positive-area face requires intersecting the surviving constraints.

A release build, 11 controls, 108 native paths and 108 independent per-path comparisons ran on REANA. A further workflow checked those records together and reproduced the offline summary byte for byte. One original create request returned a transport error. Three exact-name queries found the workflow absent before its single version was created and started. [Measured counts](../../../tests/reference/m2_kinetic_planes/ff2b0abfd6/summary.json) · [Joint REANA result](../../../tests/reference/m2_kinetic_planes/ff2b0abfd6/reduction.json) · [Original creation history](../../../tests/reference/m2_kinetic_planes/ff2b0abfd6/creation-history.json).
