# Multipart decisions to review

[PR #1](https://github.com/mithunramesh19/blood-multipart/pull/1) tests the [Blood reader in PR #2](https://github.com/mithunramesh19/blood-multipart/pull/2). Each item describes a current assumption. Check it off once the team has reviewed it.

- [ ] **Require explicit completion.** Python can return without an exception or an end event. We treat that as unfinished so a caller can avoid saving a partial upload. Is that the right rule for empty input too?

- [ ] **Compare bytes across reads.** We join adjacent data events. Header order, casing, duplicates and part boundaries must still match.

- [ ] **Allow different failure points.** We assume callers discard partial output on error. If callers use those bytes before completion, should we also check what Blood emits before rejecting?

- [ ] **Pin the reference and compiler, not the reader.** `python-multipart==0.0.37` and Blood 0.0.25 stay fixed so failures are reproducible. CI builds the reader from the commit under test so a reader change cannot skip these checks.

## Review references

- [Run the complete and truncated upload demo](README.md#try-a-complete-upload-and-a-truncated-one)
- [Check the comparison rules](check.py)
- [Inspect the Python dependency](requirements.txt) and [how CI builds the Blood reader](../.github/workflows/parity.yml)
