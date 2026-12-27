"""Synchronous client for the private two-document retrieval service."""
from contextlib import closing
from http.client import HTTPConnection, HTTPSConnection
import json
import re
from urllib.parse import urlsplit


class ServiceError(Exception):
    def __init__(self, status: int):
        super().__init__(f"Snapshot service returned HTTP {status}")
        self.status = status


def _check_id(key: str) -> str:
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Expected a snapshot ID")
    return key


class SnapshotClient:
    """Talk directly to a trusted origin. Requests never follow redirects."""
    def __init__(self, origin: str, *, timeout: float = 30):
        url = urlsplit(origin)
        if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
                or url.path not in ("", "/") or url.query or url.fragment):
            raise ValueError("Expected an HTTP(S) origin")
        self._connection = HTTPSConnection if url.scheme == "https" else HTTPConnection
        self._host, self._port, self._timeout = url.hostname, url.port, timeout

    def _post(self, path: str, payload: dict) -> dict:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()

        limit = 16 * 1024 if path == "/query" else 8 * 1024**2
        if len(body) > limit:
            raise ValueError(f"Encoded request exceeds {limit} bytes")
        return self._send(path, body)

    def _send(self, path: str, body: bytes) -> dict:
        with closing(self._connection(self._host, self._port, timeout=self._timeout)) as conn:
            conn.request("POST", path, body, {"Content-Type": "application/json"})
            with conn.getresponse() as response:
                if response.status != 200:
                    raise ServiceError(response.status)
                result = json.load(response)
                if not isinstance(result, dict):
                    raise ValueError("Expected a JSON object")
                return result

    def publish(self, docs: list[str], *, splitter: str = "blood") -> str:
        """Upload two decoded documents once and return the issued ID."""
        result = self._post("/snapshots", {"docs": docs, "splitter": splitter})
        return _check_id(result.get("snapshot_id"))

    def query(self, snapshot_id: str, question: str) -> dict:
        """Return the extractive answer, citation and worker timings."""
        result = self._post("/query", {"snapshot_id": _check_id(snapshot_id), "question": question})
        if result.get("snapshot_id") != snapshot_id:
            raise ValueError("Response refers to a different snapshot")
        if (type(result.get("doc")) is not int or result["doc"] < 0
                or type(result.get("offset")) is not int or result["offset"] < 0
                or not isinstance(result.get("answer"), str) or not result["answer"]):
            raise ValueError("Invalid citation")
        return result
