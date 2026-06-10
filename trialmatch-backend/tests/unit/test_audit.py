"""Unit tests for app.services.audit.signer.

These tests exercise compute_event_hash and verify_event_hash without any
database connection.  All inputs are synthetic and contain no PHI.
"""
from __future__ import annotations

import copy
from datetime import datetime

import pytest

from app.services.audit.signer import compute_event_hash, verify_event_hash

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

_OCCURRED_AT = datetime(2026, 6, 5, 10, 0, 0)  # 2026-06-05 10:00:00

_BASE_KWARGS: dict = {
    "actor_user_id": 42,
    "action": "patient.create",
    "entity_type": "patient",
    "entity_id": 7,
    "summary": "New patient record created.",
    "old_values": None,
    "new_values": {"status": "active"},
    "metadata": {"source": "api"},
    "previous_hash": "abc123",
    "occurred_at": _OCCURRED_AT,
}

_BASE_EVENT: dict = {
    **_BASE_KWARGS,
    # rename to match the column names used by verify_event_hash
    "previous_event_hash": _BASE_KWARGS["previous_hash"],
    "event_hash": compute_event_hash(**_BASE_KWARGS),
}


# ---------------------------------------------------------------------------
# 1. Determinism
# ---------------------------------------------------------------------------


class TestComputeHashDeterministic:
    """compute_event_hash returns the same digest for identical inputs."""

    def test_same_hash_on_repeated_call(self) -> None:
        hash1 = compute_event_hash(**_BASE_KWARGS)
        hash2 = compute_event_hash(**_BASE_KWARGS)

        assert hash1 == hash2

    def test_hash_is_64_hex_chars(self) -> None:
        digest = compute_event_hash(**_BASE_KWARGS)

        assert len(digest) == 64
        assert all(c in "0123456789abcdef" for c in digest)

    def test_null_actor_and_entity_are_stable(self) -> None:
        kwargs = {**_BASE_KWARGS, "actor_user_id": None, "entity_id": None}

        assert compute_event_hash(**kwargs) == compute_event_hash(**kwargs)

    def test_null_json_fields_are_stable(self) -> None:
        kwargs = {
            **_BASE_KWARGS,
            "old_values": None,
            "new_values": None,
            "metadata": None,
        }

        assert compute_event_hash(**kwargs) == compute_event_hash(**kwargs)


# ---------------------------------------------------------------------------
# 2. Sensitivity — any field change must alter the hash
# ---------------------------------------------------------------------------


class TestHashChangesOnTamper:
    """Every field that feeds the hash must produce a different digest when changed."""

    def _base(self) -> dict:
        return copy.deepcopy(_BASE_KWARGS)

    def test_tamper_actor_user_id(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "actor_user_id": 99}

        assert compute_event_hash(**altered) != original

    def test_tamper_action(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "action": "patient.delete"}

        assert compute_event_hash(**altered) != original

    def test_tamper_entity_type(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "entity_type": "trial"}

        assert compute_event_hash(**altered) != original

    def test_tamper_entity_id(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "entity_id": 999}

        assert compute_event_hash(**altered) != original

    def test_tamper_summary(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "summary": "Tampered summary."}

        assert compute_event_hash(**altered) != original

    def test_tamper_old_values(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "old_values": {"status": "inactive"}}

        assert compute_event_hash(**altered) != original

    def test_tamper_new_values(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "new_values": {"status": "locked"}}

        assert compute_event_hash(**altered) != original

    def test_tamper_metadata(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "metadata": {"source": "worker"}}

        assert compute_event_hash(**altered) != original

    def test_tamper_previous_hash(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "previous_hash": "deadbeef" * 8}

        assert compute_event_hash(**altered) != original

    def test_tamper_occurred_at(self) -> None:
        original = compute_event_hash(**self._base())
        altered = {**self._base(), "occurred_at": datetime(2025, 1, 1, 0, 0, 0)}

        assert compute_event_hash(**altered) != original

    def test_null_vs_zero_actor(self) -> None:
        """None and 0 must yield different hashes (coerce paths differ)."""
        with_none = compute_event_hash(**{**self._base(), "actor_user_id": None})
        with_zero = compute_event_hash(**{**self._base(), "actor_user_id": 0})

        assert with_none != with_zero

    def test_empty_dict_vs_none_for_old_values(self) -> None:
        """Empty dict and None serialize differently ('{}'  vs '{}' — but the
        coercion path for None goes through _json_canonical which also returns
        '{}', so they will hash the same.  This test documents that behavior.)
        """
        with_none = compute_event_hash(**{**self._base(), "old_values": None})
        with_empty = compute_event_hash(**{**self._base(), "old_values": {}})

        # Both serialize to '{}' via _json_canonical → hashes must be equal.
        assert with_none == with_empty


# ---------------------------------------------------------------------------
# 3. verify_event_hash — passing case
# ---------------------------------------------------------------------------


class TestVerifyEventHashPass:
    """verify_event_hash returns True for a correctly formed event dict."""

    def test_valid_event_returns_true(self) -> None:
        assert verify_event_hash(_BASE_EVENT) is True

    def test_valid_event_with_all_nulls(self) -> None:
        kwargs = {
            "actor_user_id": None,
            "action": "system.boot",
            "entity_type": "system",
            "entity_id": None,
            "summary": "Application started.",
            "old_values": None,
            "new_values": None,
            "metadata": None,
            "previous_hash": None,
            "occurred_at": _OCCURRED_AT,
        }
        event = {
            **kwargs,
            "previous_event_hash": None,
            "event_hash": compute_event_hash(**kwargs),
        }

        assert verify_event_hash(event) is True

    def test_valid_event_with_nested_json(self) -> None:
        kwargs = {
            **_BASE_KWARGS,
            "old_values": {"nested": {"key": [1, 2, 3]}},
            "new_values": {"nested": {"key": [4, 5, 6]}},
            "metadata": {"tags": ["a", "b"]},
        }
        event = {
            **kwargs,
            "previous_event_hash": kwargs["previous_hash"],
            "event_hash": compute_event_hash(**kwargs),
        }

        assert verify_event_hash(event) is True


# ---------------------------------------------------------------------------
# 4. verify_event_hash — failing case
# ---------------------------------------------------------------------------


class TestVerifyEventHashFail:
    """verify_event_hash returns False when the stored hash does not match."""

    def _tampered_event(self, **overrides: object) -> dict:
        """Return a copy of _BASE_EVENT with the stored hash *not* updated."""
        event = copy.deepcopy(_BASE_EVENT)
        event.update(overrides)
        return event

    def test_wrong_hash_stored(self) -> None:
        event = self._tampered_event(event_hash="0" * 64)

        assert verify_event_hash(event) is False

    def test_summary_tampered_after_insert(self) -> None:
        event = self._tampered_event(summary="Attacker injected this.")

        assert verify_event_hash(event) is False

    def test_action_tampered_after_insert(self) -> None:
        event = self._tampered_event(action="patient.delete")

        assert verify_event_hash(event) is False

    def test_actor_tampered_after_insert(self) -> None:
        event = self._tampered_event(actor_user_id=1337)

        assert verify_event_hash(event) is False

    def test_new_values_tampered_after_insert(self) -> None:
        event = self._tampered_event(new_values={"status": "tampered"})

        assert verify_event_hash(event) is False

    def test_occurred_at_tampered_after_insert(self) -> None:
        event = self._tampered_event(occurred_at=datetime(2000, 1, 1, 0, 0, 0))

        assert verify_event_hash(event) is False

    def test_previous_hash_tampered_after_insert(self) -> None:
        event = self._tampered_event(previous_event_hash="tampered" + "x" * 56)

        assert verify_event_hash(event) is False
