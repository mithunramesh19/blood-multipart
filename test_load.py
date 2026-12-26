"""The load driver must fail closed if a worker drops an upload."""
import unittest
import loadtest as load


class DriverTests(unittest.TestCase):
    def test_percentiles_are_pooled_and_throughput_is_weighted(self):
        row = load.summary([
            dict(engine="blood", clients=1, seconds=.5, rssMiB=5, latencyMs=[1, 2]),
            dict(engine="blood", clients=1, seconds=1.5, rssMiB=8, latencyMs=[5, 90]),
        ])
        self.assertEqual((row["mibps"], row["p95ms"], row["rssMiB"]), (2, 90, 8))

    def test_only_success_and_exact_payload_count_accepted(self):
        response = b"HTTP/1.1 200 OK\r\nContent-Length: 7\r\n\r\n1048576"
        load.check_response(response)
        for bad in (response[:-1], response.replace(b"200", b"400"), response + b"1", b""):
            with self.assertRaises(ValueError):
                load.check_response(bad)

    def test_fixture_matches_both_parsers(self):
        for profile in ("binary", "fields", "batch"):
            request = load.fixture(profile)
            headers, body = request.split(b"\r\n\r\n", 1)
            self.assertIn(f"Content-Length: {len(body)}".encode(), headers)
            self.assertEqual(body.count(b"Content-Disposition:"), 1 if profile == "binary" else 1024)

    def test_controlled_files_change_framing_only(self):
        for profile, count in load.FILE_COUNTS.items():
            request = load.fixture(profile)
            chunks = request.split(b"--upload-demo\r\n")[1:]
            self.assertEqual(len(chunks), count)
            payload = b"".join(c.split(b"\r\n\r\n", 1)[1].split(b"\r\n", 1)[0] for c in chunks)
            self.assertEqual(payload, b"x" * load.MIB)

    def test_dense_false_boundaries_are_file_bytes(self):
        request = load.fixture("near", 4096)
        self.assertEqual(request.count(b"\r\n--upload-demo-X"), 256)

    def test_worker_cpu_is_summed_per_payload_mib(self):
        result = load.summary([dict(engine="python", clients=1, seconds=1,
                                    latencyMs=list(range(1, 101)), rssMiB=10,
                                    workerCpuSeconds=0.25)])
        self.assertEqual((result["cpuMsPerMiB"], result["p99ms"]), (2.5, 99))
