# Use the parser from Blood

![Multipart wire format and events](parser.svg)

[parser.blood](../pkg/multipart/parser.blood) takes slices of bytes and says what
they start with. It has no access to files, the network or any other host feature.

Add `pkg/multipart` to your workspace members and
`Dep { name: "multipart", caps: [] }` to your package's `deps`. The
[command-line reader](../app/main.blood) is a complete example.

1. **Create one parser per upload.** `multipart.Parser.new(boundary, multipart.Limits {})`
   takes the boundary from the Content-Type header, without leading hyphens. It
   returns `.None` if the boundary is empty, over 256 bytes or contains a line break.
2. **Call `parser.step(unread)`** and match on the event:

   | Event | Meaning |
   | --- | --- |
   | `.More` | Undecided. Keep every unread byte, add more input and call again. |
   | `.Begin` | The first part begins. |
   | `.Header { colon, value_start }` | The name is `unread[..colon]`. The value is `unread[value_start..parser.used - 2]`. |
   | `.HeadersDone` | The part's body follows. |
   | `.Data` | `unread[..parser.used]` belongs to the body. |
   | `.Next` | This part ends and another begins. |
   | `.Close` | The last part and the message end. |
   | `.Empty` | The message ends without any parts. |
   | `.Skip` | Nothing to handle. |
   | `.Invalid(problem)` | Reject the upload and discard what it produced. |

3. **Drop the first `parser.used` bytes** after handling the event.
4. **Require `parser.finished()`** once the input ends. Without it, the upload was cut short.

`Limits` sets `max_headers` (8) and `max_header_size` (4,224 bytes per line).

Header values are raw bytes. Only leading spaces are removed, so a value can hold tabs or
control characters. Check values before using them in paths, logs or other headers.

## Read whole parts instead of events

`parser.next_piece(input, from)` answers a simpler question: which part is this, and which
bytes belong to it? A small file takes one call instead of six. The Python package's
`read_parts` uses it.

The [`Piece`](../pkg/multipart/pieces.blood) it returns has the part's `head` if one begins, its `body`, and
whether the part `ends`. All positions point into `input`. Then check `progress`:

- `.Ready`: call again from `piece.end`.
- `.More`: keep the bytes from `piece.end` on, and add more input. Headers are only reported whole, so
  this can include a part's first header lines.
- `.Invalid(problem)`: reject the upload.

`head.name` and `head.filename` are filled in when `head.plain` is true. Otherwise the header is
written in an unusual way, and you need to read it from `head.lines`. Use either `step` or
`next_piece` for a whole upload, not both.
