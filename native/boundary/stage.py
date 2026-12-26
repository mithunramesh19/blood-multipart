"""Apply small, checked substitutions only in the temporary build directory."""
from pathlib import Path
import sys


def replace(source, anchor, change):
    if source.count(anchor) != 1:
        raise ValueError(f"Expected exactly one occurrence of {anchor!r}. Review parser changes.")
    return source.replace(anchor, change)


def stage(root, mode):
    path = root / "pkg/multipart/parser.blood"
    code = path.read_text()
    body = Path(__file__).with_name("body.txt").read_text()
    extra = ""
    if mode == "state":
        code = replace(code, "Body, Padding", "Body, Matching, Padding")
        extra = ("    if p.phase is .Matching { p.phase = .Body } "
                 "else { p.matched = 0 }\n")
        body = replace(body, "if !(event is .More) { p.matched = 0 }",
                       "if event is .More { p.phase = .Matching }")
        body = replace(body, "            return .More", "            p.phase = .Matching\n            return .More")
    elif mode != "counter":
        raise ValueError(mode)
    code = replace(code, "    priv count:", "    priv matched: u64 = 0\n    priv count:")
    code = replace(code, "    let n = p.marker.len()", extra +
                   "    if p.phase is .Body { return scan_body(mut p, d) }\n    let n = p.marker.len()")
    path.write_text(code + "\n" + body)


if __name__ == "__main__":
    stage(Path(sys.argv[1]), sys.argv[2])
