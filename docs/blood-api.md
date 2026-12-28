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
