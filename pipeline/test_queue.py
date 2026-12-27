"""Verify two scheduling policies with a real await and identical arrival clocks."""
import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from pipeline.stress import dispatch, validate_schedule


class QueueTests(IsolatedAsyncioTestCase):
    async def test_bound_and_arrival_identity(self):
        batch = [(["a", "b"], {"id": i}, "blood", 4.0, 3.0 + i, 100 + i) for i in range(2)]
        for policy, bound in (("burst", 2), ("queued", 1)):
            active = peak = 0
            received = []

            async def consume(remote, *args):
                nonlocal active, peak
                active += 1
                peak = max(peak, active)
                received.append(args)
                await asyncio.sleep(0)
                active -= 1
                return {"id": args[1]["id"]}

            with patch("pipeline.stress.send", consume), \
                    patch("pipeline.stress.perf_counter", side_effect=[0, 0, .01]):
                results = await dispatch(None, batch, policy)
            self.assertEqual(received, batch)
            self.assertEqual(peak, bound)
            self.assertEqual([row["id"] for row in results], [0, 1])
            if policy == "queued":
                self.assertEqual(results[1]["queue_ms"], 10)

    def test_replay_requires_consistent_policy_and_clocks(self):
        row = dict(policy="queued", queue_ms=2, upload_ms=1, total_ms=3)
        validate_schedule([row])
        validate_schedule([{"upload_ms": 1, "total_ms": 3}])  # Historical fixture
        for change in (dict(policy="burst"), dict(policy="unknown"), dict(queue_ms=3),
                       dict(queue_ms=-1), dict(queue_ms=float("nan"))):
            with self.assertRaises(ValueError):
                validate_schedule([row, row | change])
        with self.assertRaises(ValueError):
            validate_schedule([row, {}])
