#!/usr/bin/env python3
"""Emit deterministic receipted evidence (FMP v2-compatible) and STIX 2.1 bundle for top IO clusters."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "io_investigations.duckdb"
DETECT_DIR = ROOT / "data" / "processed" / "detection"
OUT_DIR = ROOT / "data" / "processed" / "verification"

# Stable UUIDv5 namespace so regenerated STIX IDs are deterministic across runs.
NS = uuid.UUID("a3b8c9d0-4e5f-4a6b-8c7d-9e0f1a2b3c4d")

# Intentionally narrow DISARM mapping: only techniques directly supported by observed telemetry.
DISARM_EVIDENCE = {
    "T0049": {
        "name": "Flooding the Information Space",
        "rationale": "High-volume synchronized URL co-posting within 300-second windows (e.g., C010 density 0.9167).",
    },
    "T0084": {
        "name": "Amplify Existing Narrative",
        "rationale": "Accounts repeatedly co-share identical URLs across tightly coupled cliques.",
    },
    "T0042": {
        "name": "Develop Persona / Establish Assets",
        "rationale": "99.5% of co-posting edges stay inside the same operational account category (RightTroll, LeftTroll, NonEnglish).",
    },
}


def stix_id(stix_type: str, key: str) -> str:
    return f"{stix_type}--{uuid.uuid5(NS, f'{stix_type}:{key}')}"


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def build_eu_receipts(con: duckdb.DuckDBPyConnection, limit: int = 25) -> list[dict]:
    """Create byte-offset receipted claim records from EUvsDisinfo (grounded_verbatim)."""
    rows = con.execute(
        """
        SELECT claim_key, title, claim_text, disproof_text, published_date, outlets, target_country, source_url
        FROM claims
        WHERE claim_text IS NOT NULL AND length(trim(claim_text)) > 40
          AND disproof_text IS NOT NULL AND length(trim(disproof_text)) > 40
        ORDER BY published_date DESC NULLS LAST
        LIMIT ?
        """,
        [limit],
    ).fetchall()

    # Serialize a canonical evidence corpus document whose exact byte offsets are verifiable.
    corpus_chunks = []
    nodes = []
    cursor = 0
    for row in rows:
        claim_key, title, claim_text, disproof_text, pub_date, outlets, country, src_url = row
        span = f"[{pub_date or 'undated'}] {title or ''}\nCLAIM: {claim_text.strip()}\nDEBUNK: {disproof_text.strip()}\n"
        raw_bytes = span.encode("utf-8")
        byte_start = cursor
        byte_end = cursor + len(raw_bytes)
        cursor = byte_end + 1
        corpus_chunks.append(raw_bytes + b"\n")

        nodes.append(
            {
                "node_id": f"node:{claim_key}",
                "claim": (title or claim_text[:140]).strip(),
                "node_type": "fact",
                "status": {"memory_state": "disputed"},
                "domains": ["geopolitics", "disinformation"],
                "provenance": {
                    "source_turn_id": f"euvsdisinfo:{claim_key}",
                    "source_span": span.strip(),
                    "grounding_class": "grounded_verbatim",
                    "doc_hash": "",  # populated once full corpus bytes are finalized
                    "byte_start": byte_start,
                    "byte_end": byte_end,
                    "source_url": src_url,
                    "outlets": outlets,
                    "target_country": country,
                },
            }
        )

    full_doc = b"".join(corpus_chunks)
    doc_hash = sha256_bytes(full_doc)
    corpus_path = OUT_DIR / "evidence_corpus.txt"
    corpus_path.write_bytes(full_doc)

    # Populate doc_hash and self-verify every single byte slice.
    verified = 0
    for node in nodes:
        prov = node["provenance"]
        prov["doc_hash"] = doc_hash
        sliced = full_doc[prov["byte_start"] : prov["byte_end"]].decode("utf-8").strip()
        assert sliced == prov["source_span"], f"Receipt mismatch on {node['node_id']}"
        verified += 1

    print(f"[receipts] Verified {verified}/{len(nodes)} byte-offset receipts against {doc_hash[:23]}...")
    return nodes


def build_stix_bundle(summary: dict, clusters_df: pd.DataFrame) -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    objects: list[dict] = []

    campaign_id = stix_id("campaign", "ira-coordinated-url-amplification")
    objects.append(
        {
            "type": "campaign",
            "spec_version": "2.1",
            "id": campaign_id,
            "created": now,
            "modified": now,
            "name": "IRA Synchronized URL Co-Posting (FiveThirtyEight/Clemson Archive)",
            "description": (
                f"Coordinated URL co-posting across {summary['graph']['nodes']} accounts, "
                f"{summary['graph']['edges']} edges, and {summary['graph']['communities']} communities "
                f"(window={summary['parameters']['window_seconds']}s, "
                f"min_events={summary['parameters']['min_shared_events']}). "
                f"{summary['graph']['same_category_edges']}/{summary['graph']['edges']} edges "
                "occur within the same operational account category."
            ),
            "labels": ["information-operation", "cib", "public-archive"],
        }
    )

    # Explicit typing override (does NOT inherit FMP's known 'person'-default entity_type defect).
    for row in clusters_df.head(10).itertuples(index=False):
        cid = stix_id("identity", f"cluster:{row.cluster_id}")
        objects.append(
            {
                "type": "identity",
                "spec_version": "2.1",
                "id": cid,
                "created": now,
                "modified": now,
                "name": f"IO Cluster {row.cluster_id} ({row.top_category})",
                "identity_class": "group",
                "description": (
                    f"{row.nodes} accounts, {row.edges} edges, {row.total_co_posts} synchronized co-posts, "
                    f"density={row.density}. Top handles: {row.top_handles}."
                ),
                "labels": [f"category:{row.top_category}", "detected-cluster"],
            }
        )
        objects.append(
            {
                "type": "relationship",
                "spec_version": "2.1",
                "id": stix_id("relationship", f"{row.cluster_id}:attributed-to:{campaign_id}"),
                "created": now,
                "modified": now,
                "relationship_type": "attributed-to",
                "source_ref": cid,
                "target_ref": campaign_id,
                "description": f"Cluster {row.cluster_id} exhibits synchronized co-posting within the IRA archive.",
            }
        )

    for tech_id, meta in DISARM_EVIDENCE.items():
        ap_id = stix_id("attack-pattern", f"disarm:{tech_id}")
        objects.append(
            {
                "type": "attack-pattern",
                "spec_version": "2.1",
                "id": ap_id,
                "created": now,
                "modified": now,
                "name": f"{tech_id}: {meta['name']}",
                "description": meta["rationale"],
                "external_references": [
                    {
                        "source_name": "DISARM",
                        "external_id": tech_id,
                        "url": f"https://github.com/DISARMFoundation/DISARMframeworks/tree/main/DISARM_MASTER_DATA",
                    }
                ],
            }
        )
        objects.append(
            {
                "type": "relationship",
                "spec_version": "2.1",
                "id": stix_id("relationship", f"{campaign_id}:uses:{tech_id}"),
                "created": now,
                "modified": now,
                "relationship_type": "uses",
                "source_ref": campaign_id,
                "target_ref": ap_id,
                "description": meta["rationale"],
            }
        )

    bundle = {
        "type": "bundle",
        "id": stix_id("bundle", "io-investigations-v1"),
        "objects": objects,
    }
    validate_stix_bundle(bundle)
    return bundle


def validate_stix_bundle(bundle: dict) -> None:
    assert bundle.get("type") == "bundle", "Root must be a STIX bundle"
    ids = set()
    for obj in bundle.get("objects", []):
        assert obj.get("spec_version") == "2.1", f"Missing spec_version 2.1 on {obj.get('id')}"
        assert obj.get("id") and "--" in obj["id"], f"Invalid STIX id: {obj.get('id')}"
        assert obj["id"] not in ids, f"Duplicate STIX id: {obj['id']}"
        ids.add(obj["id"])
    for obj in bundle.get("objects", []):
        if obj["type"] == "relationship":
            assert obj["source_ref"] in ids, f"Dangling source_ref: {obj['source_ref']}"
            assert obj["target_ref"] in ids, f"Dangling target_ref: {obj['target_ref']}"
    print(f"[stix] Validated {len(ids)} STIX 2.1 objects with 0 dangling relationships.")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = DETECT_DIR / "summary.json"
    clusters_path = DETECT_DIR / "clusters.csv"
    if not summary_path.exists() or not clusters_path.exists():
        raise SystemExit("Run `make detect` first.")

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    clusters_df = pd.read_csv(clusters_path)

    con = duckdb.connect(str(DB_PATH), read_only=True)
    fmp_nodes = build_eu_receipts(con, limit=25)
    con.close()

    fmp_snapshot = {
        "snapshot_version": 2,
        "fireweed_version": "io-investigations-adapter-0.1",
        "nodes": fmp_nodes,
        "entities": [
            {
                "entity_id": f"entity:cluster:{row.cluster_id}",
                "canonical_name": f"IO Cluster {row.cluster_id}",
                "entity_type": "organization",
                "aliases": [h.strip() for h in str(row.top_handles).split(",") if h.strip()],
            }
            for row in clusters_df.head(10).itertuples(index=False)
        ],
        "relations": [],
    }
    fmp_path = OUT_DIR / "fmp_snapshot.json"
    fmp_path.write_text(json.dumps(fmp_snapshot, indent=2), encoding="utf-8")

    stix_bundle = build_stix_bundle(summary, clusters_df)
    stix_path = OUT_DIR / "stix_bundle.json"
    stix_path.write_text(json.dumps(stix_bundle, indent=2), encoding="utf-8")

    print(f"Outputs written to: {OUT_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
