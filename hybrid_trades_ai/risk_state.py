
"""Persistent, account-bound risk state.

Research-only storage. This module does not connect to MT5 or execute trades.
Recovery is explicit, audited, and permanently locked pending separate review.
"""

from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
from zoneinfo import ZoneInfo


SCHEMA_VERSION = 3
TIMEZONE_NAME = "Africa/Johannesburg"
SAST = ZoneInfo(TIMEZONE_NAME)
RECOVERY_CONFIRMATION = "I UNDERSTAND THIS LOCKS TRADING"


class RiskStateError(RuntimeError):
    """Raised when persistent risk state cannot be trusted or used safely."""


@dataclass(frozen=True)
class RiskState:
    schema_version: int
    account_fingerprint: str
    timezone: str
    daily_period: str
    weekly_period: str
    daily_start_equity: float
    weekly_start_equity: float
    daily_net_pnl: float
    weekly_net_pnl: float
    daily_locked: bool
    weekly_locked: bool
    recovery_locked: bool
    initialized_at: str
    last_updated: str


def _canonical_json(data: dict) -> str:
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _checksum(data: dict) -> str:
    return sha256(_canonical_json(data).encode("utf-8")).hexdigest()


def _valid_text(name: str, value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RiskStateError(f"{name} must be a non-empty string")
    return value.strip()


def _valid_money(name: str, value: object, *, positive=False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RiskStateError(f"{name} must be a number")
    if not math.isfinite(value):
        raise RiskStateError(f"{name} must be finite")
    if positive and value <= 0:
        raise RiskStateError(f"{name} must be positive")
    return float(value)


def _valid_limit(name: str, value: object) -> float:
    result = _valid_money(name, value)
    if not 0 < result <= 1:
        raise RiskStateError(f"{name} must be in (0, 1]")
    return result


def _aware_datetime(name: str, value: object) -> datetime:
    if not isinstance(value, datetime):
        raise RiskStateError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise RiskStateError(f"{name} must be timezone-aware")
    return value


def period_keys(now: datetime) -> tuple[str, str]:
    """Return the SAST calendar-day and Monday-based weekly keys."""
    if not isinstance(now, datetime):
        raise ValueError("now must be a datetime")
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    local = now.astimezone(SAST)
    daily_key = local.date().isoformat()
    monday = local.date().fromordinal(
        local.date().toordinal() - local.weekday()
    )
    return daily_key, monday.isoformat()


def account_fingerprint(
    account_label: str,
    server: str,
    currency: str,
) -> str:
    """Create a fingerprint from non-secret account details."""
    identity = {
        "account_label": _valid_text("account_label", account_label),
        "server": _valid_text("server", server),
        "currency": _valid_text("currency", currency),
    }
    return sha256(_canonical_json(identity).encode("utf-8")).hexdigest()


class RiskStateStore:
    """Persistent risk state for one explicitly labelled account."""

    _FIELDS = {
        "schema_version",
        "account_fingerprint",
        "timezone",
        "daily_period",
        "weekly_period",
        "daily_start_equity",
        "weekly_start_equity",
        "daily_net_pnl",
        "weekly_net_pnl",
        "daily_locked",
        "weekly_locked",
        "recovery_locked",
        "initialized_at",
        "last_updated",
    }

    def __init__(
        self,
        path: str | Path,
        account_label: str,
        server: str,
        currency: str,
    ):
        self.path = Path(path)
        self.fingerprint = account_fingerprint(
            account_label,
            server,
            currency,
        )
        self.audit_path = self.path.with_name(
            self.path.name + ".recovery-audit.jsonl"
        )

    def initialize(self, equity: float, now: datetime) -> RiskState:
        """Initialize a new state; never overwrite an existing file."""
        if self.path.exists():
            raise RiskStateError(
                "Risk state already exists; initialization cannot overwrite it"
            )

        starting_equity = _valid_money("equity", equity, positive=True)
        now = _aware_datetime("now", now)

        try:
            daily_key, weekly_key = period_keys(now)
        except (TypeError, ValueError) as exc:
            raise RiskStateError(f"Invalid initialization time: {exc}") from exc

        local_now = now.astimezone(SAST).isoformat()

        state = RiskState(
            schema_version=SCHEMA_VERSION,
            account_fingerprint=self.fingerprint,
            timezone=TIMEZONE_NAME,
            daily_period=daily_key,
            weekly_period=weekly_key,
            daily_start_equity=starting_equity,
            weekly_start_equity=starting_equity,
            daily_net_pnl=0.0,
            weekly_net_pnl=0.0,
            daily_locked=False,
            weekly_locked=False,
            recovery_locked=False,
            initialized_at=local_now,
            last_updated=local_now,
        )

        self._write(state, allow_replace=False)
        return state

    def load(self) -> RiskState:
        """Load and strictly validate existing state."""
        if not self.path.exists():
            raise RiskStateError(
                "Risk state is missing; explicit recovery required"
            )

        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RiskStateError(
                "Risk state file is unreadable or corrupted"
            ) from exc

        if not isinstance(raw, dict):
            raise RiskStateError("Risk state must be a JSON object")

        checksum = raw.pop("checksum", None)
        if not isinstance(checksum, str) or checksum != _checksum(raw):
            raise RiskStateError("Risk state integrity check failed")

        if set(raw) != self._FIELDS:
            raise RiskStateError(
                "Risk state fields do not match the supported schema"
            )

        if type(raw["schema_version"]) is not int:
            raise RiskStateError("Invalid schema version")
        if raw["schema_version"] != SCHEMA_VERSION:
            raise RiskStateError("Unsupported risk state schema version")

        if raw["account_fingerprint"] != self.fingerprint:
            raise RiskStateError("Risk state belongs to a different account")

        if raw["timezone"] != TIMEZONE_NAME:
            raise RiskStateError("Risk state timezone does not match SAST")

        for name in (
            "daily_period",
            "weekly_period",
            "initialized_at",
            "last_updated",
        ):
            _valid_text(name, raw[name])

        for name in ("daily_start_equity", "weekly_start_equity"):
            raw[name] = _valid_money(name, raw[name], positive=True)

        for name in ("daily_net_pnl", "weekly_net_pnl"):
            raw[name] = _valid_money(name, raw[name])

        for name in ("daily_locked", "weekly_locked", "recovery_locked"):
            if type(raw[name]) is not bool:
                raise RiskStateError(f"{name} must be a boolean")

        for name in ("initialized_at", "last_updated"):
            try:
                parsed = datetime.fromisoformat(raw[name])
                if parsed.tzinfo is None or parsed.utcoffset() is None:
                    raise ValueError("timestamp must include timezone")
            except ValueError as exc:
                raise RiskStateError(f"Invalid {name} timestamp") from exc

        initialized = datetime.fromisoformat(raw["initialized_at"])
        last_updated = datetime.fromisoformat(raw["last_updated"])

        if last_updated < initialized:
            raise RiskStateError("last_updated precedes initialization")

        return RiskState(**raw)

    def recover(
        self,
        equity: float,
        now: datetime,
        *,
        reason: str,
        confirmation: str,
    ) -> RiskState:
        """Recover missing/corrupt state into a locked state.

        A checksum-valid existing file cannot be overwritten.
        Corrupted source bytes are preserved in a separate backup.
        """
        if confirmation != RECOVERY_CONFIRMATION:
            raise RiskStateError("Explicit recovery confirmation is required")

        reason = _valid_text("reason", reason)
        starting_equity = _valid_money("equity", equity, positive=True)
        now = _aware_datetime("now", now)

        if self.path.exists():
            try:
                existing = json.loads(
                    self.path.read_text(encoding="utf-8")
                )
            except (OSError, UnicodeError, json.JSONDecodeError):
                existing = None

            if isinstance(existing, dict):
                existing_checksum = existing.get("checksum")
                payload = {
                    key: value
                    for key, value in existing.items()
                    if key != "checksum"
                }

                try:
                    integrity_valid = (
                        isinstance(existing_checksum, str)
                        and existing_checksum == _checksum(payload)
                    )
                except (TypeError, ValueError):
                    integrity_valid = False

                if integrity_valid:
                    raise RiskStateError(
                        "A checksum-valid state exists; recovery is refused"
                    )

            source_status = "corrupted"
        else:
            source_status = "missing"

        daily_key, weekly_key = period_keys(now)
        local_now = now.astimezone(SAST).isoformat()

        backup_path = None
        if source_status == "corrupted":
            backup_path = self._preserve_corrupt_file(now)

        audit_record = {
            "event": "risk_state_recovery",
            "source_status": source_status,
            "account_fingerprint": self.fingerprint,
            "reason": reason,
            "timestamp": local_now,
            "backup_path": str(backup_path) if backup_path else None,
            "recovery_locked": True,
        }
        self._append_audit(audit_record)

        recovered = RiskState(
            schema_version=SCHEMA_VERSION,
            account_fingerprint=self.fingerprint,
            timezone=TIMEZONE_NAME,
            daily_period=daily_key,
            weekly_period=weekly_key,
            daily_start_equity=starting_equity,
            weekly_start_equity=starting_equity,
            daily_net_pnl=0.0,
            weekly_net_pnl=0.0,
            daily_locked=True,
            weekly_locked=True,
            recovery_locked=True,
            initialized_at=local_now,
            last_updated=local_now,
        )

        self._write(recovered, allow_replace=(source_status == "corrupted"))
        return recovered

    def _preserve_corrupt_file(self, now: datetime) -> Path:
        """Copy corrupted bytes to a unique backup without modifying source."""
        timestamp = now.astimezone(SAST).strftime("%Y%m%dT%H%M%S%f")
        base = self.path.with_name(
            f"{self.path.name}.corrupt.{timestamp}"
        )

        for index in range(1000):
            destination = (
                base if index == 0
                else base.with_name(f"{base.name}.{index}")
            )
            try:
                with self.path.open("rb") as source:
                    with destination.open("xb") as backup:
                        shutil.copyfileobj(source, backup)
                        backup.flush()
                        os.fsync(backup.fileno())
                return destination
            except FileExistsError:
                continue
            except OSError as exc:
                raise RiskStateError(
                    "Could not preserve corrupted risk state"
                ) from exc

        raise RiskStateError("Could not create a unique corruption backup")

    def _append_audit(self, record: dict) -> None:
        """Append and flush a recovery audit event."""
        try:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.audit_path.open("a", encoding="utf-8") as audit:
                audit.write(_canonical_json(record) + "\n")
                audit.flush()
                os.fsync(audit.fileno())
        except (OSError, TypeError, ValueError) as exc:
            raise RiskStateError(
                "Could not write recovery audit record; recovery aborted"
            ) from exc

    def record_realized_pnl(
        self,
        realized_pnl: float,
        equity: float,
        now: datetime,
        daily_loss_limit_pct: float = 0.02,
        weekly_loss_limit_pct: float = 0.05,
    ) -> RiskState:
        """Record incremental realised P&L and persist loss lockouts."""
        pnl_change = _valid_money("realized_pnl", realized_pnl)
        current_equity = _valid_money("equity", equity, positive=True)
        daily_limit = _valid_limit(
            "daily_loss_limit_pct", daily_loss_limit_pct
        )
        weekly_limit = _valid_limit(
            "weekly_loss_limit_pct", weekly_loss_limit_pct
        )
        now = _aware_datetime("now", now)
        local_now = now.astimezone(SAST)

        daily_key, weekly_key = period_keys(now)
        previous = self.load()
        previous_updated = datetime.fromisoformat(previous.last_updated)

        if local_now < previous_updated:
            raise RiskStateError(
                "Clock moved backwards: update timestamp regression"
            )

        if daily_key < previous.daily_period:
            raise RiskStateError(
                "Clock moved backwards: daily period regression"
            )

        if weekly_key < previous.weekly_period:
            raise RiskStateError(
                "Clock moved backwards: weekly period regression"
            )

        daily_changed = daily_key != previous.daily_period
        weekly_changed = weekly_key != previous.weekly_period

        if weekly_changed and not daily_changed:
            raise RiskStateError(
                "Inconsistent daily and weekly period change"
            )

        if daily_changed:
            daily_start = current_equity
            daily_pnl = pnl_change
            daily_locked = False
        else:
            daily_start = previous.daily_start_equity
            daily_pnl = previous.daily_net_pnl + pnl_change
            daily_locked = previous.daily_locked

        if weekly_changed:
            weekly_start = current_equity
            weekly_pnl = pnl_change
            weekly_locked = False
        else:
            weekly_start = previous.weekly_start_equity
            weekly_pnl = previous.weekly_net_pnl + pnl_change
            weekly_locked = previous.weekly_locked

        if daily_pnl <= -(daily_start * daily_limit):
            daily_locked = True

        if weekly_pnl <= -(weekly_start * weekly_limit):
            weekly_locked = True

        updated = RiskState(
            schema_version=SCHEMA_VERSION,
            account_fingerprint=self.fingerprint,
            timezone=TIMEZONE_NAME,
            daily_period=daily_key,
            weekly_period=weekly_key,
            daily_start_equity=daily_start,
            weekly_start_equity=weekly_start,
            daily_net_pnl=daily_pnl,
            weekly_net_pnl=weekly_pnl,
            daily_locked=daily_locked,
            weekly_locked=weekly_locked,
            recovery_locked=previous.recovery_locked,
            initialized_at=previous.initialized_at,
            last_updated=local_now.isoformat(),
        )

        self._write(updated, allow_replace=True)
        return updated

    def _write(self, state: RiskState, *, allow_replace: bool) -> None:
        """Write atomically using a temporary file in the destination directory."""
        self.path.parent.mkdir(parents=True, exist_ok=True)

        if self.path.exists() and not allow_replace:
            raise RiskStateError("Refusing to overwrite existing risk state")

        payload = asdict(state)
        document = dict(payload)
        document["checksum"] = _checksum(payload)

        serialized = json.dumps(
            document,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )

        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(serialized)
                temporary.flush()
                os.fsync(temporary.fileno())

            if self.path.exists() and not allow_replace:
                raise RiskStateError(
                    "Refusing to overwrite existing risk state"
                )

            os.replace(temporary_path, self.path)
            temporary_path = None

        except RiskStateError:
            raise
        except OSError as exc:
            raise RiskStateError(
                "Could not safely write risk state"
            ) from exc
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass
