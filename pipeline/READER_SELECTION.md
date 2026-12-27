# Which answer should the reader return?

![The same four policies run on Python and Blood evidence](reader-selection.png)

The [diagnostic](READER_TRACE.md) separates a wrong span inside a passage
from a correct local winner that loses to another passage. This experiment
targets the latter decision and the choice to abstain. It leaves the SDK
and HTTP defaults unchanged.

| Policy | Candidates | Decision |
|---|---|---|
| raw | First three hits | #75 reader, largest sum of start and end logits |
| first | First hit | Same scoring rule with less context |
| margin | First three hits | Choose the window with the strongest local lead |
| selective | First three hits | Use margin, decline if the lead is below 6.629652261734009 |

For each window, compare its winning span with the best span entirely
to its left or right. A window with no rival gets a lead of zero.
Overlap across windows provides no extra votes. A constant shift in all
logits inside one window cancels out of the difference. Differences can
still depend on context length and the number of plausible answers.

The threshold is the linearly interpolated lower quartile of 96 winning
leads from [the two old sets](READER_TRACE.md). Ties are accepted.
This SQuAD 1 reader was trained for answer extraction. The lead is a
heuristic, with no probability interpretation. Reproduce the diagnostic
on the old set only. Keep the committed cutoff fixed for the new data.

~~~sh
# Use the wheel and datasets described in READER_CASES.md.
python -m unittest pipeline.test_select
python -m pipeline.select_reader > development.json
python -m pipeline.reader_eval baseline.jsonl > decisions.jsonl
~~~

[Capture baseline.jsonl](READER_CASES.md) from the original reader.
Both splitters independently build an index, retrieve and run inference.
Require identical order, scores, decisions and source positions for
both engines, and compare the raw policy to the frozen predictions.
The same inference windows serve multiple decisions within an engine.
Do not derive latency from this reuse.

Report exact, wrong and declined counts on all attempted questions per
group. Coverage is the answered fraction. Precision is exact divided by
answered. On impossible paragraphs a refusal is desirable. Keep it
distinct from a correct span. The paired removed-volume group measures
behavior with missing reference evidence, not universal unanswerability.

A policy can look more precise just by answering fewer questions.
Count how many previously correct answers were lost and how many wrong
answers were avoided. Inspect whether the reader had any context before
crediting the threshold with a refusal.
