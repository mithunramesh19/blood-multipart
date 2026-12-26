"""One wire format and scoring rule for both FastAPI servers."""
from hashlib import sha256
from math import ceil

CLIENTS = (1, 10, 50, 100)
SIZES = (256 * 1024, 2 * 1024**2)


def fixture(size):
    """Generate once outside timing. Include every byte, including NUL and CRLF."""
    data = (bytes(range(256)) * ceil(size / 256))[:size]
    body = (b'--bench-v1\r\nContent-Disposition: form-data; name="caption"\r\n\r\nQ4\r\n'
            b'--bench-v1\r\nContent-Disposition: form-data; name="file"; filename="sample.bin"\r\n'
            b'Content-Type: application/octet-stream\r\n\r\n' + data + b'\r\n--bench-v1--\r\n')
    expected = dict(filename="sample.bin", size=size, sha256=sha256(data).hexdigest(), caption="Q4")
    return "multipart/form-data; boundary=bench-v1", body, expected


def verify(actual, expected, parser):
    """A fallback, wrong field or corrupted file invalidates the comparison."""
    if actual != dict(expected, parser=parser):
        raise ValueError(f"Unexpected upload result for {parser}: {actual!r}")


def metrics(size, seconds, latency_ms):
    """Divide useful bytes by wall time. Concurrent request durations overlap."""
    samples = sorted(latency_ms)
    count = len(samples)
    return dict(mib_s=size * count / 1024**2 / seconds,
                **{f"p{p}_ms": samples[ceil(count * p / 100) - 1] for p in (50, 95, 99)})
