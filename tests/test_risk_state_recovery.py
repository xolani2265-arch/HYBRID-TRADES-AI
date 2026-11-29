
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from hybrid_trades_ai.risk_state import (
    RECOVERY_CONFIRMATION,
    RiskStateError,
    RiskStateStore,
)


SAST = ZoneInfo("Africa/Johannesburg")
ACCOUNT_LABEL = "Deriv-Demo-Primary"
SERVER = "Deriv-Demo"
CURRENCY = "USD"
NOW = datetime(2026, 11, 29, 10, 0, tzinfo=SAST)


def make_store(path):
    return RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)


def recover(store, reason="Testing recovery"):
    return store.recover(
        10_000.0,
        NOW,
        reason=reason,
        confirmation=RECOVERY_CONFIRMATION,
    )


def test_missing_state_recovery_creates_locked_state(tmp_path):
    store = make_store(tmp_path / "risk_state.json")

    state = recover(store)

    assert state.recovery_locked is True
    assert state.daily_locked is True
    assert state.weekly_locked is True
    assert store.load() == state


def test_corrupted_state_is_preserved_during_recovery(tmp_path):
    path = tmp_path / "risk_state.json"
    original = b"{broken-original-data"
    path.write_bytes(original)

    store = make_store(path)
    state = recover(store)

    backups = list(tmp_path.glob("risk_state.json.corrupt.*"))

    assert state.recovery_locked is True
    assert len(backups) == 1
    assert backups[0].read_bytes() == original
    assert store.load() == state


def test_recovery_requires_exact_confirmation(tmp_path):
    store = make_store(tmp_path / "risk_state.json")

    with pytest.raises(RiskStateError):
        store.recover(
            10_000.0,
            NOW,
            reason="Testing",
            confirmation="yes",
        )

    assert not store.path.exists()


def test_recovery_requires_nonempty_reason(tmp_path):
    store = make_store(tmp_path / "risk_state.json")

    with pytest.raises(RiskStateError):
        store.recover(
            10_000.0,
            NOW,
            reason=" ",
            confirmation=RECOVERY_CONFIRMATION,
        )

    assert not store.path.exists()


def test_recovery_rejects_invalid_equity(tmp_path):
    store = make_store(tmp_path / "risk_state.json")

    with pytest.raises(RiskStateError):
        store.recover(
            0,
            NOW,
            reason="Testing",
            confirmation=RECOVERY_CONFIRMATION,
        )

    assert not store.path.exists()


def test_recovery_writes_audit_record(tmp_path):
    store = make_store(tmp_path / "risk_state.json")

    recover(store, "Operator-approved recovery test")

    records = [
        json.loads(line)
        for line in store.audit_path.read_text(
            encoding="utf-8"
        ).splitlines()
    ]

    assert len(records) == 1
    assert records[0]["event"] == "risk_state_recovery"
    assert records[0]["source_status"] == "missing"
    assert records[0]["reason"] == "Operator-approved recovery test"
    assert records[0]["recovery_locked"] is True


def test_recovery_cannot_overwrite_valid_state(tmp_path):
    store = make_store(tmp_path / "risk_state.json")
    original = store.initialize(10_000.0, NOW)
    original_bytes = store.path.read_bytes()

    with pytest.raises(RiskStateError):
        recover(store)

    assert store.path.read_bytes() == original_bytes
    assert store.load() == original


def test_recovery_lock_survives_daily_rollover(tmp_path):
    store = make_store(tmp_path / "risk_state.json")
    recover(store)

    next_day = datetime(2026, 11, 30, 10, 0, tzinfo=SAST)

    updated = store.record_realized_pnl(
        10.0,
        10_010.0,
        next_day,
    )

    assert updated.recovery_locked is True


def test_recovery_lock_survives_weekly_rollover(tmp_path):
    store = make_store(tmp_path / "risk_state.json")
    recover(store)

    next_week = datetime(2026, 12, 7, 10, 0, tzinfo=SAST)

    updated = store.record_realized_pnl(
        10.0,
        10_010.0,
        next_week,
    )

    assert updated.recovery_locked is True
    assert updated.daily_locked is False
    assert updated.weekly_locked is False


def test_recovered_state_cannot_be_initialized_over(tmp_path):
    store = make_store(tmp_path / "risk_state.json")
    recover(store)
    original_bytes = store.path.read_bytes()

    with pytest.raises(RiskStateError):
        store.initialize(20_000.0, NOW)

    assert store.path.read_bytes() == original_bytes
