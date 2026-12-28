# The decisions, in plain words

Each entry says what was decided, why, what it costs, and what would change it.

## What the parser has to get right

An upload with one text field looks like this on the wire. `edge` is the *boundary*, a
marker the browser picks:

```
--edge
Content-Disposition: form-data; name="note"

hello
--edge--
```

Three things make reading it harder than it looks:

- **Reads cut anywhere.** The network may deliver `--ed` now and `ge` later.
- **Files can contain anything**, including text that looks almost like the boundary.
- **The line break before a boundary belongs to the boundary**, not to the file. Get that wrong
  and every file gains two bytes.

## The parser

### It points into your bytes and does not copy them

**Decision.** The caller keeps the bytes. The parser answers "the next 4,000 bytes are file
content", and the caller uses them and drops them.

**Why.** Nothing is copied inside the parser, and memory stays flat however large the file is.
Only a few undecided bytes are kept between reads: a possible boundary or an unfinished header line.

**Cost.** The caller must drop exactly as many bytes as the parser says. The Python package does this for you.

### "I can't tell yet" is a normal answer

**Decision.** When the bytes so far could still become a boundary, the parser
answers `More` and decides nothing.

**Why.** It is what makes the result the same however the network splits the upload. The tests
check it by splitting the same uploads at every position.

### An upload without its closing marker is an error

**Decision.** `finalize()` and `read_parts` raise if the last `--edge--` never arrived.

**Why.** python-multipart finishes without an error in that case, so an app can save half
an upload and report success. An app can check for this itself, but it has to know to.
Servers already notice a dropped connection. This covers a request that looks complete and is not.

**Cost.** It is deliberately not identical to python-multipart. A client that leaves
the marker out works there and fails here.

### Headers are limited to 8 per part and 4,224 bytes per line

**Why.** Without limits, a client could make the server hold an endless header in memory. The numbers
are python-multipart's own defaults, and both can be changed, as they can there.

### A part can have headers and no body

**Decision.** Right after a part's headers, a boundary counts even without its own line break.

**Why.** The blank line that ends the headers already supplied one. The format's standard,
[RFC 2046](https://www.rfc-editor.org/rfc/rfc2046#section-5.1.1), allows it. The first version missed
this: an empty field could swallow the file after it. Browsers, curl and the common
HTTP libraries do not send this shape, but another client can.

## Connecting it to Python

### Python calls Blood inside the same process

**Decision.** Blood compiles into a Python extension module. A small C file,
[native/python.c](../native/python.c), turns the parser's answers into Python objects.

**Why.** A separate process or service would add another copy and another thing to run.
The first version used `ctypes`, which needs no C, but each call took about a microsecond. For uploads
that arrive one network packet at a time, that cost more than the parser saved.

**Cost.** About 180 lines of C to maintain. All parsing stays in Blood. The C uses only
Python's stable interface, so one build works on Python 3.11 and later.

**Without C.** The `ctypes` version is still there and passes the same tests. Set
`BLOOD_MULTIPART_BRIDGE=ctypes` to use it.

### Small files take one answer, not six

**Decision.** For `read_parts`, Blood reports a whole part at once: its name, filename, type
and the bytes that have arrived. One call returns up to 32 of these.

**Why.** Reporting the start, each header, the end of the headers, the data and the end separately made
Python handle six events per file. That took longer than the parsing.

**Cost.** Headers cut in half by a read are read again when the rest arrives. The default header limits
keep that small. If you raise them a lot, a client that sends large headers in tiny pieces costs more
CPU time. Blood reads names only in the spelling browsers and curl use, and Python handles
the rest, such as escaped quotes.

### Nothing is kept while an upload waits

**Decision.** The package drops each chunk as soon as it has been read, except for an undecided tail
that could still become a boundary.

**Why.** Thousands of slow uploads can be open at once. Keeping the last chunk would cost each of them
64 KiB or more.

**Limit.** An upload that stalls inside a part's headers keeps those headers, up to about 34 KB
with the default limits.

### Python holds a number, not a pointer

**Decision.** Blood gives each parser an ID and checks it on every call.

**Why.** If Python used a parser after closing it, a raw pointer could reach freed memory and
crash the server. A stale ID only raises an error.

### Apps use `read_parts` instead of patching FastAPI

**Decision.** `read_parts` reads the raw request stream, which FastAPI officially supports.

**Why.** Swapping the parser inside FastAPI's own forms means replacing a private name, and any
upgrade could break that. It would also gain little, because FastAPI saves each file before
your code sees it. The tests still do the swap, to prove the callback class is compatible.

**Cost.** An app has to change its upload function to benefit.

### aiohttp apps switch with one line

**Decision.** For [aiohttp](https://docs.aiohttp.org), the package has a middleware, a function that aiohttp runs
around every request. It makes `request.multipart()` use Blood for that request only.

**Why.** aiohttp reads uploads with its own Python code, several steps per file, so
it has more to gain than FastAPI. ComfyUI runs on it. aiohttp's `request.post()` calls `request.multipart()`
itself, so forms are covered too, and an app's upload code does not change.

**Cost.** The reader extends aiohttp's own classes and relies on some of their internal names. The tests compare
the two readers on the same uploads, so an aiohttp upgrade that breaks this shows up there.

### Asking for the next piece is what reads the next piece

**Decision.** `read_parts` never reads ahead.

**Why.** If storage is slow, the app asks more slowly, and the server stops accepting more from
the client. Nothing piles up in memory.

## The project

### python-multipart is the referee

**Decision.** Tests compare every header, byte and part with python-multipart 0.0.37, on
sample uploads and random ones.

**Why.** It is what FastAPI already uses, so matching it is the most useful meaning of "correct".

**Limit.** If both had the same bug, these tests would not see it.

### Blood's version is pinned

**Why.** Blood is at 0.0.25 and still changing. Pinning keeps a compiler change from looking like
a parser change. The parser gave the same results on 0.0.23 and 0.0.25.

### Linux x86-64 only

**Why.** One build to test. Blood can target other systems. The next one worth adding is Linux on ARM.

### Only the upload parser is in the package

**Decision.** The earlier `blood-ingest` package also split text, ranked search results and stored
snapshots. This one leaves all of that out.

**Why.** By the project's own measurements, the parser made no reliable difference to search. Keeping both
made it hard to say what the project was.
