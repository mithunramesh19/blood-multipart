# Did the reader ever choose the annotated answer?

![Python and Blood share one reader after passage parity](reader-trace.png)

The #75 benchmark checked whether the source included the cited words.
A reader can satisfy that test and answer the wrong question. Use the
first and sixth hash-ordered questions per article for diagnosis only.
These 96 questions appeared in earlier experiments. Keep the other
questions out of any threshold search.

~~~sh
# Use an existing environment with the pinned model, dev and new-wiki data.
sh search/build_split.sh
PYTHONPATH=sdk/src python -m unittest search.test_reader search.test_windows pipeline.test_reader_trace
PYTHONPATH=sdk/src python -m pipeline.reader_trace > trace.jsonl
~~~

[Inputs](UNSEEN.md) · [Pinned tokenizer and reader](../search/reader.sh) ·
[Earlier passage selection](ADDITIONAL.md)

The Python and Blood splitters must return identical passage boundaries
and ordered SQLite top three. Only then do we run one shared ONNX reader.
This test measures neither a parser nor a language speedup. The clock
covers tokenization and model evaluation on a loaded reader.

| Outcome | Meaning |
|---|---|
| exact | Document, Unicode offset and verbatim text match a reference. |
| outside_top_three | No retrieved passage covers a complete annotated span. |
| not_representable | The span is present but cannot be assembled from at most 30 context tokens in one window. |
| lost_in_window | At least one window permits a correct span. None chose it. |
| lost_across_windows | A correct span won locally and lost when comparing window winners. |

Each row includes the question ID, ranks containing evidence and the
winning span per window. Repeated passages can contain the same answer.
A window is one model input, which can be shorter than a passage.
Windows stay in retrieval and overflow order for ties. No annotated
answer participates in selection. Diagnoses describe where the output
changed, without claiming why a neural model preferred particular words.
