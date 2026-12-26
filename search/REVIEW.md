# Reviewing a search experiment

Use the checks that apply to the claim. Start with the decision a different
result would change.

- [ ] **Check one answer by hand.** Follow the recorded path and character
  offset to the supporting text. Does the question use the same units and
  event as the evidence? [PR #26](https://github.com/mithunramesh19/blood-multipart/pull/26)
  corrected file bytes to wire bytes at first text delivery. That changed
  the [128-word vector evidence score at rank one](QUALITY.md) from 1/6 to 2/6.
- [ ] **Check the comparison.** Freeze the corpus revision, questions and
  labels before scoring. Rerun every method after a correction. Check that
  each width can contain the evidence. Report the token cost when comparing
  equal numbers of passages of different lengths. Keep development results
  separate from claims about unseen questions.
- [ ] **Trace the clock.** Mark arrival, queue wait, provisional hit and
  validated hit. Try a truncated final part. A preview must remain private
  if validation fails. Check which cleanup and verification steps count
  toward [throughput and latency](BURSTS.md).
- [ ] **Check the control.** Hold inputs and worker limits fixed when
  comparing implementations. Verify equivalent output before timing.
  [Pair adjacent trials](SCANNERS.md), reverse order and show both passes
  when results diverge. Keep slow runs. A process peak shared by both
  implementations cannot establish either one's memory cost.
- [ ] **Reproduce the claim.** Run the documented commands, check expected
  counts and recompute a headline number from raw rows. Try dropping a
  required pair or corrupting a result. The report should reject the run.
  Record what would reverse the decision before changing a service default.

For upload experiments, also check [storage thresholds, file counts and
worker history](../formats/README.md#4--what-the-reviewer-challenged).
