# FoilPulse

## Local Python check and CLI probe

FoilPulse is a standard-library receiving desk for matched exposure rounds and physical witness specimens. The local workflow runs on Python 3.11 or newer.

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_*.py' -v
PYTHONPATH=src python3 -m foilpulse --ledger :memory: demo
PYTHONPATH=src python3 -m foilpulse --ledger :memory: fault-replay
PYTHONPATH=src python3 -m foilpulse bench --count 20
```

The CLI stores a docket in SQLite. `call` accepts a JSON operation, `routes` lists the available operations, and `serve` exposes `/healthz`, `/routes`, and JSON requests at `/desk/<operation>`.

A docket collects matched exposure rounds, seals an immutable observation digest, and accepts an explicit reviewer clearance. Original specimens carry separate backing identities for their left and right faces. Staging chooses an intact or split physical package. Readers declare their actual aperture. Receipts persist the physical package footprint and the face shown to the reader. The reconciliation views compare those receipts with the journal and current custody records.

## HTTP desk

```bash
PYTHONPATH=src python3 -m foilpulse --ledger /tmp/foilpulse.sqlite serve --host 127.0.0.1 --port 23641
```

Send JSON to `POST /desk/register`, `POST /desk/observe`, `POST /desk/seal`, `POST /desk/approve`, `POST /desk/load`, `POST /desk/stage`, `POST /desk/mount`, `POST /desk/hold`, and `POST /desk/claim`. The `routes` operation enumerates the complete local API.

## Bench commissioning

Start the local desk with a fresh SQLite file. Run `demo` against it to commission the ordinary reader. Run the same command a second time to verify the receipt is read back from the ledger. This fixture uses one original and an explicit floor review. The settings returned by `readers` are scoped to that docket.

The aperture probe can be used before a receiver commits a new request. It reports which prepared article would fit and the corresponding free width. To inspect held backing serials, ask the bench for `hold-register` or look for a specific serial with `backing-status`.

## Docker Compose

The optional Compose file runs one local Python service with a persistent SQLite volume.

```bash
docker compose up --build
```
