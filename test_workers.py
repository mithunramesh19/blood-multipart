"""Exercise the warm benchmark workers with real loopback TCP connections."""

import http.client
import select
import socket
import subprocess
import sys
import unittest


def body_for(parts):
    return b"".join(
        b'--upload-demo\r\nContent-Disposition: form-data; name="part"\r\n\r\n'
        + data + b"\r\n" for data in parts
    ) + b"--upload-demo--\r\n"


class Workers(unittest.TestCase):
    def request(self, addr, body, expected, missing=0):
        headers = (b"POST /upload HTTP/1.1\r\nHost: localhost\r\n"
                   b"Content-Type: multipart/form-data; boundary=upload-demo\r\n"
                   + f"Content-Length: {len(body) + missing}\r\n".encode()
                   + b"Connection: close\r\n\r\n")
        with socket.create_connection(addr, timeout=5) as conn:
            conn.sendall(headers + body)
            # A short body must terminate the read, even after a valid delimiter.
            if missing:
                conn.shutdown(socket.SHUT_WR)
            with http.client.HTTPResponse(conn) as response:
                response.begin()
                if expected is None:
                    self.assertEqual(response.status, 400)
                    return
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader("Connection").lower(), "close")
                self.assertEqual(response.getheader("Content-Length"), str(len(str(expected))))
                self.assertEqual(response.read(), str(expected).encode())

    def exercise(self, command, chunk):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            addr = listener.getsockname()
            proc = subprocess.Popen(command, stdin=listener, stdout=subprocess.PIPE)
        try:
            self.assertTrue(select.select([proc.stdout], [], [], 5)[0], "worker never ready")
            self.assertEqual(proc.stdout.readline(), b"READY\n")
            # A one-byte read splits every delimiter. Larger reads exercise
            # coalesced headers, multiple parts and the full benchmark sizes.
            binary = bytes(range(256)) + b"\r\n--upload-demo-X\x00"
            self.request(addr, body_for([binary]), len(binary))
            self.request(addr, body_for([b"abc"])[:-3], None)
            self.request(addr, body_for([b"abc"]), None, missing=1)
            self.request(addr, body_for([b"", b"xy", b"z"]), 3)
            self.request(addr, body_for([b""]), 0)
            if chunk > 1:
                self.request(addr, body_for([b"a" * 1024] * 1024), 1024**2)
                self.request(addr, body_for([bytes(range(256)) * 4096]), 1024**2)
            self.assertIsNone(proc.poll())
        finally:
            proc.kill()
            proc.wait()
            proc.stdout.close()

    def test_python(self):
        for chunk in (1, 65536):
            with self.subTest(chunk=chunk):
                self.exercise([sys.executable, "pyworker.py", str(chunk)], chunk)

    def test_blood(self):
        for chunk in (1, 65536):
            with self.subTest(chunk=chunk):
                self.exercise(["./blood-multipart", "worker", str(chunk), "http"], chunk)
