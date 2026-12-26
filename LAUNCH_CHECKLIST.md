# Launch & Distribution Checklist (No LinkedIn / Low-OPSEC)

## Pending Data Gate
- [ ] Indiana University OSoMe Zenodo request (`10.5281/zenodo.14141549`) — when approved, plug into DuckDB with `is_control = TRUE`.

## Approved Immediate Rollout
- [ ] Run `make fetch-control && make control` (external organic breaking-news/election baseline).
- [ ] Run `make verify-live` (real `fireweed-mcp` `remember` refusal + `forget` erasure certificate).
- [ ] Update `report/ASSESSMENT.md` with control comparison numbers and export a clean 2-page PDF.
- [ ] Push repo to GitHub (raw data stays gitignored):
  - Pin repo to GitHub profile
  - Add topics: `threat-intelligence`, `disarm`, `stix`, `information-operations`, `osint`, `duckdb`
  - Put `cluster_network.png` + BLUF hook at the top of `README.md`
- [ ] Direct outreach / job applications: link GitHub repo + 2-page PDF directly to hiring managers & CTI/T&S teams.

## Queued
- [ ] **Hacker News (`Show HN`)** post once Zenodo/control numbers are finalized:
  - Draft title: `Show HN: Detecting 99.5% compartmentalized URL co-posting across 2.94M disclosed IRA tweets`
  - Keep post focused on methodology, false-positive control, `LIMITATIONS.md`, and STIX 2.1 / DISARM export.
