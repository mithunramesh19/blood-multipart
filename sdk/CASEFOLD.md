# Should we fold text before joining it?

From the new-wiki profiling checkout, use the same installed wheel as
[the original diagnostic](PROFILE_WIKI.md). The script copies the package
into private temporary directories. One copy folds each passage before
joining the text. The installed package stays unchanged.

```sh
python sdk/casefold.py > /tmp/fold.jsonl 2> /tmp/fold-memory.jsonl
```

[Eight alternating pairs](sdkfold.jsonl) gave median wall times of
117.33 ms for the original and 123.41 ms for the prototype. The prototype
won three of eight pairs, median paired speedup 0.941×. Every build
verified all rows, term posting lists and 48 top-three rankings.
The [untimed memory probe](sdkfold-mem.jsonl) reduced peak traced Python
allocations in the Blood encoder from 26.80 to 14.70 MiB. Folding shorter
strings individually avoids a large corpus-wide Unicode transformation.
Allocator measurements exclude native SQLite buffers. This trades speed
for lower temporary allocations on the recorded sample. Keep the current
default. Test real process caps before choosing another lifetime policy.

[Repeating the script](fold-replay.jsonl) produced four of eight faster
builds for the prototype and a median paired speedup of 0.971×. The
[allocation repeat](fold-replay-memory.jsonl) again peaked at 14.70 MiB
for the all-Blood encoder and inversion. The temporary-memory reduction
replicated more consistently than any change in latency.
