"""Persistent python-multipart worker. Only for the private loopback benchmark."""

import socket
import sys

import python_multipart


def count_upload(conn, chunk):
    # The first socket read may contain the entire request, or just one byte.
    data = b""
    while True:
        block = conn.recv(chunk)
        if not block:
            raise ValueError("incomplete headers")
        data += block
        end = data.find(b"\r\n\r\n")
        if end > 8192 or (end < 0 and len(data) > 8192):
            raise ValueError("oversize headers")
        if end >= 0:
            break
    head, body = data[:end], data[end + 4:]
    request, *headers = head.split(b"\r\n")
    if request != b"POST /upload HTTP/1.1":
        raise ValueError("unexpected request")
    fields = {}
    for line in headers:
        key, colon, value = line.partition(b":")
        if not colon or key.lower() in fields:
            raise ValueError("invalid header")
        fields[key.lower()] = value.strip()
    if fields.get(b"content-type") != b"multipart/form-data; boundary=upload-demo":
        raise ValueError("unexpected content type")
    length = fields.get(b"content-length", b"")
    if not length.isdigit() or b"transfer-encoding" in fields:
        raise ValueError("expected fixed length")

    size = int(length)
    if not 0 < size <= 1 << 30:
        raise ValueError("unsupported request size")

    count = 0
    complete = False

    def on_data(data, start, end):
        nonlocal count
        count += end - start

    def on_end():
        nonlocal complete
        complete = True

    parser = python_multipart.MultipartParser(
        b"upload-demo", {"on_part_data": on_data, "on_end": on_end}
    )
    remaining = size - len(body)
    if remaining < 0:
        raise ValueError("unexpected bytes after body")
    if body:
        parser.write(body)
    while remaining:
        block = conn.recv(min(chunk, remaining))
        if not block:
            raise ValueError("incomplete request")
        parser.write(block)
        remaining -= len(block)
    parser.finalize()
    # finalize() alone can silently accept an unfinished multipart body.
    if not complete:
        raise ValueError("missing closing delimiter")
    return str(count).encode()


def serve(listener, chunk):
    while True:
        conn, _ = listener.accept()
        with conn:
            try:
                try:
                    result = count_upload(conn, chunk)
                    status = b"200 OK"
                except ValueError:
                    result = b""
                    status = b"400 Bad Request"
                conn.sendall(b"HTTP/1.1 %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s"
                             % (status, len(result), result))
            except OSError:
                # A dropped connection must not kill the next trial.
                continue


if __name__ == "__main__":
    chunk = int(sys.argv[1])
    if not 1 <= chunk <= 1048576 or python_multipart.__version__ != "0.0.37":
        sys.exit("Expected 1–1048576 bytes per read and python-multipart 0.0.37")
    with socket.socket(fileno=0) as listener:
        print("READY", flush=True)
        serve(listener, chunk)
