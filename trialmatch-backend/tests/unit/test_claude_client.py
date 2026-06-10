"""Unit tests for claude_client helpers — no Claude CLI or DB needed."""

import asyncio
import os
import pytest

from app.services.nlp.claude_client import (
    _compute_input_hash,
    _extract_json,
    _call_claude_cli,
)


class TestExtractJson:
    def test_bare_json(self):
        raw = '{"polarity": "inclusion", "confidence_score": 0.99}'
        assert _extract_json(raw)["polarity"] == "inclusion"

    def test_fenced_json_block(self):
        raw = '```json\n{"polarity": "exclusion"}\n```'
        assert _extract_json(raw)["polarity"] == "exclusion"

    def test_json_embedded_in_text(self):
        raw = 'Here is the result:\n{"polarity": "inclusion", "x": 1}\nDone.'
        assert _extract_json(raw)["polarity"] == "inclusion"

    def test_raises_on_no_json(self):
        with pytest.raises((ValueError, Exception)):
            _extract_json("No JSON here at all.")


class TestComputeInputHash:
    def test_deterministic(self):
        h1 = _compute_input_hash("Age 18 or older", "v1.0.0")
        h2 = _compute_input_hash("Age 18 or older", "v1.0.0")
        assert h1 == h2

    def test_different_text_different_hash(self):
        h1 = _compute_input_hash("Age 18 or older", "v1.0.0")
        h2 = _compute_input_hash("Age 21 or older", "v1.0.0")
        assert h1 != h2

    def test_different_version_different_hash(self):
        h1 = _compute_input_hash("Age 18 or older", "v1.0.0")
        h2 = _compute_input_hash("Age 18 or older", "v1.1.0")
        assert h1 != h2

    def test_hash_is_64_chars(self):
        h = _compute_input_hash("test", "v1.0.0")
        assert len(h) == 64


class TestCallClaudeCli:
    def test_live_round_trip(self):
        """Ask Claude to echo a JSON object and verify we can extract it."""
        if os.getenv("RUN_CLAUDE_LIVE_TEST") != "1":
            pytest.skip("Set RUN_CLAUDE_LIVE_TEST=1 to exercise the local Claude CLI.")
        prompt = 'Reply with exactly this JSON and nothing else: {"ok": true, "value": 42}'
        try:
            response = asyncio.run(_call_claude_cli(prompt))
        except Exception as exc:
            pytest.skip(f"Claude CLI is not available for live round trip: {exc}")
        data = _extract_json(response)
        assert data.get("ok") is True
        assert data.get("value") == 42
