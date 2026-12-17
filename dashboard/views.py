import json
import re
from datetime import date
from pathlib import Path

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

DATA_FILE = Path(__file__).resolve().parent.parent / "service-usage.json"


def clean_records():
    """Normalize labels, drop exact duplicates, and quarantine conflicting rows."""
    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    records, seen = [], set()
    for item in raw:
        source_service = str(item.get("service", "")).strip()
        service = source_service.lower()
        day = item.get("date")
        if not service or not day:
            continue
        row = {**item, "service": service, "_source_service": source_service}
        signature = {key: value for key, value in row.items() if key != "_source_service"}
        key = json.dumps(signature, sort_keys=True, separators=(",", ":"))
        if key in seen:
            continue
        seen.add(key)
        row["issues"] = []
        row["excluded"] = False
        if row.get("p95_ms") is None:
            row["issues"].append("Latency missing")
        if isinstance(row.get("cost_usd"), (int, float)) and row["cost_usd"] < 0:
            row["issues"].append("Negative cost excluded")
            row["cost_usd"] = 0
        records.append(row)

    by_service_day = {}
    for row in records:
        by_service_day.setdefault((row["date"], row["service"]), []).append(row)
    for (day, service), group in by_service_day.items():
        if len(group) > 1:
            canonical = [row for row in group if row["_source_service"] == service]
            if len(canonical) == 1:
                ambiguous = [row for row in group if row is not canonical[0]]
            else:
                ambiguous = group
            for row in ambiguous:
                row["excluded"] = True
                row["issues"].append(
                    f"Conflicting {service} row for {day}; excluded from totals "
                    f"(source label: {row['_source_service']})"
                )
    for row in records:
        row.pop("_source_service")
    return records


@require_GET
def dashboard(request):
    return render(request, "dashboard.html")


@require_GET
def usage_api(request):
    records = clean_records()
    services = sorted({r["service"] for r in records})
    all_dates = sorted({r["date"] for r in records})
    start = request.GET.get("start", "")
    end = request.GET.get("end", "")
    service = request.GET.get("service", "all").strip().lower()
    search = request.GET.get("q", "").strip().lower()
    try:
        if start and re.fullmatch(r"\d{4}-\d{2}-\d{2}", start):
            date.fromisoformat(start)
        elif start:
            raise ValueError
        if end and re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
            date.fromisoformat(end)
        elif end:
            raise ValueError
    except ValueError:
        return JsonResponse({"error": "Dates must use YYYY-MM-DD."}, status=400)
    rows = [r for r in records if (not start or r["date"] >= start) and (not end or r["date"] <= end)
            and (service == "all" or r["service"] == service)
            and (not search or search in r["service"] or search in r.get("region", "").lower())]
    present_service_days = {(r["date"], r["service"]) for r in records if not r["excluded"]}
    missing = [{"date": day, "service": name} for day in all_dates for name in services
               if (day, name) not in present_service_days
               and (not start or day >= start) and (not end or day <= end)
               and (service == "all" or name == service) and (not search or search in name)]
    included_rows = [r for r in rows if not r["excluded"]]
    requests = sum(r.get("requests") or 0 for r in included_rows)
    errors = sum(r.get("errors") or 0 for r in included_rows)
    cost = sum(r.get("cost_usd") or 0 for r in included_rows)
    latencies = [r["p95_ms"] for r in included_rows if isinstance(r.get("p95_ms"), (int, float)) and r["p95_ms"] >= 0]
    daily = {}
    by_service = {}
    for row in included_rows:
        day = daily.setdefault(row["date"], {"date": row["date"], "requests": 0, "errors": 0, "cost": 0})
        day["requests"] += row.get("requests") or 0
        day["errors"] += row.get("errors") or 0
        day["cost"] += row.get("cost_usd") or 0
        agg = by_service.setdefault(row["service"], {"service": row["service"], "requests": 0, "errors": 0, "cost": 0, "latency_sum": 0, "latency_count": 0, "last_week": 0, "first_week": 0})
        agg["requests"] += row.get("requests") or 0
        agg["errors"] += row.get("errors") or 0
        agg["cost"] += row.get("cost_usd") or 0
        if isinstance(row.get("p95_ms"), (int, float)) and row["p95_ms"] >= 0:
            agg["latency_sum"] += row["p95_ms"]
            agg["latency_count"] += 1
    dates = sorted(daily)
    if len(dates) >= 14:
        first_week, last_week = set(dates[:7]), set(dates[-7:])
        for row in included_rows:
            agg = by_service[row["service"]]
            if row["date"] in first_week:
                agg["first_week"] += row.get("errors") or 0
            if row["date"] in last_week:
                agg["last_week"] += row.get("errors") or 0
    summary = []
    for item in by_service.values():
        item["error_rate"] = item["errors"] / item["requests"] if item["requests"] else 0
        latency_count = item.pop("latency_count")
        latency_sum = item.pop("latency_sum")
        item["avg_p95_ms"] = round(latency_sum / latency_count) if latency_count else None
        item["error_change_pct"] = round((item["last_week"] - item["first_week"]) / item["first_week"] * 100) if len(dates) >= 14 and item["first_week"] else None
        summary.append(item)
    summary.sort(key=lambda x: x["errors"], reverse=True)
    return JsonResponse({"services": services, "summary": summary, "daily": [daily[d] for d in dates],
        "rows": sorted(rows, key=lambda r: (r["date"], r["service"]), reverse=True),
        "totals": {"requests": requests, "errors": errors, "error_rate": errors / requests if requests else 0,
                   "cost": round(cost, 2), "avg_p95_ms": round(sum(latencies) / len(latencies)) if latencies else None,
                   "data_issues": sum(bool(r["issues"]) for r in rows) + len(missing)},
        "missing_records": missing,
        "range": {"start": dates[0] if dates else None, "end": dates[-1] if dates else None}})
