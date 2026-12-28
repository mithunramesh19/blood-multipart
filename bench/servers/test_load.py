"""Check the uploads the benchmark sends, and that it fails if a worker drops bytes."""
import hashlib
import unittest

import python_multipart

import loadtest as load
from pyworker import BOUNDARY


class LoadTests(unittest.TestCase):
    def test_every_profile_has_the_files_it_promises(self):
        for profile, (count, total) in load.PROFILES.items():
            with self.subTest(profile=profile):
                body, payload, digest = load.fixture(profile)
                files = []
                parser = python_multipart.MultipartParser(BOUNDARY, {
                    "on_part_begin": lambda: files.append(bytearray()),
                    "on_part_data": lambda data, start, end: files[-1].extend(data[start:end]),
                })
                parser.write(body)
                parser.finalize()
                self.assertEqual([len(f) for f in files], load.file_sizes(profile))
                self.assertEqual((len(files), payload), (count, total))
                self.assertEqual(hashlib.sha256(b"".join(files)).hexdigest(), digest)

    def test_mixed_files_range_from_tiny_to_large(self):
        sizes = load.file_sizes("mixed")
        self.assertLess(min(sizes), 100)
        self.assertGreater(max(sizes), 100 * 1024)

    def test_near_profile_repeats_a_boundary_that_fails_at_its_last_byte(self):
        body, *_ = load.fixture("near")
        self.assertEqual(body.count(b"\r\n--" + BOUNDARY[:-1] + b"?"), 256)

    def test_only_success_with_the_exact_byte_count_is_accepted(self):
        response = b"HTTP/1.1 200 OK\r\nContent-Length: 7\r\n\r\n1048576"
        load.check_response(response, load.MIB)
        for bad in (response[:-1], response.replace(b"200", b"400"), response + b"1", b""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                load.check_response(bad, load.MIB)

    def test_a_failed_upload_stops_the_run(self):
        with load.pool("python", 65536, workers=1) as (address, _), self.assertRaises(ValueError):
            load.traffic(address, load.http_request(b"--broken"), 1, 2, .05, True)

    def test_report_compares_parsers_round_by_round(self):
        shared = dict(profile="one", files=1, mib=1, chunk=65536, nodelay=True, clients=1, cpuMsPerMiB=1)
        speeds = {"python": (100, 200, 100), "blood": (200, 200, 300), "python discard": (400,) * 3, "blood discard": (500,) * 3}
        trials = [dict(shared, engine=engine, round=r, mibps=speed)
                  for engine, values in speeds.items() for r, speed in enumerate(values)]
        self.assertIn("| 100 | 200 | **2.00x** (1.00–3.00) | 1.00 | 1.00 | 400 | 500 |", load.report(trials))


if __name__ == "__main__":
    unittest.main()
