"""Guard against false positives in the parity harness."""

import subprocess
import unittest
from unittest.mock import patch

from check import cases, compare, normalize, reference


class ParityTest(unittest.TestCase):
    def test_only_chunk_segmentation_is_ignored(self):
        self.assertEqual(normalize([b"D 00", b"D ff"]), [b"D 00ff"])
        self.assertNotEqual(normalize([b"D 45"]), normalize([b"E"]))
        self.assertNotEqual(normalize([b"D 00", b"E", b"D ff"]), [b"D 00ff"])

    def test_generated_binary_round_trip(self):
        _, boundary, body = next(case for case in cases() if case[0] == "binary")
        status, events = reference(boundary, body, 1)
        self.assertEqual(status, "accept")
        payload = body.split(b"\r\n\r\n", 1)[1].removesuffix(b"\r\n--cut--\r\n")
        self.assertEqual(events[2], b"D " + payload.hex().encode())

    @patch("check.subprocess.run")
    def test_rejection_requires_specific_exit_and_no_completion(self, run):
        for code, output in [(0, b""), (-11, b""), (1, b"F\n")]:
            run.return_value = subprocess.CompletedProcess([], code, output)
            self.assertIsNotNone(compare("mock", "x", b"", 1, "unfinished", []))
        run.return_value = subprocess.CompletedProcess([], 1, b"P\n")
        self.assertIsNone(compare("mock", "x", b"", 1, "unfinished", []))

    @patch("check.subprocess.run")
    def test_corruption_and_missing_end_are_detected(self, run):
        expected = [b"P", b"D 00ff", b"E", b"F"]
        for output in [b"P\nD 00fe\nE\nF\n", b"P\nD 00ff\nE\n"]:
            run.return_value = subprocess.CompletedProcess([], 0, output)
            self.assertIsNotNone(compare("mock", "x", b"", 1, "accept", expected))
        run.return_value = subprocess.CompletedProcess([], 0, b"P\nD 00\nD ff\nE\nF\n")
        self.assertIsNone(compare("mock", "x", b"", 1, "accept", expected))
