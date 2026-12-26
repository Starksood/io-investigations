# IO Investigations

End-to-end, reproducible influence-operation (IO) investigation pipeline built on public, already-disclosed datasets — combining DuckDB ingestion, synchronized URL co-posting detection, an external election-tweet negative control, live **`fireweed-mcp`** adjudication, and validated **STIX 2.1 / DISARM** export.

![IRA Synchronized URL Co-Posting — Featured Operational Clusters](data/processed/detection/cluster_network.png)

## Headline Findings (v1.0)

| Metric | IRA Archive (`FiveThirtyEight/Clemson`) | External Control (`SMAPPNYU`) |
| :--- | ---: | ---: |
| Posts analyzed | 2,944,815 | 176,723 |
| Actors | 2,843 | 1,984 *(hashed)* |
| Synchronized edges (`300s` window, `>=5` shared URLs) | **19,851** | **0** |
| Edges per 1,000 actors | **6,982.41** | **0.00** |
| Within-category edge compartmentalization | **99.5%** (19,744 / 19,851) | N/A |

- **Report:** [report/ASSESSMENT.md](report/ASSESSMENT.md) · [report/ASSESSMENT.pdf](report/ASSESSMENT.pdf)
- **Caveats & v2 Roadmap:** [report/LIMITATIONS.md](report/LIMITATIONS.md)
- **Machine-Readable Outputs:** [STIX 2.1 Bundle](data/processed/verification/stix_bundle.json) (27 objects, 0 dangling refs) · [FMP v2 Snapshot](data/processed/verification/fmp_snapshot.json) (25/25 verified byte-offset receipts) · [Live `fireweed-mcp` Demo](data/processed/verification/fireweed_live_demo.json)

## Data Sources

1. **FiveThirtyEight / Clemson IRA Troll Tweets** (`data/raw/russian-troll-tweets`) — https://github.com/fivethirtyeight/russian-troll-tweets
2. **EUvsDisinfo** (`data/raw/euvsdisinfo`) — https://github.com/FloFloB/Euvsdisinfo-dataset
3. **SMAPPNYU Public-Interest Election Control** (`data/raw/control_elections`) — https://github.com/SMAPPNYU/twitter_elections_public_interest
4. **Planned v2 (pending Zenodo approval):** Indiana University OSoMe *Labeled Datasets for Research on Information Operations* (`https://doi.org/10.5281/zenodo.14141549`). The DuckDB schema is source-agnostic (`is_control` column) for zero-rework plug-in.

## Pipeline Layout

- `src/ingest.py` — Normalizes raw CSVs into DuckDB with SHA-256 source manifests.
- `src/control.py` — Runs the exact same `300s` / `>=5` detector on the external control dataset.
- `src/detect.py` — Time-window URL co-posting, NetworkX community detection, and 2×3 cluster visualization.
- `src/verify.py` — Byte-offset receipted FMP v2-compatible snapshot + validated STIX 2.1 / DISARM bundle.
- `src/fireweed_live.py` — Live `fireweed-mcp` (`v0.5.0`) `remember()` refusal + `forget()` erasure certificate demo.
- `src/export_pdf.py` — Renders `report/ASSESSMENT.md` into a print-ready `report/ASSESSMENT.pdf`.

## Reproduce

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install fireweed-mcp
make fetch && make fetch-control
make ingest && make control && make detect && make verify && make verify-live
```

Raw datasets and `.duckdb` files are gitignored and never redistributed in this repo.
