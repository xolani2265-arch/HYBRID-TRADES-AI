
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from hybrid_trades_ai.risk_state import (
    RiskStateError,
    RiskStateStore,
    account_fingerprint,
    period_keys,
)


SAST = ZoneInfo("Africa/Johannesburg")
ACCOUNT_LABEL = "Deriv-Demo-Primary"
SERVER = "Deriv-Demo"
CURRENCY = "USD"


# TIMEZONE AND PERIOD TESTS

def test_period_keys_use_sast_calendar_day_and_monday_week():
    sunday = datetime(2026, 11, 29, 9, 0, tzinfo=SAST)
    daily_key, weekly_key = period_keys(sunday)
    assert daily_key == "2026-11-29"
    assert weekly_key == "2026-11-23"


def test_period_keys_handle_monday_boundary():
    monday = datetime(2026, 11, 30, 0, 0, tzinfo=SAST)
    daily_key, weekly_key = period_keys(monday)
    assert daily_key == "2026-11-30"
    assert weekly_key == "2026-11-30"


def test_period_keys_reject_naive_datetime():
    with pytest.raises(ValueError):
        period_keys(datetime(2026, 11, 29, 9, 0))


# ACCOUNT IDENTITY TESTS

def test_account_fingerprint_is_stable_for_same_account():
    first = account_fingerprint(ACCOUNT_LABEL, SERVER, CURRENCY)
    second = account_fingerprint(ACCOUNT_LABEL, SERVER, CURRENCY)
    assert first == second
    assert len(first) == 64


def test_account_fingerprint_changes_when_account_label_changes():
    first = account_fingerprint(ACCOUNT_LABEL, SERVER, CURRENCY)
    second = account_fingerprint("Deriv-Demo-Secondary", SERVER, CURRENCY)
    assert first != second


# INITIALIZATION AND PERSISTENCE TESTS

def test_missing_state_blocks_loading_without_silent_initialization(tmp_path):
    path = tmp_path / "risk_state.json"
    store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)

    with pytest.raises(RiskStateError):
        store.load()

    assert not path.exists()


def test_explicit_initialization_creates_zeroed_risk_state(tmp_path):
    path = tmp_path / "risk_state.json"
    store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)
    now = datetime(2026, 11, 29, 9, 30, tzinfo=SAST)
    state = store.initialize(equity=10_000.0, now=now)

    assert state.daily_start_equity == 10_000.0
    assert state.weekly_start_equity == 10_000.0
    assert state.daily_net_pnl == 0.0
    assert state.weekly_net_pnl == 0.0
    assert state.daily_locked is False
    assert state.weekly_locked is False
    assert path.exists()


def test_initialization_refuses_to_overwrite_existing_state(tmp_path):
    store = RiskStateStore(
        tmp_path / "risk_state.json", ACCOUNT_LABEL, SERVER, CURRENCY
    )
    now = datetime(2026, 11, 29, 9, 30, tzinfo=SAST)
    store.initialize(equity=10_000.0, now=now)

    with pytest.raises(RiskStateError):
        store.initialize(equity=20_000.0, now=now)


def test_saved_state_survives_reopening_store(tmp_path):
    path = tmp_path / "risk_state.json"
    now = datetime(2026, 11, 29, 9, 30, tzinfo=SAST)

    first_store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)
    original = first_store.initialize(equity=10_000.0, now=now)

    second_store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)
    loaded = second_store.load()

    assert loaded == original


def test_different_account_cannot_load_saved_state(tmp_path):
    path = tmp_path / "risk_state.json"
    now = datetime(2026, 11, 29, 9, 30, tzinfo=SAST)

    original_store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)
    original_store.initialize(equity=10_000.0, now=now)

    other_store = RiskStateStore(
        path, "Deriv-Demo-Secondary", SERVER, CURRENCY
    )

    with pytest.raises(RiskStateError):
        other_store.load()


# CORRUPTION AND INTEGRITY TESTS

def test_corrupted_json_blocks_loading(tmp_path):
    path = tmp_path / "risk_state.json"
    path.write_text("{not-valid-json", encoding="utf-8")

    store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)

    with pytest.raises(RiskStateError):
        store.load()


def test_tampered_saved_state_fails_integrity_check(tmp_path):
    path = tmp_path / "risk_state.json"
    now = datetime(2026, 11, 29, 9, 30, tzinfo=SAST)

    store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)
    store.initialize(equity=10_000.0, now=now)

    saved = json.loads(path.read_text(encoding="utf-8"))
    saved["daily_net_pnl"] = -500.0
    path.write_text(json.dumps(saved), encoding="utf-8")

    with pytest.raises(RiskStateError):
        store.load()


# INVALID FINANCIAL VALUE TESTS

@pytest.mark.parametrize(
    "equity",
    [0, -1, True, float("nan"), float("inf"), "10000", None],
)
def test_initialization_rejects_invalid_equity(tmp_path, equity):
    store = RiskStateStore(
        tmp_path / "risk_state.json", ACCOUNT_LABEL, SERVER, CURRENCY
    )
    now = datetime(2026, 11, 29, 9, 30, tzinfo=SAST)

    with pytest.raises((RiskStateError, ValueError)):
        store.initialize(equity=equity, now=now)

    assert not (tmp_path / "risk_state.json").exists()


# ACCOUNT LABEL VALIDATION TESTS

@pytest.mark.parametrize("label", ["", " ", None, 123])
def test_invalid_account_labels_are_rejected(tmp_path, label):
    with pytest.raises((RiskStateError, ValueError)):
        RiskStateStore(
            tmp_path / "risk_state.json",
            label,
            SERVER,
            CURRENCY,
        )


# DAILY AND WEEKLY LOSS LOCKOUT TESTS

def test_daily_loss_limit_activates_daily_lock(tmp_path):
    store = RiskStateStore(
        tmp_path / "risk_state.json", ACCOUNT_LABEL, SERVER, CURRENCY
    )
    now = datetime(2026, 11, 29, 10, 0, tzinfo=SAST)
    store.initialize(equity=10_000.0, now=now)

    state = store.record_realized_pnl(
        realized_pnl=-200.0, equity=9_800.0, now=now
    )

    assert state.daily_net_pnl == -200.0
    assert state.daily_locked is True
    assert state.weekly_locked is False


def test_weekly_loss_limit_activates_weekly_lock(tmp_path):
    store = RiskStateStore(
        tmp_path / "risk_state.json", ACCOUNT_LABEL, SERVER, CURRENCY
    )
    now = datetime(2026, 11, 29, 10, 0, tzinfo=SAST)
    store.initialize(equity=10_000.0, now=now)

    state = store.record_realized_pnl(
        realized_pnl=-500.0, equity=9_500.0, now=now
    )

    assert state.weekly_net_pnl == -500.0
    assert state.weekly_locked is True


def test_daily_lock_survives_store_restart(tmp_path):
    path = tmp_path / "risk_state.json"
    now = datetime(2026, 11, 29, 10, 0, tzinfo=SAST)

    first_store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)
    first_store.initialize(equity=10_000.0, now=now)

    first_store.record_realized_pnl(
        realized_pnl=-200.0, equity=9_800.0, now=now
    )

    restarted_store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)
    loaded = restarted_store.load()

    assert loaded.daily_locked is True
    assert loaded.daily_net_pnl == -200.0


def test_existing_daily_lock_cannot_be_cleared_by_profit(tmp_path):
    store = RiskStateStore(
        tmp_path / "risk_state.json", ACCOUNT_LABEL, SERVER, CURRENCY
    )
    now = datetime(2026, 11, 29, 10, 0, tzinfo=SAST)
    store.initialize(equity=10_000.0, now=now)

    store.record_realized_pnl(
        realized_pnl=-200.0, equity=9_800.0, now=now
    )

    state = store.record_realized_pnl(
        realized_pnl=100.0, equity=9_900.0, now=now
    )

    assert state.daily_net_pnl == -100.0
    assert state.daily_locked is True


def test_daily_lock_resets_on_new_sast_day(tmp_path):
    store = RiskStateStore(
        tmp_path / "risk_state.json", ACCOUNT_LABEL, SERVER, CURRENCY
    )
    sunday = datetime(2026, 11, 29, 23, 0, tzinfo=SAST)
    monday = datetime(2026, 11, 30, 0, 1, tzinfo=SAST)
    store.initialize(equity=10_000.0, now=sunday)

    store.record_realized_pnl(
        realized_pnl=-200.0, equity=9_800.0, now=sunday
    )

    state = store.record_realized_pnl(
        realized_pnl=0.0, equity=9_800.0, now=monday
    )

    assert state.daily_locked is False
    assert state.daily_net_pnl == 0.0
    assert state.weekly_locked is False
    assert state.weekly_net_pnl == 0.0


def test_weekly_lock_resets_on_new_sast_week(tmp_path):
    store = RiskStateStore(
        tmp_path / "risk_state.json", ACCOUNT_LABEL, SERVER, CURRENCY
    )
    sunday = datetime(2026, 11, 29, 10, 0, tzinfo=SAST)
    monday = datetime(2026, 11, 30, 10, 0, tzinfo=SAST)
    store.initialize(equity=10_000.0, now=sunday)

    store.record_realized_pnl(
        realized_pnl=-500.0, equity=9_500.0, now=sunday
    )

    state = store.record_realized_pnl(
        realized_pnl=0.0, equity=9_500.0, now=monday
    )

    assert state.weekly_locked is False
    assert state.weekly_net_pnl == 0.0


def test_clock_regression_rejects_pnl_update(tmp_path):
    store = RiskStateStore(
        tmp_path / "risk_state.json", ACCOUNT_LABEL, SERVER, CURRENCY
    )
    later = datetime(2026, 11, 29, 12, 0, tzinfo=SAST)
    earlier = datetime(2026, 11, 29, 9, 0, tzinfo=SAST)
    store.initialize(equity=10_000.0, now=later)

    with pytest.raises(RiskStateError):
        store.record_realized_pnl(
            realized_pnl=-10.0, equity=9_990.0, now=earlier
        )


def test_invalid_realized_pnl_does_not_change_saved_state(tmp_path):
    path = tmp_path / "risk_state.json"
    store = RiskStateStore(path, ACCOUNT_LABEL, SERVER, CURRENCY)
    now = datetime(2026, 11, 29, 10, 0, tzinfo=SAST)
    original = store.initialize(equity=10_000.0, now=now)

    with pytest.raises(RiskStateError):
        store.record_realized_pnl(
            realized_pnl=True, equity=10_000.0, now=now
        )

    assert store.load() == original
