#!/usr/bin/env python3
"""Shared route detection and evidence coverage helpers for xhs need mining."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

ROUTE_ORDER = ["求助", "替代", "吐槽", "交易"]
ROUTE_KEYWORDS = {
    "求助": [
        "需要",
        "想要",
        "求",
        "有没有",
        "同求",
        "蹲一个",
        "能不能",
        "谁能帮",
        "想试试",
        "求推荐",
        "求代做",
    ],
    "替代": [
        "替代",
        "现成",
        "工具",
        "软件",
        "模板",
        "插件",
        "wps",
        "excel",
        "飞书",
        "notion",
        "coze",
        "扣子",
        "chatgpt",
        "claude",
        "扫描王",
        "扫描全能王",
        "白描",
        "外包",
    ],
    "吐槽": [
        "太贵",
        "扣费",
        "自动续费",
        "识别错",
        "识别不准",
        "麻烦",
        "复杂",
        "折腾",
        "风控",
        "封号",
        "部署",
        "门槛",
        "不会配置",
        "失败",
        "无效",
        "广告太多",
        "卡顿",
        "卡住",
        "崩溃",
    ],
    "交易": [
        "会员",
        "日卡",
        "代开",
        "代做",
        "报价",
        "回本",
        "值不值",
        "多少钱",
        "收费",
        "付费",
        "拼会员",
    ],
}
MODE_EVIDENCE_TARGETS = {
    "smoke": {
        "lead_min": 1,
        "note_min": 1,
        "comment_min": 2,
        "solution_min": 1,
        "route_distinct_min": 2,
        "risk_trade_min": 1,
    },
    "full": {
        "lead_min": 2,
        "note_min": 2,
        "comment_min": 6,
        "solution_min": 2,
        "route_distinct_min": 3,
        "risk_trade_min": 1,
    },
    "overnight": {
        "lead_min": 2,
        "note_min": 2,
        "comment_min": 8,
        "solution_min": 3,
        "route_distinct_min": 3,
        "risk_trade_min": 2,
    },
    "review": {
        "lead_min": 4,
        "note_min": 4,
        "comment_min": 10,
        "solution_min": 3,
        "route_distinct_min": 3,
        "risk_trade_min": 3,
    },
}
_NOTE_ID_PATTERNS = [
    re.compile(r"(?:note_id|feed_id|noteId)\s*[=:]\s*([0-9a-z]{16,40})", re.I),
    re.compile(r"/explore/([0-9a-z]{16,40})", re.I),
    re.compile(r"\b([0-9a-z]{16,40})\b", re.I),
]


def ensure_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]



def text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else default
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        items = [text(item, "") for item in value]
        items = [item for item in items if item]
        return " / ".join(items) if items else default
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            rendered = text(item, "")
            if rendered:
                parts.append(f"{key}: {rendered}")
        return " / ".join(parts) if parts else default
    return str(value)



def sort_routes(routes: set[str] | list[str]) -> list[str]:
    uniq = {route for route in routes if route in ROUTE_ORDER}
    return [route for route in ROUTE_ORDER if route in uniq]



def build_text_blob(item: dict[str, Any]) -> str:
    parts = [
        text(item.get("need_summary"), ""),
        text(item.get("content_quote"), ""),
        text(item.get("comment_resonance"), ""),
        text(item.get("price_signal"), ""),
        text(item.get("negative_signal"), ""),
        text(item.get("solution_signal"), ""),
        text(item.get("raw_supply_signal"), ""),
        text(item.get("existing_solutions"), ""),
        text(item.get("solution_gaps"), ""),
        text(item.get("evidence_notes"), ""),
        text(item.get("evidence_comments"), ""),
        text(item.get("evidence_gaps"), ""),
        text(item.get("counter_evidence"), ""),
        text(item.get("why_not_build"), ""),
    ]
    return " ".join(part for part in parts if part).lower()



def detect_routes_from_blob(blob: str) -> set[str]:
    lowered = (blob or "").lower()
    routes: set[str] = set()
    for route in ROUTE_ORDER:
        if any(keyword in lowered for keyword in ROUTE_KEYWORDS[route]):
            routes.add(route)
    return routes



def detect_routes(item: dict[str, Any]) -> set[str]:
    blob = build_text_blob(item)
    routes: set[str] = set(route for route in ensure_list(item.get("_route_hits")) if route in ROUTE_ORDER)
    if ensure_list(item.get("need_signal")) or any(keyword in blob for keyword in ROUTE_KEYWORDS["求助"]):
        routes.add("求助")
    if (
        ensure_list(item.get("solution_signal"))
        or ensure_list(item.get("raw_supply_signal"))
        or any(keyword in blob for keyword in ROUTE_KEYWORDS["替代"])
    ):
        routes.add("替代")
    if ensure_list(item.get("negative_signal")) or any(keyword in blob for keyword in ROUTE_KEYWORDS["吐槽"]):
        routes.add("吐槽")
    if ensure_list(item.get("price_signal")) or any(keyword in blob for keyword in ROUTE_KEYWORDS["交易"]):
        routes.add("交易")
    return routes



def annotate_lead_route_hits(lead: dict[str, Any]) -> dict[str, Any]:
    updated = dict(lead)
    direct_hits = sort_routes(detect_routes(updated))
    updated["_route_hits"] = direct_hits
    updated["_route_hit_count"] = len(direct_hits)
    if "_route_backfilled" in updated:
        updated["_route_backfilled"] = sort_routes(set(ensure_list(updated.get("_route_backfilled"))))
    return updated



def extract_note_id(value: Any) -> str:
    candidates: list[str] = []
    if isinstance(value, dict):
        for key in ["note_id", "feed_id", "id", "_feed_id", "noteId"]:
            candidate = text(value.get(key), "")
            if candidate:
                return candidate
        for key in ["url", "shareUrl", "share_url", "content_quote", "title"]:
            candidate = text(value.get(key), "")
            if candidate:
                candidates.append(candidate)
    else:
        candidate = text(value, "")
        if candidate:
            candidates.append(candidate)

    for candidate in candidates:
        for pattern in _NOTE_ID_PATTERNS:
            match = pattern.search(candidate)
            if match:
                return match.group(1)
    return ""



def iter_cluster_evidence_entries(cluster: dict[str, Any]) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for item in ensure_list(cluster.get("evidence_notes")):
        if isinstance(item, dict):
            payload = " ".join(
                part
                for part in [
                    text(item.get("title"), ""),
                    text(item.get("content_quote"), ""),
                    text(item.get("author"), ""),
                    text(item.get("url"), ""),
                ]
                if part
            )
        else:
            payload = text(item, "")
        if payload:
            entries.append({"source": "evidence_note", "text": payload, "note_id": extract_note_id(item)})

    for field in ["evidence_comments", "existing_solutions", "solution_gaps", "evidence_gaps", "counter_evidence"]:
        for item in ensure_list(cluster.get(field)):
            payload = text(item, "")
            if payload:
                entries.append({"source": field, "text": payload, "note_id": extract_note_id(item)})

    why_not_build = text(cluster.get("why_not_build"), "")
    if why_not_build:
        entries.append({"source": "why_not_build", "text": why_not_build, "note_id": extract_note_id(why_not_build)})
    return entries



def merge_cluster_route_backfill(cluster: dict[str, Any], related_leads: list[dict[str, Any]]) -> dict[str, Any]:
    note_to_leads: dict[str, list[dict[str, Any]]] = {}
    for lead in related_leads:
        lead.setdefault("_route_hits", sort_routes(detect_routes(lead)))
        lead["_route_hit_count"] = len(ensure_list(lead.get("_route_hits")))
        note_id = extract_note_id(lead)
        if note_id:
            note_to_leads.setdefault(note_id, []).append(lead)

    supplement_route_counter: Counter[str] = Counter({route: 0 for route in ROUTE_ORDER})
    supplement_examples: dict[str, list[str]] = {route: [] for route in ROUTE_ORDER}
    matched_entries = 0
    unmatched_entries = 0

    for entry in iter_cluster_evidence_entries(cluster):
        entry_routes = sort_routes(detect_routes_from_blob(entry.get("text", "")))
        if not entry_routes:
            continue
        note_id = entry.get("note_id", "")
        matched = False
        if note_id and note_id in note_to_leads:
            matched = True
            matched_entries += 1
            for lead in note_to_leads[note_id]:
                current = set(ensure_list(lead.get("_route_hits")))
                missing = [route for route in entry_routes if route not in current]
                if not missing:
                    continue
                lead["_route_backfilled"] = sort_routes(set(ensure_list(lead.get("_route_backfilled"))) | set(missing))
                lead["_route_hits"] = sort_routes(current | set(entry_routes))
                lead["_route_hit_count"] = len(ensure_list(lead.get("_route_hits")))
        if not matched:
            unmatched_entries += 1
            snippet = entry.get("text", "")[:120]
            for route in entry_routes:
                supplement_route_counter[route] += 1
                if snippet and snippet not in supplement_examples[route] and len(supplement_examples[route]) < 3:
                    supplement_examples[route].append(snippet)

    lead_route_counter: Counter[str] = Counter({route: 0 for route in ROUTE_ORDER})
    for lead in related_leads:
        for route in sort_routes(set(ensure_list(lead.get("_route_hits"))) | detect_routes(lead)):
            lead_route_counter[route] += 1

    combined_route_counter: Counter[str] = Counter({route: 0 for route in ROUTE_ORDER})
    for route in ROUTE_ORDER:
        combined_route_counter[route] = lead_route_counter.get(route, 0) + supplement_route_counter.get(route, 0)

    return {
        "lead_route_coverage": {route: lead_route_counter.get(route, 0) for route in ROUTE_ORDER},
        "supplement_route_coverage": {route: supplement_route_counter.get(route, 0) for route in ROUTE_ORDER},
        "route_coverage": {route: combined_route_counter.get(route, 0) for route in ROUTE_ORDER},
        "route_backfill_meta": {
            "matched_entries": matched_entries,
            "unmatched_entries": unmatched_entries,
            "supplement_examples": {route: examples for route, examples in supplement_examples.items() if examples},
        },
    }



def get_mode_targets(mode: str) -> dict[str, int]:
    normalized = (mode or "").strip().lower()
    return dict(MODE_EVIDENCE_TARGETS.get(normalized, MODE_EVIDENCE_TARGETS["full"]))



def build_cluster_evidence_counts(cluster: dict[str, Any], related_leads: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    targets = get_mode_targets(mode)
    route_coverage = cluster.get("route_coverage") if isinstance(cluster.get("route_coverage"), dict) else {}
    lead_route_coverage = cluster.get("lead_route_coverage") if isinstance(cluster.get("lead_route_coverage"), dict) else {}
    supplement_route_coverage = cluster.get("supplement_route_coverage") if isinstance(cluster.get("supplement_route_coverage"), dict) else {}

    note_count = len(ensure_list(cluster.get("evidence_notes")))
    comment_count = len(ensure_list(cluster.get("evidence_comments")))
    solution_count = len(ensure_list(cluster.get("existing_solutions")))
    support_seed_keywords = {
        text(item, "")
        for item in ensure_list(cluster.get("support_seed_keywords"))
        if text(item, "")
    }
    if not support_seed_keywords:
        for lead in related_leads:
            seed = text(lead.get("_seed_keyword") or lead.get("seed_keyword"), "")
            if seed:
                support_seed_keywords.add(seed)

    combined_route_coverage = {route: int(route_coverage.get(route, 0) or 0) for route in ROUTE_ORDER}
    lead_route_coverage = {route: int(lead_route_coverage.get(route, 0) or 0) for route in ROUTE_ORDER}
    supplement_route_coverage = {route: int(supplement_route_coverage.get(route, 0) or 0) for route in ROUTE_ORDER}
    route_distinct_count = sum(1 for route in ROUTE_ORDER if combined_route_coverage.get(route, 0) > 0)
    risk_trade_count = combined_route_coverage.get("交易", 0) + combined_route_coverage.get("吐槽", 0)

    shortfalls: list[str] = []
    lead_count = len(related_leads)
    if lead_count < targets["lead_min"]:
        shortfalls.append(f"支撑线索偏少（{lead_count} < {targets['lead_min']}）")
    if note_count < targets["note_min"]:
        shortfalls.append(f"详情/证据帖偏少（{note_count} < {targets['note_min']}）")
    if comment_count < targets["comment_min"]:
        shortfalls.append(f"评论证据偏少（{comment_count} < {targets['comment_min']}）")
    if solution_count < targets["solution_min"]:
        shortfalls.append(f"替代方案偏少（{solution_count} < {targets['solution_min']}）")
    if route_distinct_count < targets["route_distinct_min"]:
        shortfalls.append(f"固定路由覆盖偏窄（{route_distinct_count} < {targets['route_distinct_min']}）")
    if risk_trade_count < targets["risk_trade_min"]:
        shortfalls.append(f"交易/吐槽证据偏少（{risk_trade_count} < {targets['risk_trade_min']}）")

    required_checks = 6
    met_checks = required_checks - len(shortfalls)
    coverage_ratio = round(max(met_checks, 0) / required_checks, 4)
    if not shortfalls:
        status = "达标"
    elif len(shortfalls) <= 2:
        status = "偏薄"
    else:
        status = "不足"

    return {
        "mode": (mode or "full").strip() or "full",
        "targets": targets,
        "lead_count": lead_count,
        "note_count": note_count,
        "comment_count": comment_count,
        "solution_count": solution_count,
        "seed_count": len(support_seed_keywords),
        "route_distinct_count": route_distinct_count,
        "risk_trade_count": risk_trade_count,
        "lead_route_coverage": lead_route_coverage,
        "supplement_route_coverage": supplement_route_coverage,
        "route_coverage": combined_route_coverage,
        "coverage_ratio": coverage_ratio,
        "status": status,
        "shortfalls": shortfalls,
    }



def summarize_quantity_status(clusters: list[dict[str, Any]]) -> dict[str, Any]:
    status_counter: Counter[str] = Counter()
    total_notes = 0
    total_comments = 0
    total_solutions = 0
    total_support_leads = 0
    total_route_counter: Counter[str] = Counter({route: 0 for route in ROUTE_ORDER})
    total_lead_route_counter: Counter[str] = Counter({route: 0 for route in ROUTE_ORDER})
    total_supplement_route_counter: Counter[str] = Counter({route: 0 for route in ROUTE_ORDER})

    for cluster in clusters:
        evidence_counts = cluster.get("evidence_counts") if isinstance(cluster.get("evidence_counts"), dict) else {}
        status = text(evidence_counts.get("status"), "")
        if status:
            status_counter[status] += 1
        total_notes += int(evidence_counts.get("note_count", 0) or 0)
        total_comments += int(evidence_counts.get("comment_count", 0) or 0)
        total_solutions += int(evidence_counts.get("solution_count", 0) or 0)
        total_support_leads += int(evidence_counts.get("lead_count", 0) or 0)
        route_coverage = evidence_counts.get("route_coverage") if isinstance(evidence_counts.get("route_coverage"), dict) else {}
        lead_route_coverage = evidence_counts.get("lead_route_coverage") if isinstance(evidence_counts.get("lead_route_coverage"), dict) else {}
        supplement_route_coverage = evidence_counts.get("supplement_route_coverage") if isinstance(evidence_counts.get("supplement_route_coverage"), dict) else {}
        for route in ROUTE_ORDER:
            total_route_counter[route] += int(route_coverage.get(route, 0) or 0)
            total_lead_route_counter[route] += int(lead_route_coverage.get(route, 0) or 0)
            total_supplement_route_counter[route] += int(supplement_route_coverage.get(route, 0) or 0)

    return {
        "status_counter": dict(status_counter),
        "totals": {
            "support_leads": total_support_leads,
            "notes": total_notes,
            "comments": total_comments,
            "solutions": total_solutions,
            "route_coverage": {route: total_route_counter.get(route, 0) for route in ROUTE_ORDER},
            "lead_route_coverage": {route: total_lead_route_counter.get(route, 0) for route in ROUTE_ORDER},
            "supplement_route_coverage": {route: total_supplement_route_counter.get(route, 0) for route in ROUTE_ORDER},
        },
    }
