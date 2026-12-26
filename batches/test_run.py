"""Check batch geometry independently of FastAPI and both parsers."""
from email.parser import BytesParser
from hashlib import sha256
import unittest

from batches.run import TOTAL, fixture


class BatchTests(unittest.TestCase):
    def test_identical_concat_and_distinct_parts(self):
        hashes = set()
        for files in (1, 2, 8):
            for threshold in (1, 4):
                mime, body, expected = fixture(files, threshold)
                form = BytesParser().parsebytes(f"Content-Type: {mime}\r\n\r\n".encode() + body)
                caption, *parts = form.get_payload()
                self.assertEqual(caption.get_payload(), "Q4")
                self.assertEqual(len(parts), files)
                content = bytearray()
                for part, info in zip(parts, expected["files"], strict=True):
                    data = part.get_payload(decode=True)
                    self.assertEqual(part.get_param("name", header="content-disposition"), "files")
                    self.assertEqual(len(data), TOTAL // files)
                    self.assertEqual(info, dict(filename=part.get_filename(), size=len(data),
                                                sha256=sha256(data).hexdigest(),
                                                rolled=files == threshold == 1))
                    content.extend(data)
                self.assertEqual(len({f["sha256"] for f in expected["files"]}), files)
                hashes.add(sha256(content).hexdigest())
        self.assertEqual(len(hashes), 1)
