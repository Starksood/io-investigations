#!/usr/bin/env python3
"""Detect coordinated URL co-posting bursts and account clusters from DuckDB."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import duckdb
import matplotlib
import networkx as nx
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "io_investigations.duckdb"
OUT_DIR = ROOT / "data" / "processed" / "detection"


def build_co_post_edges(
    con: duckdb.DuckDBPyConnection,
    window_seconds: int = 300,
    min_shared_events: int = 5,
    max_url_freq: int = 50,
) -> pd.DataFrame:
    """Find account pairs sharing the exact same non-trivial URL within window_seconds."""
    query = f"""
        WITH parsed AS (
            SELECT
                p.actor_key,
                a.handle,
                COALESCE(NULLIF(a.account_cat, ''), 'Unknown') AS account_cat,
                p.tco_url AS url,
                COALESCE(
                    try_strptime(p.published_at, '%m/%d/%Y %H:%M'),
                    try_strptime(p.published_at, '%Y-%m-%d %H:%M:%S'),
                    try_strptime(p.published_at, '%Y-%m-%d %H:%M')
                ) AS ts
            FROM posts p
            JOIN actors a ON a.actor_key = p.actor_key
            WHERE p.tco_url IS NOT NULL
              AND length(trim(p.tco_url)) > 12
              AND p.is_control = FALSE
        ),
        valid_urls AS (
            SELECT url
            FROM parsed
            WHERE ts IS NOT NULL
            GROUP BY url
            HAVING COUNT(DISTINCT actor_key) >= 2
               AND COUNT(*) <= {max_url_freq}
        ),
        scoped AS (
            SELECT p.*
            FROM parsed p
            JOIN valid_urls v ON v.url = p.url
            WHERE p.ts IS NOT NULL
        ),
        pairs AS (
            SELECT
                a.actor_key AS src_actor,
                a.handle    AS src_handle,
                a.account_cat AS src_cat,
                b.actor_key AS dst_actor,
                b.handle    AS dst_handle,
                b.account_cat AS dst_cat,
                a.url,
                ABS(epoch(a.ts) - epoch(b.ts)) AS delta_sec
            FROM scoped a
            JOIN scoped b
              ON a.url = b.url
             AND a.actor_key < b.actor_key
             AND ABS(epoch(a.ts) - epoch(b.ts)) <= {window_seconds}
        )
        SELECT
            src_actor,
            src_handle,
            src_cat,
            dst_actor,
            dst_handle,
            dst_cat,
            COUNT(*) AS co_post_count,
            COUNT(DISTINCT url) AS shared_urls,
            ROUND(MEDIAN(delta_sec), 1) AS median_delta_sec
        FROM pairs
        GROUP BY 1, 2, 3, 4, 5, 6
        HAVING COUNT(*) >= {min_shared_events}
        ORDER BY co_post_count DESC;
    """
    return con.execute(query).fetchdf()


def build_url_domain_stats(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Summarize top co-shared domains and posting volume by account category."""
    query = """
        WITH parsed AS (
            SELECT
                COALESCE(NULLIF(a.account_cat, ''), 'Unknown') AS account_cat,
                p.actor_key,
                p.tco_url
            FROM posts p
            JOIN actors a ON a.actor_key = p.actor_key
        )
        SELECT
            account_cat,
            COUNT(*) AS posts,
            COUNT(DISTINCT actor_key) AS actors,
            COUNT(tco_url) AS posts_with_url,
            ROUND(100.0 * COUNT(tco_url) / NULLIF(COUNT(*), 0), 1) AS pct_with_url
        FROM parsed
        GROUP BY 1
        ORDER BY posts DESC;
    """
    return con.execute(query).fetchdf()


def detect_communities(edges_df: pd.DataFrame) -> tuple[nx.Graph, pd.DataFrame]:
    g = nx.Graph()
    for row in edges_df.itertuples(index=False):
        g.add_node(row.src_actor, handle=row.src_handle, account_cat=row.src_cat)
        g.add_node(row.dst_actor, handle=row.dst_handle, account_cat=row.dst_cat)
        g.add_edge(
            row.src_actor,
            row.dst_actor,
            weight=int(row.co_post_count),
            shared_urls=int(row.shared_urls),
            median_delta_sec=float(row.median_delta_sec),
        )

    if g.number_of_nodes() == 0:
        return g, pd.DataFrame()

    communities = list(nx.community.greedy_modularity_communities(g, weight="weight"))
    communities.sort(key=len, reverse=True)

    rows = []
    for cid, members in enumerate(communities, start=1):
        sub = g.subgraph(members)
        cats = Counter(g.nodes[n]["account_cat"] for n in members)
        top_handles = [
            g.nodes[n]["handle"]
            for n, _ in sorted(sub.degree(weight="weight"), key=lambda x: x[1], reverse=True)[:5]
        ]
        total_weight = sum(d["weight"] for _, _, d in sub.edges(data=True))
        rows.append(
            {
                "cluster_id": f"C{cid:03d}",
                "nodes": sub.number_of_nodes(),
                "edges": sub.number_of_edges(),
                "total_co_posts": total_weight,
                "density": round(nx.density(sub), 4),
                "top_category": cats.most_common(1)[0][0] if cats else "Unknown",
                "category_mix": json.dumps(dict(cats.most_common())),
                "top_handles": ", ".join(top_handles),
            }
        )
    return g, pd.DataFrame(rows)


def plot_top_clusters(g: nx.Graph, clusters_df: pd.DataFrame, out_path: Path) -> None:
    if g.number_of_nodes() == 0 or clusters_df.empty:
        return

    # Highlight up to 6 distinct, high-signal clusters (mix of largest and densest).
    featured_ids = [
        cid for cid in ["C010", "C007", "C009", "C002", "C003", "C005"]
        if cid in set(clusters_df["cluster_id"])
    ]
    if len(featured_ids) < 6:
        for cid in clusters_df["cluster_id"]:
            if cid not in featured_ids:
                featured_ids.append(cid)
            if len(featured_ids) == 6:
                break

    # Rebuild membership via greedy modularity matching detect_communities().
    communities = sorted(
        nx.community.greedy_modularity_communities(g, weight="weight"),
        key=len,
        reverse=True,
    )
    comm_map = {f"C{i:03d}": members for i, members in enumerate(communities, start=1)}
    meta_map = {r.cluster_id: r for r in clusters_df.itertuples(index=False)}

    cat_colors = {
        "RightTroll": "#2ca02c",
        "LeftTroll": "#1f77b4",
        "NonEnglish": "#ff7f0e",
        "HashtagGamer": "#d62728",
        "NewsFeed": "#9467bd",
        "Commercial": "#8c564b",
        "Fearmonger": "#17becf",
        "Unknown": "#7f7f7f",
    }

    fig, axes = plt.subplots(2, 3, figsize=(15, 9.5), dpi=180, facecolor="white")
    axes_flat = axes.flatten()

    for ax, cid in zip(axes_flat, featured_ids):
        members = comm_map.get(cid, set())
        meta = meta_map[cid]
        sub = g.subgraph(members)

        # Cap huge communities to top 40 nodes by weighted degree for clean legibility.
        if sub.number_of_nodes() > 40:
            keep = [
                n for n, _ in sorted(sub.degree(weight="weight"), key=lambda x: x[1], reverse=True)[:40]
            ]
            sub = g.subgraph(keep)
            note = " (top 40 shown)"
        else:
            note = ""

        # Use Kamada-Kawai/circular fallback for ultra-dense cliques so nodes spread cleanly.
        if meta.density >= 0.7:
            pos = nx.circular_layout(sub)
        else:
            pos = nx.spring_layout(sub, seed=42, k=0.75, iterations=60)

        colors = [cat_colors.get(sub.nodes[n]["account_cat"], "#7f7f7f") for n in sub.nodes()]
        sizes = [110 + 14 * min(sub.degree(n), 20) for n in sub.nodes()]
        edge_widths = [0.5 + min(d["weight"] / 40.0, 2.2) for _, _, d in sub.edges(data=True)]

        nx.draw_networkx_edges(
            sub, pos, ax=ax, alpha=0.22, width=edge_widths, edge_color="#555555"
        )
        nx.draw_networkx_nodes(
            sub,
            pos,
            ax=ax,
            node_color=colors,
            node_size=sizes,
            edgecolors="white",
            linewidths=0.7,
            alpha=0.92,
        )

        # Label top 3 hubs inside each cluster.
        top_hubs = [
            n for n, _ in sorted(sub.degree(weight="weight"), key=lambda x: x[1], reverse=True)[:3]
        ]
        labels = {n: sub.nodes[n]["handle"] for n in top_hubs}
        label_pos = {n: (xy[0], xy[1] + 0.08) for n, xy in pos.items()}
        nx.draw_networkx_labels(
            sub,
            label_pos,
            labels=labels,
            ax=ax,
            font_size=7.5,
            font_weight="bold",
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", alpha=0.78, edgecolor="none"),
        )

        ax.set_title(
            f"{cid} · {meta.top_category}{note}\n"
            f"{meta.nodes} nodes · {meta.edges} edges · density {meta.density:.2f} · "
            f"{int(meta.total_co_posts):,} co-posts",
            fontsize=9.5,
            fontweight="bold",
            pad=8,
        )
        ax.set_facecolor("#fafafa")
        ax.margins(0.18)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_edgecolor("#e0e0e0")

    for ax in axes_flat[len(featured_ids) :]:
        ax.axis("off")

    same_pct = 0.0
    total_edges = g.number_of_edges()
    if total_edges > 0:
        same_edges = sum(
            1 for u, v in g.edges() if g.nodes[u]["account_cat"] == g.nodes[v]["account_cat"]
        )
        same_pct = 100.0 * same_edges / total_edges

    fig.suptitle(
        "IRA Synchronized URL Co-Posting — Featured Operational Clusters",
        fontsize=14,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.5,
        0.94,
        f"{g.number_of_nodes():,} accounts · {total_edges:,} synchronized edges (300s window, ≥5 shared URLs) · "
        f"{same_pct:.1f}% within-category compartmentalization",
        ha="center",
        fontsize=10,
        color="#444444",
    )
    plt.tight_layout(rect=[0, 0, 1, 0.92])
    plt.savefig(out_path, facecolor="white")
    plt.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--window-sec", type=int, default=300, help="Co-posting window in seconds")
    parser.add_argument("--min-events", type=int, default=5, help="Min synchronized pairs per edge")
    parser.add_argument("--max-url-freq", type=int, default=50, help="Skip ultra-common URLs")
    parser.add_argument("--plot-only", action="store_true", help="Re-plot from saved CSVs without re-running SQL")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    edges_path = OUT_DIR / "co_post_edges.csv"
    clusters_path = OUT_DIR / "clusters.csv"
    plot_path = OUT_DIR / "cluster_network.png"

    if args.plot_only:
        print("[plot-only] Rebuilding cluster_network.png from saved CSVs...")
        edges_df = pd.read_csv(edges_path)
        clusters_df = pd.read_csv(clusters_path)
        g = nx.Graph()
        for row in edges_df.itertuples(index=False):
            g.add_node(row.src_actor, handle=row.src_handle, account_cat=row.src_cat)
            g.add_node(row.dst_actor, handle=row.dst_handle, account_cat=row.dst_cat)
            g.add_edge(
                row.src_actor,
                row.dst_actor,
                weight=int(row.co_post_count),
                shared_urls=int(row.shared_urls),
                median_delta_sec=float(row.median_delta_sec),
            )
        plot_top_clusters(g, clusters_df, plot_path)
        print(f"Saved {plot_path.relative_to(ROOT)}")
        return

    con = duckdb.connect(str(DB_PATH), read_only=True)

    print(f"[1/4] Computing category & URL coverage...")
    cat_stats = build_url_domain_stats(con)
    print(cat_stats.to_string(index=False))

    print(
        f"\n[2/4] Finding synchronized URL co-posts "
        f"(window={args.window_sec}s, min_events={args.min_events}, max_url_freq={args.max_url_freq})..."
    )
    edges_df = build_co_post_edges(
        con,
        window_seconds=args.window_sec,
        min_shared_events=args.min_events,
        max_url_freq=args.max_url_freq,
    )
    edges_path = OUT_DIR / "co_post_edges.csv"
    edges_df.to_csv(edges_path, index=False)
    print(f"  -> {len(edges_df):,} edges saved to {edges_path.relative_to(ROOT)}")

    print("\n[3/4] Running community detection...")
    g, clusters_df = detect_communities(edges_df)
    clusters_path = OUT_DIR / "clusters.csv"
    clusters_df.to_csv(clusters_path, index=False)

    same_cat_edges = int((edges_df["src_cat"] == edges_df["dst_cat"]).sum()) if not edges_df.empty else 0
    cross_cat_edges = int((edges_df["src_cat"] != edges_df["dst_cat"]).sum()) if not edges_df.empty else 0

    summary = {
        "parameters": {
            "window_seconds": args.window_sec,
            "min_shared_events": args.min_events,
            "max_url_freq": args.max_url_freq,
        },
        "graph": {
            "nodes": g.number_of_nodes(),
            "edges": g.number_of_edges(),
            "communities": len(clusters_df),
            "same_category_edges": same_cat_edges,
            "cross_category_edges": cross_cat_edges,
        },
        "top_clusters": clusters_df.head(10).to_dict(orient="records"),
    }
    summary_path = OUT_DIR / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n[4/4] Plotting top cluster subgraph...")
    plot_path = OUT_DIR / "cluster_network.png"
    plot_top_clusters(g, clusters_df, plot_path)

    print("\n=== Top 10 Coordinated Clusters ===")
    if not clusters_df.empty:
        print(
            clusters_df[
                ["cluster_id", "nodes", "edges", "total_co_posts", "density", "top_category", "top_handles"]
            ]
            .head(10)
            .to_string(index=False)
        )
    print(f"\nSame-category edges : {same_cat_edges:,}")
    print(f"Cross-category edges: {cross_cat_edges:,}")
    print(f"Outputs written to  : {OUT_DIR.relative_to(ROOT)}/")

    con.close()


if __name__ == "__main__":
    main()
