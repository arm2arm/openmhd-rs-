# Why six thermal joins had no complete density bracket

Follow-up to the failed thermal cases in REANA om26-onset-1080da3a02-summary.1,
30 December 2026 UTC. This diagnostic leaves the original verdict unchanged.
Repeat exactly the six failed illuminated cases. Use the existing independent
specific-rate Python oracle with one CPU and 2 GiB per case on REANA.

Check the signed ordinary energy loss at both temperature endpoints for all
1,537 original density nodes. Where no stable sign bracket exists, record
all 1,281 temperature signs. Test whether cooling exceeds heating at every
sample, whether photoheating exceeds the atomic loss at the lower endpoint
and whether including Compton exchange reverses that lower-endpoint sign.
At nodes with a bracket, bisect the equilibrium temperature and evaluate
the regulating net loss at the inferred hot fraction. Check how many
temperature gaps and adjacent sign crossings the independent grid produces.
Compare a uniquely bracketed crossing with the unselected Rust value to 1e-8
relative. No closure is selected when there is any gap. Keep separate the
density of the first ordinary thermal state and that of the pressure crossing.
These finite scans do not certify interval coverage or a connected branch.
