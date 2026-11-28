# Price Action Engine V2 — implementation contract

Status: **research-only**. V2 adds descriptive price zones, ATR-normalized
candle displacement and a finite breakout/retest pattern detector. It does not
place orders, estimate a win probability or claim institutional intent.

## Added components

- **Support/resistance zones:** cluster confirmed swing highs and lows within a
  caller-supplied tolerance expressed in the instrument's price units. Every
  pivot must already be confirmed by its right-hand bars. Zones require at
  least two touches by default.
- **ATR displacement:** identifies a directional candle body relative to
  trailing ATR and requires the close to be near the directional end of the
  candle. ATR is calculated using the existing indicator implementation.
- **Breakout/retest:** requires a completed close outside a zone, then a later
  candle that overlaps the zone and closes back beyond the broken boundary.
  Pending breakouts expire after a configurable number of bars.

## Important limitations

- A zone tolerance is instrument- and timeframe-dependent; it must be calibrated
  from Deriv symbol tick size and historical behaviour, not copied across all
  instruments.
- A zone is a descriptive price band, not proof that institutions defended it.
- A displacement candle is not automatically a valid entry.
- A breakout/retest pattern can fail after detection. It is not a profitability
  claim or a standalone trade instruction.
- The current detector is a first research implementation. It does not yet
  include a full trend-state/CHoCH state machine, volume confirmation or
  multi-timeframe routing.

## Validation

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

V2 must pass unit tests, then receive chronological out-of-sample evaluation
with realistic spread, commission, slippage and fill assumptions. Do not connect
these research events to the MT5 execution layer before separate approval and
risk-control validation.
