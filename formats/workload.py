"""Use the same multipart metadata for each file except its real filename."""
from hashlib import sha256
from pathlib import Path


def payload(path: Path):
    data = path.read_bytes()
    if b"--bench-v1" in data or not path.suffix[1:].isalnum() or path.stem != "sample":
        raise ValueError("Expected a sample fixture without boundary collisions")
    body = (b'--bench-v1\r\nContent-Disposition: form-data; name="caption"\r\n\r\nQ4\r\n'
            b'--bench-v1\r\nContent-Disposition: form-data; name="file"; filename="'
            + path.name.encode("ascii") + b'"\r\nContent-Type: application/octet-stream\r\n\r\n'
            + data + b'\r\n--bench-v1--\r\n')
    expected = dict(filename=path.name, size=len(data), sha256=sha256(data).hexdigest(), caption="Q4")
    return "multipart/form-data; boundary=bench-v1", body, expected
