# Fixed boundary references for the isolated galaxy

27 December 2026 UTC. These reference calculations use prescribed data in
a conducting slip box. No fluid step, gravity, cooling or star formation
was run. The [5× galaxy resolution measurements](../stellar-winds/magnetic/README.md)
are independent of these controlled examples. The [boundary gates](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md)
still apply before any evolution.

## Records and replay

Each family in [records](records/) has one xz-compressed tar archive and
one JSON index. The index gives the archive SHA-256 and maps each REANA
workflow name with its run number to the registered result type, reference
SHA-256 and receipt SHA-256, in that order. The archives include the
preflight, reference files and receipts. To verify the inventory, inputs,
results and applicability checks without executing a solver, run
`python3 -B records.py FAMILY` here for each family below.
The optional second argument is a private tree of downloaded cases for
first collection only. An existing archive is never overwritten.

Every job ran separately with one requested and limited CPU, one thread
and the image pinned at SHA-256
`aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7`.
The adapter disabled caching, verified the compressed input on the worker
and matched the completed workflow, output and receipt before collection.
Interrupted transfers were recovered from scheduler state. Only complete
receipts and matching results count.

## Auxiliary velocity and wall reflection

The [independent literal review](auxiliary/LITERAL_REVIEW.md) covers
`5f6be12a`. The original common-denominator lookup error remains in the
history of `10b6bd28`. Separate workflows `om-aux-6e718766-preflight.1`
and `om-aux-6e718766-reducer-check.1` verified the imports and both
rejections alongside the positive reducer control. Each job used 2 GiB and
a 300 s timeout. Five interrupted kernel uploads resumed before execution.
The [kernel review](auxiliary/kernel-review.json) approves only the grid
references. All 137 outcomes match, including all 19 deliberately invalid
or unresolved cases. All 52 sets of image keys agree with their literal
lists. The 64 images of the central corner example give unit denominator
and zero normal numerator on each of its three walls.

<!-- replay: python3 records.py kernel -->

| Family | Reference disposition | Count |
|:---|:---|---:|
| kernel | AuxiliaryImageBoundaryUnresolved | 2 |
| kernel | AuxiliarySupportUnresolved | 3 |
| kernel | reject-mutant | 13 |
| kernel | reject-plane | 1 |
| kernel | value | 118 |
