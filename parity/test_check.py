"""Check how the parity harness decides whether two parses agree.

The upload samples run through python-multipart. The comparison tests
simulate Blood's output and exit code, so this suite needs no Blood binary.

Build decision
    Mock the process boundary to force failures such as a crash or a changed
    byte. CI separately runs check.py against the compiled reader to catch
    mismatches in arguments, stdin, stdout and exit codes.

AI assumptions to review
    These examples assume the event format in parity/README.md. A green
    unit suite alone cannot show that a new Blood build still emits it.

TODO: Test the CLI diagnostics for a timeout and malformed hex output.
"""

import subprocess
import unittest
from unittest.mock import patch

from check import cases, compare, normalize, reference


class ParityTest(unittest.TestCase):
    """Separate mistakes in the comparison rules from parser regressions."""

    def test_only_chunk_segmentation_is_ignored(self):
        """Allow split data while preserving part boundaries and event types.

        @see normalize for why a data byte and a marker must stay distinct.
        """
        self.assertEqual(normalize([b"D 00", b"D ff"]), [b"D 00ff"])
        # The byte 0x45 spells "E" in ASCII. It must stay data inside a file.
        self.assertNotEqual(normalize([b"D 45"]), normalize([b"E"]))
        self.assertNotEqual(normalize([b"D 00", b"E", b"D ff"]), [b"D 00ff"])

    def test_generated_binary_round_trip(self):
        """Check Python against the original binary payload, byte for byte.

        @assumption The generated body has one header and a closing --cut--.
        A near match inside the file belongs to the payload.
        """
        _, boundary, body = next(case for case in cases() if case[0] == "binary")
        status, events = reference(boundary, body, 1)
        self.assertEqual(status, "accept")
        # Strip only the framing so false delimiters remain in the expected bytes.
        payload = body.split(b"\r\n\r\n", 1)[1].removesuffix(b"\r\n--cut--\r\n")
        # This fixture emits a part start and one header before the data.
        self.assertEqual(events[2], b"D " + payload.hex().encode())

    def test_field_and_file_stay_separate(self):
        """Check a complete two-part trace against hand-written expectations.

        @assumption The upstream fixture sends field=test1 before file.txt.
        E closes each part separately. Only the final F closes the upload.
        """
        _, boundary, body = next(
            case for case in cases() if case[0] == "single_field_single_file"
        )
        # One-byte reads split every boundary, including the one between parts.
        status, events = reference(boundary, body, 1)
        self.assertEqual(status, "accept")

        def header(name, value):
            """Encode the expected header without invoking the parser."""
            return f"H {name.hex()} {value.hex()}".encode()

        self.assertEqual(events, [
            b"P",
            header(b"Content-Disposition", b'form-data; name="field"'),
            b"D " + b"test1".hex().encode(),
            b"E",
            b"P",
            header(b"Content-Disposition", b'form-data; name="file"; filename="file.txt"'),
            header(b"Content-Type", b"text/plain"),
            b"D " + b"test2".hex().encode(),
            b"E",
            b"F",
        ])

    @patch("check.subprocess.run")
    def test_rejection_requires_specific_exit_and_no_completion(self, run):
        """Require deliberate rejection even if the reader already emitted P.

        @param run Mock of subprocess.run supplying each exit code and trace.
        @see compare for the shared rule for rejected and unfinished inputs.
        """
        # Success, a crash, and rejection after reporting completion all fail.
        for code, output in [(0, b""), (-11, b""), (1, b"F\n")]:
            run.return_value = subprocess.CompletedProcess([], code, output)
            self.assertIsNotNone(compare("mock", "x", b"", 1, "unfinished", []))
        # The parser may start a part (P) before it discovers the truncation.
        run.return_value = subprocess.CompletedProcess([], 1, b"P\n")
        self.assertIsNone(compare("mock", "x", b"", 1, "unfinished", []))

    @patch("check.subprocess.run")
    def test_corruption_and_missing_end_are_detected(self, run):
        """Show that exit 0 alone cannot prove data integrity or completion.

        @param run Mock reader process returning two bad traces and a valid
            trace with the same bytes split across two data events.
        """
        expected = [b"P", b"D 00ff", b"E", b"F"]
        # Change one byte, then omit F while keeping the part ending (E).
        for output in [b"P\nD 00fe\nE\nF\n", b"P\nD 00ff\nE\n"]:
            run.return_value = subprocess.CompletedProcess([], 0, output)
            self.assertIsNotNone(compare("mock", "x", b"", 1, "accept", expected))
        run.return_value = subprocess.CompletedProcess([], 0, b"P\nD 00\nD ff\nE\nF\n")
        self.assertIsNone(compare("mock", "x", b"", 1, "accept", expected))
