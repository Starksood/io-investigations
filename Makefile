PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: help fetch fetch-control ingest control detect verify verify-live pdf status clean

help:
	@echo "Targets:"
	@echo "  make fetch         - Download FiveThirtyEight IRA & EUvsDisinfo repos into data/raw/"
	@echo "  make fetch-control - Download SMAPPNYU public-interest election control dataset"
	@echo "  make ingest        - Build data/processed/io_investigations.duckdb with SHA-256 manifests"
	@echo "  make control       - Run the same 300s detector on the external control dataset"
	@echo "  make detect        - Run time-window co-posting & graph cluster detection"
	@echo "  make verify        - Emit byte-offset FMP v2 receipted snapshot + validated STIX 2.1 bundle"
	@echo "  make verify-live   - Run live fireweed-mcp remember() refusal + forget() erasure demo"
	@echo "  make pdf           - Render report/ASSESSMENT.md to report/ASSESSMENT.pdf"
	@echo "  make status        - Show row counts and ingested source hashes"
	@echo "  make clean         - Remove derived DuckDB database"

fetch:
	mkdir -p data/raw data/processed
	@if [ ! -d data/raw/russian-troll-tweets ]; then \
		git clone --depth 1 https://github.com/fivethirtyeight/russian-troll-tweets.git data/raw/russian-troll-tweets; \
	else \
		echo "data/raw/russian-troll-tweets already present"; \
	fi
	@if [ ! -d data/raw/euvsdisinfo ]; then \
		git clone --depth 1 https://github.com/FloFloB/Euvsdisinfo-dataset.git data/raw/euvsdisinfo; \
	else \
		echo "data/raw/euvsdisinfo already present"; \
	fi
	ls -lh data/raw/russian-troll-tweets/*.csv 2>/dev/null || true
	find data/raw/euvsdisinfo -maxdepth 3 \( -name "*.csv" -o -name "*.json" -o -name "*.xlsx" \) -exec ls -lh {} + 2>/dev/null || true

fetch-control:
	mkdir -p data/raw
	@if [ ! -d data/raw/control_elections ]; then \
		git clone --depth 1 https://github.com/SMAPPNYU/twitter_elections_public_interest.git data/raw/control_elections; \
	else \
		echo "data/raw/control_elections already present"; \
	fi
	find data/raw/control_elections -maxdepth 3 \( -name "*.csv" -o -name "*.csv.gz" \) -exec ls -lh {} + 2>/dev/null || true

ingest:
	$(PYTHON) src/ingest.py

control:
	$(PYTHON) src/control.py

detect:
	$(PYTHON) src/detect.py

verify:
	$(PYTHON) src/verify.py

verify-live:
	$(PYTHON) src/fireweed_live.py

pdf:
	$(PYTHON) src/export_pdf.py

status:
	$(PYTHON) src/ingest.py --status

clean:
	rm -f data/processed/io_investigations.duckdb data/processed/io_investigations.duckdb.wal
