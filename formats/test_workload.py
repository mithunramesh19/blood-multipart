import tempfile
import unittest
from email.parser import BytesParser
from hashlib import sha256
from pathlib import Path

from formats.workload import payload


class WorkloadTests(unittest.TestCase):
    def test_wire_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.png"
            data = bytes(range(256))
            path.write_bytes(data)
            mime, body, expected = payload(path)
            message = BytesParser().parsebytes(f"Content-Type: {mime}\r\n\r\n".encode() + body)
            caption, file = message.get_payload()
            self.assertEqual(file.get_payload(decode=True), data)
            self.assertEqual(file.get_content_type(), "application/octet-stream")
            self.assertEqual(expected, dict(caption=caption.get_payload(), filename=file.get_filename(),
                                            size=len(data), sha256=sha256(data).hexdigest()))
            path.write_bytes(b"\r\n--bench-v1--")
            with self.assertRaises(ValueError):
                payload(path)
