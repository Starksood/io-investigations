# Limitations & Methodological Caveats

This document records known blind spots and scope limits in `io-investigations` v1 so results are never overstated.

## 1. Negative Control Scope (External Control Added; Citizen-Level Pending)
* Running the exact same `300s` / `>=5` detector against **`SMAPPNYU/twitter_elections_public_interest`** (176,723 tweets, 1,984 hashed actors) yielded **0 false-positive edges (`0.00` / 1k actors)** versus **19,851 edges (`6,982.41` / 1k actors)** in the IRA archive.
* **Caveat:** `SMAPPNYU` tracks politicians, candidates, and public-interest organizations rather than ordinary breaking-news citizen bursts, so its URL-sharing cadence differs from viral grassroots events.
* **Planned Upgrade:** Access to Indiana University OSoMe's *Labeled Datasets for Research on Information Operations* (`https://doi.org/10.5281/zenodo.14141549`, 26 IO campaigns + ~13M organic control posts) has been requested and will plug into the existing DuckDB `is_control` column.

## 2. Modality & URL-Coverage Bias
* `detect.py` measures synchronized **URL (`tco_url`) co-posting**.
* URL coverage varies sharply across account categories: `Commercial` (**97.7%**), `NonEnglish` (**89.9%**), `RightTroll` (**75.8%**), `LeftTroll` (**71.7%**), `NewsFeed` (**53.9%**), `Fearmonger` (**40.1%**), and `HashtagGamer` (**25.1%**).
* Pure text, meme/image, and hashtag-only coordination are systematically undercounted by this detector.

## 3. Historical Archive vs. Modern AI-Enabled IO
* The FiveThirtyEight / Clemson IRA dataset captures historical pre-LLM Twitter activity.
* Modern influence operations increasingly use LLM-generated paraphrasing, cross-platform migration, and lower-velocity posting—meaning fixed `300s` exact-URL detectors would miss paraphrased or AI-diversified amplification without semantic similarity and temporal-distribution checks.

## 4. Parameter Sensitivity & Single-Dataset Scope
* Results reflect one parameter setting (`window_seconds=300`, `min_shared_events=5`, `max_url_freq=50`). A proper v1.1 evaluation should sweep window sizes (`60s`, `300s`, `900s`) and publish precision/recall with hand-labeled cluster counts and confidence notes.
* EUvsDisinfo claims and IRA posts are stored in the same DuckDB database for unified provenance verification, **not** claimed to represent identical tweets or overlapping dates.

## 5. STIX 2.1 / FMP Schema Boundary
* `verify.py` emits an FMP v2-compatible JSON snapshot with independent SHA-256 + byte-offset self-verification.
* Per `fireweed-mcp`'s documented `entity_type` defect (where writers currently default entities to `person`), `verify.py` explicitly overrides cluster types to `organization` / STIX `identity_class: "group"` rather than passing `person` through to downstream consumers.
* STIX validation checks structure, `spec_version: "2.1"`, ID uniqueness, and zero dangling relationship references; full OASIS `stix2-validator` CI integration is planned for v1.1.

## 6. Live `fireweed-mcp` (`v0.5.0`) Dogfooding Finding
* Calling `remember` + `forget` over stdio JSON-RPC surfaced a genuine limitation for OSINT/social-media workloads: a claim containing the alphanumeric handle `ControlUser42` was **admitted** (`grounded_verbatim`), but `forget("ControlUser42")` returned *"no subject matching 'ControlUser42' is present in the substrate — nothing to erase."*
* This is a useful real-world finding for `fireweed-mcp`: social-media handles and account IDs require explicit entity extraction before `forget` can guarantee subject-level erasure on non-prose names.
