"""Short real requests against the checkout in the current working directory."""
import asyncio
from base64 import b64encode
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch


class Probes(unittest.TestCase):
    def test_tcp(self):
        import loadtest
        import tcp_probe

        traffic = loadtest.traffic

        async def short_run(address, request, clients, count, **kwargs):
            return await traffic(address, request, clients, 2, **kwargs)

        with patch.object(loadtest, "traffic", short_run):
            rows = asyncio.run(tcp_probe.probe())["rows"]
        self.assertCountEqual([(r["engine"], r["nodelay"], r["requests"]) for r in rows],
                              [(p, flag, 16) for p in ("python", "blood") for flag in (False, True)])

    def test_storage(self):
        from framework.protocol import fixture

        mime, body, expected = fixture(2 * 1024**2)
        request = dict(mime=mime, body=b64encode(body).decode(), expected=expected,
                       kib=2048, format="bin")
        data = "".join(json.dumps(dict(request, threshold_mib=t)) + "\n" for t in (1, 4))
        for parser in ("python", "blood"):
            output = subprocess.check_output(
                [sys.executable, "-m", "formats.trace", "--probe", parser, "1"],
                input=data, text=True, env=dict(os.environ, PARSER=parser))
            rows = list(map(json.loads, output.splitlines()))
            self.assertEqual([r["rolled"] for r in rows], [True] * 5 + [False] * 5)
            self.assertTrue(all(r["parser"] == parser and r["sha256"] == expected["sha256"]
                                for r in rows))


if __name__ == "__main__":
    unittest.main()
