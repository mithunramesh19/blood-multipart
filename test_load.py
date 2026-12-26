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
