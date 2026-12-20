# Owner-held synchronized rows

20 December 2026 UTC · [Parent operator measurement](../operator-cells/README.md)

Control `83db913e` always extends the synchronized magnetic halo to
the witness writer, retaining all B rows there. The same rank collects
all raw vector rates, scalar rates and defects. This is ten binary64
values per global cell plus the incoming messages. Keep the four
arrays on the closing owners for the owner-slope path. Visit the cells
in increasing global ordinal, retaining a bounded witness interval.
Keep all legacy paths, thresholds and the native checkpoint format.

* Test identical native cell and flux witnesses for an interleaved cut
  spanning multiple intervals, including idle owners. Reject missing,
  stale, reordered, wrong-owner and changed finite rows. Exercise
  synchronized rejection, rollback, clean retry and pending restart.
  Require the same ordered magnetic mean and original 1e-9 field gate.
* Reuse the [operator-cell controls](../operator-cells/README.md).
  Run the 4³ and 8³ irregular periodic mixed windows with owner slopes
  and cap clocks in binary64, code units, γ = 5/3 and unit permeability.
  Compare serial, a two-rank prefix and a two-node four- or eight-rank
  continuation. Use one worker per rank and the last-rank restart
  reader with parent audit. Keep the four-rank rollback fault test.
  Use Slurm PMIx core binding for the continuations on both builds.
* Require byte-exact native serial versus resumed files per build
  and matching scientific payloads and physical tick histories
  across builds. Preserve positivity, geometric conservation 1e-12,
  budget 1e-10 and projection 1e-9. Compare maximum writer rows,
  witness payload, received bytes, slowest rank and peak rank RSS.
  Separate derived array bytes from measured process high-water marks.
  This test does not qualify the still-global geometry catalogue.
