# The first finer clock submission stopped at the parser

The [initial run plan](../TIME_TAIL.md) used C = 1536, 3072, 6144 and
12288 to reach one common endpoint after J = 8, 16, 32 and 64 steps.
Build `e71b16482c` accepted the new controls at the layer interface.
The generic coupled driver still treated C as the executed step count.
It rejected both 6144 and 12288 before evaluating the initial state.

The [build and run receipts](provenance.json) and [time reader
checks](reader-tests/provenance.json) cover 35 passing controls,
four completed calculations and four failed processes. The 16-step
execution test did not reach the 4096 limit. The earlier matrix
test validated only the layer interface. Each failed process had
exit code 1 with the same diagnostic. See the [Drift 32-step](drift-scaled-16-6144.txt),
[Drift 64-step](drift-scaled-16-12288.txt), [linear 32-step](linear-scaled-16-6144.txt)
and [linear 64-step](linear-scaled-16-12288.txt) logs. There are no
transfer files for those four jobs. The completed eight-step files
match [the previous archive](../refinement/) exactly.

Keep these receipts distinct from the corrected run. An execution
failure offers no measurement of convergence. See the [registered
correction](../TIME_TAIL.md#driver-correction-before-the-second-submission)
for the restricted parser change and the complete repeat plan.
