"""Check the uploads the benchmark sends, and that it fails if a worker drops bytes."""
import hashlib
import unittest

import python_multipart

import loadtest as load


class LoadTests(unittest.TestCase):
    def test_every_profile_carries_the_same_amount_of_file_data(self):
        for profile, count in load.FILE_COUNTS.items():
            with self.subTest(profile=profile):
                body, digest = load.fixture(profile)
                files = []
                parser = python_multipart.MultipartParser(load.BOUNDARY, {
                    "on_part_begin": lambda: files.append(bytearray()),
                    "on_part_data": lambda data, start, end: files[-1].extend(data[start:end]),
                })
                parser.write(body)
                parser.finalize()
                sizes = {len(f) for f in files}
                self.assertEqual((len(files), sum(map(len, files))), (count, load.MIB))
                self.assertLessEqual(max(sizes) - min(sizes), 1)
                self.assertEqual(hashlib.sha256(b"".join(files)).hexdigest(), digest)

    def test_near_profile_repeats_a_boundary_that_fails_at_its_last_byte(self):
        body, _ = load.fixture("near")
        self.assertEqual(body.count(b"\r\n--upload-demX"), 256)

    def test_only_success_with_the_exact_byte_count_is_accepted(self):
        response = b"HTTP/1.1 200 OK\r\nContent-Length: 7\r\n\r\n1048576"
        load.check_response(response)
        for bad in (response[:-1], response.replace(b"200", b"400"), response + b"1", b""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                load.check_response(bad)

    def test_report_compares_parsers_round_by_round(self):
        shared = dict(profile="one", files=1, chunk=65536, nodelay=True, clients=1)
        trials = [dict(shared, engine=engine, round=r, mibps=speed, p95ms=1)
                  for engine, speeds in (("python", (100, 200, 100)), ("blood", (200, 200, 300)))
                  for r, speed in enumerate(speeds)]
        self.assertIn("| 100 | 200 | **2.0x** (1.0–3.0) |", load.report(trials))


if __name__ == "__main__":
    unittest.main()
