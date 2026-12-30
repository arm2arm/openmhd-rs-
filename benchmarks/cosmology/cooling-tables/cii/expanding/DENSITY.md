# Dense gas control correction before the box runs

The [first release](first-controls.json) at `8562e1d6d` passed 12 Rust
controls and four reference integrations. `reject_unsupported_carbon`
failed its fourth assertion. The eight volume histories did not start.

That test expected the cosmic mean gas density at z = 63 to be above
the star formation threshold. The [earlier volumes](../../coupled/README.md)
had winds with a kinetic fraction of 0.25 and loading 2. They used a
threshold of 1.0801 × 10⁻²² kg/m³. The fixture omitted winds. Its
direct pristine control measured 2.8673598055104375 × 10⁻²² kg/m³.
The wind energy allocation changes the thermal calibration already
present in G3. The first rejection expectation was wrong.

Preserve that exact state and require explicit acceptance without
winds. Test the same density with the earlier wind settings. Require
the measured density to fall strictly between those thresholds and
require rejection by the cloud/density guard only on the wind branch.
Separately reject a no-wind density above threshold and distinguish
this from the colder model's 2 × 10⁻²² kg/m³ table ceiling. Keep the
[registered volume limits](PROTOCOL.md), initialization, calibration
and gas equations unchanged.

Add an independent check of enrichment at the end of a source step.
At z = 63 use a manufactured, dense 4³ box with gas fraction 0.6,
initially pristine and carrying 60% of the gas mass in clouds. Set the
thermal energy as in the dense G3 test with a 10³ K cloud component
and a 4 × 10⁴ K hot component. After a fractional step of 10⁻⁵ require
positive smooth formation, newly produced metals and supernova energy
in the direct calculation. The cold-carbon policy must activate at
zero abundance, then reject the newly enriched dense trial and retain
the original stars, gravity and checkpoint bytes. These are rollback
checks, with no claim about metal rates in a star-forming phase.

The original error formatter reported a fixed 10³–10⁸ K domain even
for other models. Use a model-independent diagnostic while retaining
the exact error variant and adaptive rejection behavior. Repeat the
Rust controls before any volume histories. Keep the same independent
RK4 receipts if the physical reference and all three source hashes
are unchanged.
