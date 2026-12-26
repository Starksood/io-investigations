#!/usr/bin/env python3
"""Run the exact same 300s URL co-posting detector on an external organic control CSV."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CONTROL_DIR = ROOT / "data" / "raw" / "control_elections"
DB_PATH = ROOT / "data" / "processed" / "io_investigations.duckdb"
DETECT_DIR = ROOT / "data" / "processed" / "detection"
OUT_PATH = DETECT_DIR / "control_comparison.json"

URL_RE = re.compile(r"https?://\S+")


def extract_first_url(text: str | None) -> str | None:
    if not text:
        return None
    m = URL_RE.search(text)
    if not m:
        return None
    return m.group(0).rstrip(".,);\"'")


def find_control_csvs() -> list[Path]:
    if not CONTROL_DIR.exists():
        return []
    return sorted(
        p for p in CONTROL_DIR.rglob("*")
        if p.is_file() and p.suffix.lower() in {".csv", ".gz"} and not p.name.startswith(".")
    )


def ingest_control(con: duckdb.DuckDBPyConnection, csv_paths: list[Path]) -> int:
    con.execute("DELETE FROM posts WHERE dataset_name = 'control_elections'")
    con.execute("DELETE FROM actors WHERE dataset_name = 'control_elections'")
    con.execute("DELETE FROM sources WHERE dataset_name = 'control_elections'")

    total = 0
    for path in csv_paths:
        h = hashlib.sha256(path.read_bytes()).hexdigest()
        source_id = f"control:{path.name}"
        try:
            df = pd.read_csv(path, dtype=str, low_memory=False)
        except Exception as exc:
            print(f"[warn] Skipping {path.name}: {exc}")
            continue

        cols = {c.lower(): c for c in df.columns}
        user_col = cols.get("user__screen_name") or cols.get("username") or cols.get("screen_name") or cols.get("author")
        date_col = cols.get("created_at") or cols.get("date") or cols.get("timestamp")
        text_col = cols.get("text") or cols.get("full_text") or cols.get("content")
        url_col = cols.get("url") or cols.get("urls") or cols.get("expanded_url")
        id_col = cols.get("id_str") or cols.get("id") or cols.get("tweet_id")

        if not (user_col and date_col):
            print(f"[skip] {path.name}: missing user/date columns ({list(df.columns)[:8]})")
            continue

        rows = []
        actors = set()
        for idx, rec in df.iterrows():
            handle = str(rec.get(user_col) or "").strip()
            if not handle or handle.lower() == "nan":
                continue
            # Anonymize handles with SHA-256 prefix for privacy-safe control storage.
            actor_key = "ctrl:" + hashlib.sha256(handle.lower().encode("utf-8")).hexdigest()[:12]
            actors.add(actor_key)
            content = str(rec.get(text_col) or "") if text_col else ""
            raw_url = str(rec.get(url_col) or "") if url_col else ""
            if not raw_url or raw_url.lower() == "nan":
                raw_url = extract_first_url(content) or ""
            post_id = str(rec.get(id_col) or idx) if id_col else str(idx)
            rows.append(
                (
                    f"ctrl:{path.name}:{post_id}:{idx}",
                    "control_elections",
                    source_id,
                    actor_key,
                    post_id,
                    content,
                    str(rec.get(date_col) or ""),
                    raw_url if len(raw_url) > 12 else None,
                    True,
                )
            )

        if not rows:
            continue

        con.executemany(
            """
            INSERT OR IGNORE INTO actors (actor_key, dataset_name, handle, account_type, account_cat, is_control)
            VALUES (?, 'control_elections', ?, 'public_interest', 'OrganicControl', TRUE)
            """,
            [(a, a) for a in actors],
        )
        con.executemany(
            """
            INSERT OR IGNORE INTO posts (
                post_key, dataset_name, source_id, actor_key, external_post_id,
                content, published_at, tco_url, is_control
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        con.execute(
            """
            INSERT INTO sources (source_id, dataset_name, file_path, file_sha256, row_count)
            VALUES (?, 'control_elections', ?, ?, ?)
            """,
            [source_id, str(path.relative_to(ROOT)), f"sha256:{h}", len(rows)],
        )
        total += len(rows)
        print(f"[control-ingest] {path.name}: {len(rows):,} rows, {len(actors):,} hashed actors")
    return total


def measure_coposting(con: duckdb.DuckDBPyConnection, is_control: bool, window_sec: int = 300, min_events: int = 5) -> dict:
    flag = "TRUE" if is_control else "FALSE"
    actors_cnt = con.execute(f"SELECT COUNT(DISTINCT actor_key) FROM posts WHERE is_control = {flag}").fetchone()[0]
    posts_cnt = con.execute(f"SELECT COUNT(*) FROM posts WHERE is_control = {flag}").fetchone()[0]

    edges = con.execute(
        f"""
        WITH parsed AS (
            SELECT
                actor_key,
                tco_url AS url,
                COALESCE(
                    try_strptime(published_at, '%a %b %d %H:%M:%S %z %Y'),
                    try_strptime(published_at, '%Y-%m-%d %H:%M:%S%z'),
                    try_strptime(published_at, '%Y-%m-%d %H:%M:%S'),
                    try_strptime(published_at, '%m/%d/%Y %H:%M')
                ) AS ts
            FROM posts
            WHERE is_control = {flag}
              AND tco_url IS NOT NULL
              AND length(trim(tco_url)) > 12
        ),
        valid_urls AS (
            SELECT url
            FROM parsed
            WHERE ts IS NOT NULL
            GROUP BY url
            HAVING COUNT(DISTINCT actor_key) >= 2 AND COUNT(*) <= 50
        ),
        scoped AS (
            SELECT p.* FROM parsed p JOIN valid_urls v ON v.url = p.url WHERE p.ts IS NOT NULL
        ),
        pairs AS (
            SELECT a.actor_key AS src, b.actor_key AS dst, a.url
            FROM scoped a
            JOIN scoped b
              ON a.url = b.url
             AND a.actor_key < b.actor_key
             AND ABS(epoch(a.ts) - epoch(b.ts)) <= {window_sec}
        )
        SELECT COUNT(*) AS edge_cnt, COALESCE(SUM(cnt), 0) AS total_events
        FROM (
            SELECT src, dst, COUNT(*) AS cnt
            FROM pairs
            GROUP BY 1, 2
            HAVING COUNT(*) >= {min_events}
        );
        """
    ).fetchone()

    edge_cnt, total_events = int(edges[0]), int(edges[1])
    return {
        "posts": posts_cnt,
        "actors": actors_cnt,
        "edges": edge_cnt,
        "total_co_post_events": total_events,
        "edges_per_1k_actors": round(1000.0 * edge_cnt / actors_cnt, 2) if actors_cnt else 0.0,
    }


def main() -> None:
    csv_paths = find_control_csvs()
    if not csv_paths:
        raise SystemExit(
            f"No control CSVs found in {CONTROL_DIR}.\n"
            "Run `make fetch-control` first."
        )

    con = duckdb.connect(str(DB_PATH))
    ingested = ingest_control(con, csv_paths)
    if ingested == 0:
        raise SystemExit("No usable rows ingested from control dataset.")

    print("\n[compare] Running identical 300s / >=5 co-post detector on both corpora...")
    ira_stats = measure_coposting(con, is_control=False)
    ctrl_stats = measure_coposting(con, is_control=True)

    comparison = {
        "parameters": {"window_seconds": 300, "min_shared_events": 5, "max_url_freq": 50},
        "ira_archive": ira_stats,
        "external_control_elections": ctrl_stats,
    }
    DETECT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(comparison, indent=2), encoding="utf-8")

    print("\n=== IRA vs. External Control (Same Detector) ===")
    print(f"IRA Archive    : {ira_stats['posts']:>9,} posts | {ira_stats['actors']:>5,} actors | {ira_stats['edges']:>6,} edges ({ira_stats['edges_per_1k_actors']:>7.2f} / 1k actors)")
    print(f"Control Public : {ctrl_stats['posts']:>9,} posts | {ctrl_stats['actors']:>5,} actors | {ctrl_stats['edges']:>6,} edges ({ctrl_stats['edges_per_1k_actors']:>7.2f} / 1k actors)")
    print(f"Saved to       : {OUT_PATH.relative_to(ROOT)}")
    con.close()


if __name__ == "__main__":
    main()
