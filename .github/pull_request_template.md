## How Blood helps

Name the Blood component, its input and output, and the comparison that
isolates its effect. Report a regression or tie plainly. If Blood is
outside the measured path, explain what the control tells us instead.

## User impact

What triggers the problem? Who sees it? What changes for them?

## Decision record

Repeat this section for each independent decision. Split unrelated work.

- What did we choose, and which constraint drove it?
- Which alternative did we compare under the same conditions? What benefit did we gain and what did we give up?
- Which primary sources, versions, raw results or code paths support the choice?
- What assumptions can a reviewer test? Which risks or alternatives remain unexplored?

## How to verify

List prerequisites, exact commands and expected results. Include an edge case
that should fail. Link the raw run and variability for performance claims.
Attach a screenshot or recording for interface changes.
For search experiments, use `search/REVIEW.md` to check the comparison and evidence.

## Dependencies and reversal

Name prerequisite changes. What observation would reverse this choice?
How can we roll back safely?

## Experiment coverage

Which existing decision does this test? Link the baseline and the new CI
check. State the failure that check catches, the timing boundary and what
would change your recommendation. For a preserved snapshot, follow the
[replay guide](ci/README.md).

## Show me

Lead with a readable PNG of the changed path or measured tradeoff.
Include text alternatives, units, workload, baseline, what this adds and
what remains unproven. Link the reproduction command and raw evidence.
See [examples](docs/SHOW.md).
