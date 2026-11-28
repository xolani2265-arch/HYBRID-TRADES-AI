# Windows development setup

## Requirements

- Windows 10/11, 64-bit.
- MetaTrader 5 terminal installed for the later read-only connectivity milestone.
- Python 3.10 or later, 64-bit. Use a Python version supported by the MetaTrader5 package when that optional integration is installed.
- Git.

## Clone the repository

Open PowerShell:

```powershell
git clone https://github.com/xolani2265-arch/HYBRID-TRADES-AI.git
cd HYBRID-TRADES-AI
```

## Create the virtual environment

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If PowerShell blocks activation, run this once for the current terminal only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Run tests

```powershell
python -m pytest
```

## Current implementation status

The first engine is a deterministic, research-only M1 breakout baseline with M5/M15 context. It consumes candle DataFrames supplied by the caller. It does not connect to MT5, request quotes, place orders, calculate broker lot sizes or manage positions.

The next implementation milestone is a read-only MT5 adapter that:
- connects only to an already-running terminal;
- reads account mode and terminal status without sending orders;
- discovers symbols and their live contract specifications;
- retrieves M1/M5/M15 bars and current bid/ask;
- normalizes timestamps and checks data freshness;
- never stores passwords or account credentials in source control.

Do not add broker credentials, account numbers, API tokens or terminal passwords to this repository.
