# Unclassified Threat Assessment: Synchronized URL Amplification in Disclosed State-Backed Archives

**Date:** 2026-12-26  
**Classification:** Unclassified // Public Archive Analysis  
**Pipeline:** `io-investigations` v1 (`make fetch && make ingest && make detect && make verify`)  
**Datasets:** FiveThirtyEight / Clemson IRA Archive (2,944,815 posts, 2,843 actors) & EUvsDisinfo (14,497 claim/debunk records)

---

## Bottom Line Up Front (BLUF)

Automated time-window URL co-posting analysis (`300s` window, `>=5` shared events per account pair) across 2.94M disclosed Internet Research Agency (IRA) posts surfaces **19,851 synchronized edges** (**709,441 co-post events**; **6,982.41 edges per 1,000 actors**) organized into tightly compartmentalized persona clusters. **99.5% of detected edges (19,744 / 19,851) remain within the same operational account category**, with only **107 cross-category edges (0.5%)** — indicating strong operational separation between distinct target audiences and functional roles.

Run with the **exact same detector parameters** against an external public-interest election control (`SMAPPNYU/twitter_elections_public_interest`: **176,723 posts, 1,984 hashed actors**), the detector produced **0 synchronized edges (0.00 per 1,000 actors)**.

Separately, **25/25** geopolitical claim/debunk pairs from EUvsDisinfo were serialized with verified **SHA-256 + byte-offset provenance receipts** (`sha256:ed231df76321df03...`), the top 10 detected clusters were exported into a validated **STIX 2.1 bundle (27 objects, 0 dangling relationships)** mapped conservatively to three directly evidenced DISARM techniques, and live adjudication via **`fireweed-mcp` (`v0.5.0`)** deterministically admitted a grounded `C010` claim while refusing an over-claimed foreign-ministry attribution (`asserts_more_than_evidence`).

---

## IRA Archive vs. External Control (Identical Detector)

| Corpus | Posts | Actors | Synchronized Edges | Co-Post Events | Edges / 1k Actors |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **IRA Archive** (FiveThirtyEight/Clemson) | 2,944,815 | 2,843 | **19,851** | 709,441 | **6,982.41** |
| **External Control** (`SMAPPNYU` public-interest election tweets) | 176,723 | 1,984 | **0** | 0 | **0.00** |

---

## Key Telemetry & Corpus Coverage

| Account Category | Posts | Actors | Posts with URL | % with URL |
| :--- | ---: | ---: | ---: | ---: |
| `NonEnglish` | 820,802 | 1,473 | 737,676 | 89.9% |
| `RightTroll` | 710,280 | 630 | 538,311 | 75.8% |
| `NewsFeed` | 598,223 | 54 | 322,609 | 53.9% |
| `LeftTroll` | 427,141 | 233 | 306,324 | 71.7% |
| `HashtagGamer` | 241,786 | 112 | 60,671 | 25.1% |
| `Commercial` | 121,904 | 6 | 119,154 | 97.7% |
| `Unknown` | 13,539 | 211 | 10,152 | 75.0% |
| `Fearmonger` | 11,140 | 124 | 4,468 | 40.1% |

---

## Top Coordinated Clusters Detected

![IRA Synchronized URL Co-Posting Network](../data/processed/detection/cluster_network.png)

| Cluster | Nodes | Edges | Synchronized Co-Posts | Density | Primary Category | Notable Handles |
| :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `C001` | 825 | 14,869 | 109,471 | 0.0437 | `NonEnglish` | `ZUBOVNIK`, `OHMYGODKOVAL`, `OH_MISSPIZZA` |
| `C002` | 112 | 761 | 12,081 | 0.1224 | `RightTroll` | `JEANNEMCCARTHY0`, `KATERITTERRRR`, `MICHELLEARRY` |
| `C003` | 106 | 1,030 | 33,435 | 0.1851 | `LeftTroll` | `CHESPLAYSCHESS`, `ARM_2_ALAN`, `GUILLNAVARRETE` |
| `C004` | 74 | 455 | 3,530 | 0.1685 | `NonEnglish` | `KATKA_HERO`, `KYRILL_MOTO`, `GRIGA_BASH` |
| `C005` | 70 | 699 | 13,983 | 0.2894 | `HashtagGamer` | `WORLDOFHASHTAGS`, `DANAGEEZUS`, `CHRIXMORGAN` |
| `C006` | 46 | 535 | 15,284 | 0.5169 | `NonEnglish` | `DENN_NIKITIN`, `MED_HARLEY`, `MILIMILLENNIUM` |
| `C007` | 39 | 619 | 11,340 | 0.8354 | `NonEnglish` | `NOVOSTIVOLGA`, `NOVOSTIRND`, `NOVOSTIVRNEZH`, `NOVOSTIUF`, `NOVOSTICRIMEA` |
| `C008` | 38 | 82 | 1,431 | 0.1166 | `NonEnglish` | `LEENILSLEE`, `MARKBERER`, `LALAMICKYY` |
| `C009` | 26 | 104 | 691 | 0.3200 | `NonEnglish` | `TODAYINSYRIA`, `SABIRMUHMUH1`, `IBRAHIMYUSSIF21` |
| `C010` | 25 | 275 | 475,967 | 0.9167 | `RightTroll` | `BEEBCLAPTT`, `CAMELIISRT`, `CECIIISTATS`, `ELLASTRS` |

### Notable Cluster Profiles
* **`C010` (Automated Amplification Clique):** 25 `RightTroll` accounts operating at **0.9167 graph density** generated **475,967** synchronized co-posting events — an outlier amplification ring well suited for immediate rate-limit and co-share triage.
* **`C007` (Regional News-Mirroring Network):** 39 `NonEnglish` accounts (`NOVOSTIVOLGA`, `NOVOSTIRND`, `NOVOSTIVRNEZH`, `NOVOSTIUF`, `NOVOSTICRIMEA`) at **0.8354 density**, consistent with geo-branded local-news persona packaging.
* **`C009` (Syria-Focused Conflict Cluster):** 26 `NonEnglish` accounts centered on Syria conflict framing (`TODAYINSYRIA`, etc.) operating separately from domestic US persona clusters.

---

## DISARM Framework Mapping (Evidence-Bound)

Only techniques directly supported by observed telemetry are included; broader narrative/planning tactics requiring off-platform visibility are intentionally omitted.

| DISARM ID | Technique | Supporting Evidence | Confidence |
| :--- | :--- | :--- | :--- |
| `T0049` | Flooding the Information Space | High-volume synchronized URL co-posting within `300s` windows (`C010`: 475,967 events, density `0.9167`). | High |
| `T0084` | Amplify Existing Narrative | Repeated multi-account co-sharing of identical URLs (`>=5` co-post events across 19,851 edges). | High |
| `T0042` | Develop Persona / Establish Assets | 99.5% within-category compartmentalization; distinct regional `NOVOSTI*` persona cluster (`C007`). | Medium–High |

---

## Verification & Provenance Artifacts

* **Source Integrity:** Every ingested CSV is SHA-256 hashed in the DuckDB `sources` table (14 sources total).
* **Byte-Offset Claim Receipts (`data/processed/verification/fmp_snapshot.json`):** 25/25 EUvsDisinfo claim/debunk records verified by re-hashing `evidence_corpus.txt` (`sha256:ed231df76321df03...`) and slicing exact `[byte_start:byte_end]` ranges.
* **STIX 2.1 Bundle (`data/processed/verification/stix_bundle.json`):** 27 validated STIX 2.1 objects (`campaign`, `identity` with `identity_class: "group"`, `attack-pattern`, `relationship`) with 0 dangling references.
* **Live `fireweed-mcp` (`v0.5.0`) Adjudication (`data/processed/verification/fireweed_live_demo.json`):**
  * Grounded `C010` claim (`25 RightTroll accounts with density 0.9167`) → **`ADMITTED`** (`grounded_verbatim`).
  * Over-claimed attribution (`funded directly by a foreign ministry`) → **`REFUSED (asserts_more_than_evidence)`**.
  * Standard-name erasure (`Alex Rivera`) → **`ERASED — certificate issued`** (`hmac-sha256:4ab89e92635d...`, `nodes in closure: 1`, `every probe abstains: True`, `bystanders surviving: 2`, `content key destroyed: True`, state `sha256:e5d4a42b406… -> sha256:548a4a0dac5…`).
  * Dogfooding catch: `remember` admitted a claim about alphanumeric handle `ControlUser42`, yet `forget("ControlUser42")` returned *"no subject matching 'ControlUser42' is present"* — documented in `LIMITATIONS.md` as a real handle-extraction gap for social-media usernames.

---

## Confidence Levels & Intelligence Gaps

* **High Confidence:** Co-posting synchrony, cluster densities, within-category edge ratios, and `0` false-positive edges on the `SMAPPNYU` public-interest election control.
* **Key Gap (Citizen-Level Breaking-News Control):** `SMAPPNYU` reflects politicians and public-interest organizations rather than ordinary breaking-news citizens. Access to the Indiana University OSoMe 26-campaign IO + organic citizen control archive (`10.5281/zenodo.14141549`) has been requested and remains the planned v1.1 upgrade.
* **Key Gap (Cross-Dataset Linkage):** IRA tweets (historical Twitter archive) and EUvsDisinfo claims (pro-Kremlin media debunks) are currently analyzed as separate evidence streams inside the same DuckDB database rather than entity-linked across identical campaigns.

---

## Platform & Blue-Team Mitigations

1. **Co-share velocity detection:** Flag account cliques exceeding sustained synchronized URL co-posting density (e.g., `C010`'s `0.9167` clique density) for human-in-the-loop review rather than relying on content classifiers alone.
2. **Domain/persona-prefix clustering:** Group newly registered accounts sharing geo-branded naming templates (`NOVOSTI*`) plus overlapping URL schedules.
3. **Human-in-the-loop escalation:** Route borderline or low-URL-coverage categories (such as `HashtagGamer`, 25.1% URL rate) to secondary text/hashtag behavioral checks instead of applying automated takedowns from URL telemetry alone.
4. **Selective subject erasure:** When extending detection to live/mixed organic datasets, apply receipted erasure (`fireweed-mcp`'s `forget`) to unattributed bystander accounts so investigations preserve auditability without retaining innocent users' data.
