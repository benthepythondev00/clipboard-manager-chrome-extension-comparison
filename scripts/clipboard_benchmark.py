#!/usr/bin/env python3
"""Reproducible TCO, package-footprint, and buyer-scenario benchmark for Chrome clipboard managers.

Reads data/clipboard_managers_2026.json and prints:
1. 1-year, 3-year, and 5-year TCO across every paid plan.
2. Package footprint ratios (KiB) and CWS privacy posture.
3. Buyer-scenario fit rankings with explicit, auditable scoring rules.

Optional: pass --verify-live to HTTP-check every product URL in the dataset.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "clipboard_managers_2026.json"


def load_dataset(path: Path = DATA_PATH) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def compute_tco_rows(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in products:
        plans = p["plans"]
        monthly = plans.get("monthly_usd")
        yearly = plans.get("yearly_usd")
        lifetime = plans.get("lifetime_usd")

        def cost_over_years(years: int) -> tuple[str, float | None]:
            candidates: list[tuple[float, str]] = []
            if lifetime is not None:
                candidates.append((float(lifetime), "One-time"))
            if yearly is not None:
                candidates.append((round(float(yearly) * years, 2), "Yearly"))
            if monthly is not None:
                candidates.append((round(float(monthly) * 12 * years, 2), "Monthly"))
            if not candidates:
                return ("In-extension pricing", None)
            best_cost, label = min(candidates, key=lambda x: x[0])
            return (label, best_cost)

        _, y1 = cost_over_years(1)
        _, y3 = cost_over_years(3)
        best_label, y5 = cost_over_years(5)
        rows.append(
            {
                "id": p["id"],
                "name": p["name"],
                "best_plan": best_label,
                "y1_usd": y1,
                "y3_usd": y3,
                "y5_usd": y5,
                "package_kib": p["package_kib"],
                "zero_data_collection": p["zero_data_collection"],
                "no_all_urls": not p["requires_all_urls_for_inline"],
            }
        )
    return rows


def score_scenarios(products: list[dict[str, Any]]) -> dict[str, list[tuple[str, int]]]:
    """Transparent integer rubric for six concrete buyer workflows."""
    scenarios: dict[str, list[tuple[str, int]]] = {}

    def rank(fn) -> list[tuple[str, int]]:
        scored = [(p["name"], int(fn(p))) for p in products]
        return sorted(scored, key=lambda x: (-x[1], x[0]))

    # 1. Privacy-first local clipboard + snippets without <all_urls> page injection
    scenarios["minimal_permissions_local_only"] = rank(
        lambda p: (
            (35 if p["zero_data_collection"] else 0)
            + (35 if not p["requires_all_urls_for_inline"] else 0)
            + (15 if p["package_kib"] <= 500 and p["id"] != "chromeos-builtin" else 0)
            + (15 if (p["free_snippet_limit"] is None or p["free_snippet_limit"] > 0) else 0)
            + (10 if "ChromeOS only" not in p["platforms"] else 0)
        )
    )

    # 2. Unlimited free local clipboard history on Chrome (no paid upgrade)
    scenarios["unlimited_free_local_history"] = rank(
        lambda p: (
            (40 if p["free_clip_limit"] is None else 0)
            + (20 if p["cws_rating"] and p["cws_rating"] >= 4.4 else 0)
            + (20 if p["zero_data_collection"] else 0)
            + (10 if p["cws_featured"] else 0)
            + (10 if p["free_snippet_limit"] is None else 0)
        )
    )

    # 3. Cross-device E2E cloud sync + mobile apps (desktop to phone)
    scenarios["cross_device_sync_and_mobile"] = rank(
        lambda p: (
            (40 if p["cloud_sync_paid"] else 0)
            + (35 if p["mobile_apps_paid"] else 0)
            + (15 if p["plans"].get("yearly_usd") is not None and p["plans"]["yearly_usd"] <= 20 else 0)
            + (10 if p["cws_rating"] and p["cws_rating"] >= 4.4 else 0)
        )
    )

    # 4. Structured canned-response snippet library with nested folders & right-click insert
    scenarios["canned_response_snippet_library"] = rank(
        lambda p: (
            (35 if p["nested_folders_free"] else 0)
            + (25 if p["free_snippet_limit"] is None else 0)
            + (20 if p["zero_data_collection"] else 0)
            + (20 if p["cws_rating"] and p["cws_rating"] >= 4.4 else 0)
        )
    )

    # 5. All-in-one Mac + Chrome text expander, Markdown notes, and AI prompts (one-time fee)
    scenarios["mac_plus_chrome_all_in_one"] = rank(
        lambda p: (
            (40 if "macOS app" in p["platforms"] else 0)
            + (25 if p["inline_expansion"] else 0)
            + (20 if p["plans"].get("lifetime_usd") is not None and p["plans"]["lifetime_usd"] <= 25 else 0)
            + (15 if p["nested_folders_free"] else 0)
        )
    )

    # 6. Zero-install quick 5-item clipboard on a Chromebook
    scenarios["chromebook_zero_install"] = rank(
        lambda p: (
            (60 if p["id"] == "chromeos-builtin" else 0)
            + (20 if p["zero_data_collection"] else 0)
            + (20 if p["package_kib"] == 0 else 0)
        )
    )

    return scenarios


def verify_live_urls(products: list[dict[str, Any]]) -> list[tuple[str, str, int | str]]:
    results: list[tuple[str, str, int | str]] = []
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/126.0.0.0"}
    seen: set[str] = set()
    for p in products:
        for field in ("cws_url", "pricing_url"):
            url = p.get(field)
            if not url or url in seen:
                continue
            seen.add(url)
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=15) as resp:
                    results.append((p["name"], url, resp.status))
            except Exception as exc:
                results.append((p["name"], url, f"ERR: {exc}"))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chrome clipboard manager benchmark")
    parser.add_argument("--verify-live", action="store_true", help="Check live HTTP status of all URLs")
    parser.add_argument("--json", action="store_true", help="Output JSON summary")
    args = parser.parse_args(argv)

    data = load_dataset()
    products = data["products"]
    tco_rows = compute_tco_rows(products)
    scenarios = score_scenarios(products)

    if args.json:
        out: dict[str, Any] = {"tco": tco_rows, "scenarios": scenarios}
        if args.verify_live:
            out["live_checks"] = verify_live_urls(products)
        print(json.dumps(out, indent=2))
        return 0

    print(f"# {data['metadata']['title']} (Verified {data['metadata']['verified_date']})\n")
    print("## Lowest-Cost Paid Path (1-Year / 3-Year / 5-Year TCO) & Package Size")
    print(f"{'Product':<28} {'Best Plan':<20} {'1-Yr':>8} {'3-Yr':>8} {'5-Yr':>8} {'Size (KiB)':>11} {'Zero-Data':>10}")
    print("-" * 100)
    for r in tco_rows:
        y1 = f"${r['y1_usd']:.2f}" if r["y1_usd"] is not None else "In-app"
        y3 = f"${r['y3_usd']:.2f}" if r["y3_usd"] is not None else "In-app"
        y5 = f"${r['y5_usd']:.2f}" if r["y5_usd"] is not None else "In-app"
        zd = "Yes" if r["zero_data_collection"] else "No"
        print(f"{r['name']:<28} {r['best_plan']:<20} {y1:>8} {y3:>8} {y5:>8} {r['package_kib']:>11} {zd:>10}")

    print("\n## Buyer-Scenario Top Matches")
    for scenario, ranking in scenarios.items():
        top_name, top_score = ranking[0]
        runner_name, runner_score = ranking[1]
        print(f"- {scenario}: #1 {top_name} ({top_score}) | #2 {runner_name} ({runner_score})")

    if args.verify_live:
        print("\n## Live URL Checks")
        bad = 0
        for name, url, status in verify_live_urls(products):
            print(f"- [{status}] {name}: {url}")
            if status != 200:
                bad += 1
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
