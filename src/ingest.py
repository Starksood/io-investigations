#!/usr/bin/env python3
"""Ingest public IO datasets into a source-agnostic DuckDB schema with SHA-256 manifests."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "processed" / "io_investigations.duckdb"


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return f"sha256:{h.hexdigest()}"


def init_schema(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS sources (
            source_id       VARCHAR PRIMARY KEY,
            dataset_name    VARCHAR NOT NULL,
            file_path       VARCHAR NOT NULL,
            file_sha256     VARCHAR NOT NULL,
            row_count       BIGINT NOT NULL,
            ingested_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS actors (
            actor_key       VARCHAR PRIMARY KEY,
            dataset_name    VARCHAR NOT NULL,
            handle          VARCHAR NOT NULL,
            external_id     VARCHAR,
            account_type    VARCHAR,
            account_cat     VARCHAR,
            region          VARCHAR,
            language        VARCHAR,
            is_control      BOOLEAN DEFAULT FALSE
        );

        CREATE TABLE IF NOT EXISTS posts (
            post_key        VARCHAR PRIMARY KEY,
            dataset_name    VARCHAR NOT NULL,
            source_id       VARCHAR NOT NULL,
            actor_key       VARCHAR NOT NULL,
            external_post_id VARCHAR,
            content         VARCHAR,
            published_at    VARCHAR,
            language        VARCHAR,
            region          VARCHAR,
            retweet         VARCHAR,
            followers       VARCHAR,
            following       VARCHAR,
            updates         VARCHAR,
            post_type       VARCHAR,
            tco_url         VARCHAR,
            is_control      BOOLEAN DEFAULT FALSE
        );

        CREATE TABLE IF NOT EXISTS claims (
            claim_key       VARCHAR PRIMARY KEY,
            dataset_name    VARCHAR NOT NULL,
            source_id       VARCHAR NOT NULL,
            title           VARCHAR,
            claim_text      VARCHAR,
            disproof_text   VARCHAR,
            published_date  VARCHAR,
            outlets         VARCHAR,
            target_country  VARCHAR,
            source_url      VARCHAR,
            raw_json        VARCHAR
        );
        """
    )


def ingest_ira(con: duckdb.DuckDBPyConnection) -> None:
    ira_dir = RAW_DIR / "russian-troll-tweets"
    csv_files = sorted(ira_dir.glob("IRAhandle_tweets_*.csv"))
    if not csv_files:
        print(f"[skip] No IRAhandle_tweets_*.csv found in {ira_dir}")
        return

    for csv_path in csv_files:
        file_hash = sha256_file(csv_path)
        source_id = f"ira:{csv_path.name}"
        existing = con.execute(
            "SELECT file_sha256 FROM sources WHERE source_id = ?", [source_id]
        ).fetchone()
        if existing and existing[0] == file_hash:
            print(f"[ok] {source_id} already ingested ({file_hash[:19]}...)")
            continue

        print(f"[ingest] {csv_path.name} ({file_hash[:19]}...)")
        con.execute("DELETE FROM posts WHERE source_id = ?", [source_id])
        con.execute("DELETE FROM sources WHERE source_id = ?", [source_id])

        path_str = str(csv_path)
        con.execute(
            f"""
            CREATE OR REPLACE TEMP TABLE tmp_ira AS
            SELECT * FROM read_csv_auto('{path_str}', all_varchar=true, ignore_errors=true);
            """
        )

        row_count = con.execute("SELECT COUNT(*) FROM tmp_ira").fetchone()[0]
        cols = {
            r[0].lower()
            for r in con.execute("DESCRIBE tmp_ira").fetchall()
        }

        def col(name: str, default: str = "NULL") -> str:
            return name if name.lower() in cols else default

        con.execute(
            f"""
            INSERT OR REPLACE INTO actors
            SELECT DISTINCT
                'ira:' || COALESCE(NULLIF({col('author')}, ''), {col('external_author_id', "'unknown'")}) AS actor_key,
                'ira' AS dataset_name,
                COALESCE({col('author')}, '') AS handle,
                {col('external_author_id')} AS external_id,
                {col('account_type')} AS account_type,
                {col('account_category')} AS account_cat,
                {col('region')} AS region,
                {col('language')} AS language,
                FALSE AS is_control
            FROM tmp_ira
            WHERE {col('author')} IS NOT NULL OR {col('external_author_id', 'NULL')} IS NOT NULL;
            """
        )

        con.execute(
            f"""
            INSERT OR REPLACE INTO posts
            SELECT
                'ira:' || COALESCE(NULLIF({col('tweet_id')}, ''), md5(CONCAT_WS('|', {col('author')}, {col('publish_date')}, {col('content')}))) AS post_key,
                'ira' AS dataset_name,
                ? AS source_id,
                'ira:' || COALESCE(NULLIF({col('author')}, ''), {col('external_author_id', "'unknown'")}) AS actor_key,
                {col('tweet_id')} AS external_post_id,
                {col('content')} AS content,
                {col('publish_date')} AS published_at,
                {col('language')} AS language,
                {col('region')} AS region,
                {col('retweet')} AS retweet,
                {col('followers')} AS followers,
                {col('following')} AS following,
                {col('updates')} AS updates,
                {col('post_type')} AS post_type,
                {col('tco1_step1')} AS tco_url,
                FALSE AS is_control
            FROM tmp_ira;
            """,
            [source_id],
        )

        con.execute(
            """
            INSERT INTO sources (source_id, dataset_name, file_path, file_sha256, row_count)
            VALUES (?, 'ira', ?, ?, ?)
            """,
            [source_id, str(csv_path.relative_to(ROOT)), file_hash, row_count],
        )
        print(f"  -> {row_count:,} rows")


def ingest_euvsdisinfo(con: duckdb.DuckDBPyConnection) -> None:
    eu_dir = RAW_DIR / "euvsdisinfo"
    if not eu_dir.exists():
        print(f"[skip] {eu_dir} not found")
        return

    candidates = sorted(
        p for p in eu_dir.rglob("*") if p.is_file() and p.suffix.lower() in {".csv", ".json"}
    )
    if not candidates:
        print(f"[skip] No .csv or .json files found under {eu_dir}")
        return

    for data_path in candidates:
        file_hash = sha256_file(data_path)
        source_id = f"euvsdisinfo:{data_path.relative_to(eu_dir)}"
        existing = con.execute(
            "SELECT file_sha256 FROM sources WHERE source_id = ?", [source_id]
        ).fetchone()
        if existing and existing[0] == file_hash:
            print(f"[ok] {source_id} already ingested ({file_hash[:19]}...)")
            continue

        print(f"[ingest] {source_id} ({file_hash[:19]}...)")
        path_str = str(data_path)
        try:
            if data_path.suffix.lower() == ".csv":
                con.execute(
                    f"""
                    CREATE OR REPLACE TEMP TABLE tmp_eu AS
                    SELECT * FROM read_csv_auto('{path_str}', all_varchar=true, ignore_errors=true);
                    """
                )
            else:
                con.execute(
                    f"""
                    CREATE OR REPLACE TEMP TABLE tmp_eu AS
                    SELECT * FROM read_json_auto('{path_str}', ignore_errors=true);
                    """
                )
        except Exception as exc:
            print(f"  [warn] Skipping {data_path.name}: {exc}")
            continue

        cols_info = con.execute("DESCRIBE tmp_eu").fetchall()
        col_names = [r[0] for r in cols_info]
        lower_map = {c.lower(): c for c in col_names}

        def pick(*options: str, exclude: set[str] | None = None) -> str | None:
            blocked = {e.strip('"').lower() for e in (exclude or set()) if e}
            # Exact match first so "information" resolves to "Information", not "Disinformation".
            for opt in options:
                if opt in lower_map and opt not in blocked:
                    return f'"{lower_map[opt]}"'
            for opt in options:
                for lc, real in lower_map.items():
                    if lc in blocked:
                        continue
                    if opt in lc:
                        return f'"{real}"'
            return None

        title_col = pick("title")
        claim_col = pick("summary", "claim", "disinfo", "description")
        disproof_col = pick(
            "disproof", "response", "debunk", "refutation", "information",
            exclude={claim_col} if claim_col else None,
        )
        assert claim_col != disproof_col or claim_col is None, (
            f"Claim and disproof columns collided on {claim_col}"
        )
        date_col = pick("date")
        outlet_col = pick("outlet", "source", "media")
        country_col = pick("country", "target")
        url_col = pick("url", "link")

        con.execute("DELETE FROM claims WHERE source_id = ?", [source_id])
        con.execute("DELETE FROM sources WHERE source_id = ?", [source_id])

        rows = con.execute("SELECT * FROM tmp_eu").fetchall()
        inserts = []
        for idx, row in enumerate(rows):
            rec = {col_names[i]: row[i] for i in range(len(col_names))}
            key_material = json.dumps(rec, sort_keys=True, default=str)
            claim_key = f"eu:{hashlib.sha256(key_material.encode('utf-8')).hexdigest()[:16]}"

            def get_val(expr: str | None) -> str | None:
                if expr is None:
                    return None
                raw_name = expr.strip('"')
                val = rec.get(raw_name)
                return str(val) if val is not None else None

            inserts.append(
                (
                    claim_key,
                    "euvsdisinfo",
                    source_id,
                    get_val(title_col),
                    get_val(claim_col),
                    get_val(disproof_col),
                    get_val(date_col),
                    get_val(outlet_col),
                    get_val(country_col),
                    get_val(url_col),
                    key_material,
                )
            )

        if inserts:
            con.executemany(
                """
                INSERT OR REPLACE INTO claims (
                    claim_key, dataset_name, source_id, title, claim_text,
                    disproof_text, published_date, outlets, target_country,
                    source_url, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                inserts,
            )

        con.execute(
            """
            INSERT INTO sources (source_id, dataset_name, file_path, file_sha256, row_count)
            VALUES (?, 'euvsdisinfo', ?, ?, ?)
            """,
            [source_id, str(data_path.relative_to(ROOT)), file_hash, len(inserts)],
        )
        print(f"  -> {len(inserts):,} rows (columns: {', '.join(col_names[:8])})")


def show_status(con: duckdb.DuckDBPyConnection) -> None:
    print("\n=== DuckDB Status ===")
    for table in ("sources", "actors", "posts", "claims"):
        cnt = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table:<10}: {cnt:,}")
    print("\n=== Sources ===")
    for row in con.execute(
        "SELECT source_id, row_count, file_sha256 FROM sources ORDER BY source_id"
    ).fetchall():
        print(f"  {row[0]:<40} {row[1]:>10,} rows  {row[2][:23]}...")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--status", action="store_true", help="Print DB summary only")
    args = parser.parse_args()

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    init_schema(con)

    if not args.status:
        ingest_ira(con)
        ingest_euvsdisinfo(con)

    show_status(con)
    con.close()


if __name__ == "__main__":
    main()
