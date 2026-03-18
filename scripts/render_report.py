#!/usr/bin/env python3
"""Render xhs need mining JSON into markdown + normalized JSON files."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from cluster_enrichment import completion_status as cluster_completion_status, enrich_cluster
from evidence_signals import (
    ROUTE_ORDER,
    annotate_lead_route_hits,
    build_cluster_evidence_counts,
    detect_routes as detect_evidence_routes,
    merge_cluster_route_backfill,
    summarize_quantity_status,
)
from interaction_intent import annotate_lead_interaction, enrich_cluster_with_interaction

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output" / "reports"
SOFT_GATE_BONUS = {
    "通过": 0.35,
    "有条件通过": 0.05,
    "待补关键证据": -0.35,
    "放弃": -2.0,
}
SOFT_GATE_RANK = {
    "通过": 3,
    "有条件通过": 2,
    "待补关键证据": 1,
    "放弃": 0,
}
EVIDENCE_RANK = {
    "充分": 3,
    "待验证": 2,
    "蓝海假设": 1,
    "放弃": 0,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render XHS mining report files")
    parser.add_argument("--input", required=True, help="Path to normalized JSON input")
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory to write report/json outputs",
    )
    return parser.parse_args()



def now_shanghai() -> datetime:
    if ZoneInfo is not None:
        return datetime.now(ZoneInfo("Asia/Shanghai"))
    return datetime.now()



def unique_stamp(output_dir: Path, stem_names: list[str], generated_at: datetime) -> str:
    base_stamp = generated_at.strftime("%Y%m%d-%H%M%S")
    stamp = base_stamp
    counter = 1
    while any((output_dir / f"{stem}-{stamp}{suffix}").exists() for stem, suffix in stem_names):
        stamp = f"{base_stamp}-{counter:02d}"
        counter += 1
    return stamp



def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("input JSON must be an object")
    return data



def ensure_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]



def text(value: Any, default: str = "-") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else default
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        items = [text(item, "").strip() for item in value]
        items = [item for item in items if item]
        return " / ".join(items) if items else default
    if isinstance(value, dict):
        pairs = []
        for key, item in value.items():
            rendered = text(item, "").strip()
            if rendered:
                pairs.append(f"{key}: {rendered}")
        return " / ".join(pairs) if pairs else default
    return str(value)



def has_meaningful_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        stripped = value.strip()
        return bool(stripped and stripped not in {"-", "不明确", "暂不明确", "无"})
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, list):
        return any(has_meaningful_value(item) for item in value)
    if isinstance(value, dict):
        return any(has_meaningful_value(item) for item in value.values())
    return True



def score_value(item: dict[str, Any], keys: list[str]) -> float:
    for key in keys:
        value = item.get(key)
        if isinstance(value, (int, float)):
            return float(value)
    return 0.0



def sort_items(items: list[dict[str, Any]], key_names: list[str]) -> list[dict[str, Any]]:
    def score(item: dict[str, Any]) -> tuple[float, float]:
        for key in key_names:
            value = item.get(key)
            if isinstance(value, (int, float)):
                return float(value), float(item.get("resonance_score", 0) or 0)
        return float(item.get("resonance_score", 0) or 0), 0.0

    return sorted(items, key=score, reverse=True)



def bullet_lines(values: list[Any], fallback: str = "- 无") -> list[str]:
    cleaned = [text(value, "").strip() for value in values]
    cleaned = [value for value in cleaned if value]
    if not cleaned:
        return [fallback]
    return [f"- {value}" for value in cleaned]



def lead_url(lead: dict[str, Any]) -> str:
    url = text(lead.get("url"), "")
    if url != "":
        return url
    note_id = text(lead.get("note_id"), "") or text(lead.get("_feed_id"), "")
    if note_id:
        return f"https://www.xiaohongshu.com/explore/{note_id}"
    return "-"



def lead_source_id(lead: dict[str, Any]) -> str:
    return text(lead.get("note_id"), "") or text(lead.get("_feed_id"), "-")



def format_publish_time(value: Any) -> str:
    if isinstance(value, (int, float)):
        try:
            ts = float(value)
            if ts > 1e12:
                ts /= 1000.0
            dt = datetime.fromtimestamp(ts)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return text(value)
    return text(value)



def get_nested(item: dict[str, Any], key: str) -> Any:
    if key in item:
        return item.get(key)
    nested = item.get("user_profile") if isinstance(item.get("user_profile"), dict) else {}
    if key in nested:
        return nested.get(key)
    nested = item.get("market") if isinstance(item.get("market"), dict) else {}
    if key in nested:
        return nested.get(key)
    nested = item.get("feasibility") if isinstance(item.get("feasibility"), dict) else {}
    if key in nested:
        return nested.get(key)
    return None



def subscore_line(cluster: dict[str, Any]) -> str:
    parts: list[str] = []
    mapping = [
        ("demand_score", "需求"),
        ("pain_score", "痛点"),
        ("pay_score", "付费"),
        ("build_fit_score", "匹配"),
        ("competition_risk_score", "竞争风险"),
    ]
    for key, label in mapping:
        value = cluster.get(key)
        if isinstance(value, (int, float)):
            parts.append(f"{label} {value}")
    return " / ".join(parts) if parts else "-"



def score_summary_line(cluster: dict[str, Any]) -> str:
    interaction_score = cluster.get("interaction_opportunity_score")
    priority_score = cluster.get("priority_score")
    original_score = cluster.get("opportunity_score")
    parts: list[str] = []
    if isinstance(interaction_score, (int, float)):
        parts.append(f"互动校正机会分 {interaction_score}")
    if isinstance(priority_score, (int, float)):
        parts.append(f"排序优先级分 {priority_score}")
    if isinstance(original_score, (int, float)):
        parts.append(f"原始机会分 {original_score}")
    return " / ".join(parts) if parts else "-"



def detect_routes(item: dict[str, Any]) -> set[str]:
    return detect_evidence_routes(item)



def soft_gate_status(cluster: dict[str, Any]) -> dict[str, Any]:
    evidence_counts = cluster.get("evidence_counts") if isinstance(cluster.get("evidence_counts"), dict) else {}
    quantity_status = text(evidence_counts.get("status"), "")
    quantity_ok = quantity_status in {"达标", "偏薄"}

    buckets = [
        (
            "立项口径",
            has_meaningful_value(cluster.get("project_decision"))
            or has_meaningful_value(cluster.get("next_step"))
            or has_meaningful_value(cluster.get("validation_plan")),
        ),
        (
            "付费画像",
            has_meaningful_value(get_nested(cluster, "payer_role"))
            or has_meaningful_value(get_nested(cluster, "acceptable_price_band"))
            or has_meaningful_value(get_nested(cluster, "market_type"))
            or has_meaningful_value(get_nested(cluster, "economic_leverage")),
        ),
        (
            "供给判断",
            has_meaningful_value(cluster.get("opportunity_type"))
            or has_meaningful_value(cluster.get("supply_state"))
            or has_meaningful_value(cluster.get("efficiency_wedge"))
            or has_meaningful_value(cluster.get("why_now_product")),
        ),
        (
            "风险反证",
            has_meaningful_value(cluster.get("counter_evidence"))
            or has_meaningful_value(cluster.get("why_not_build"))
            or has_meaningful_value(cluster.get("kill_criteria")),
        ),
        (
            "证据支撑",
            quantity_ok
            or has_meaningful_value(cluster.get("evidence_comments"))
            or has_meaningful_value(cluster.get("existing_solutions"))
            or has_meaningful_value(cluster.get("solution_gaps")),
        ),
    ]

    passed_buckets = [label for label, passed in buckets if passed]
    missing_buckets = [label for label, passed in buckets if not passed]
    if quantity_status == "不足" and "证据支撑" not in missing_buckets:
        missing_buckets.append("证据支撑")
    evidence_level = text(cluster.get("evidence_level"), "")
    project_decision = text(cluster.get("project_decision"), "")

    if evidence_level == "放弃" or project_decision == "放弃":
        status = "放弃"
    elif len(passed_buckets) >= 4 and quantity_status != "不足":
        status = "通过"
    elif len(passed_buckets) >= 2 or (evidence_level == "充分" and len(passed_buckets) >= 1):
        status = "有条件通过"
    else:
        status = "待补关键证据"

    base_score = score_value(cluster, ["interaction_opportunity_score", "priority_score", "opportunity_score"])
    adjusted_score = base_score + SOFT_GATE_BONUS.get(status, 0.0)

    return {
        "status": status,
        "passed_buckets": passed_buckets,
        "missing_buckets": missing_buckets,
        "adjusted_score": adjusted_score,
        "base_score": base_score,
    }



QUANTITY_RANK = {"达标": 2, "偏薄": 1, "不足": 0}


def sort_clusters(clusters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def key(item: dict[str, Any]) -> tuple[float, float, int, int, float, float, float]:
        gate = soft_gate_status(item)
        evidence_level = text(item.get("evidence_level"), "")
        completion = item.get("_field_completion") if isinstance(item.get("_field_completion"), dict) else cluster_completion_status(item)
        evidence_counts = item.get("evidence_counts") if isinstance(item.get("evidence_counts"), dict) else {}
        quantity_status = text(evidence_counts.get("status"), "")
        coverage_ratio = float(evidence_counts.get("coverage_ratio", 0) or 0)
        return (
            gate["adjusted_score"],
            coverage_ratio,
            float(completion.get("ratio", 0) or 0),
            QUANTITY_RANK.get(quantity_status, 0),
            SOFT_GATE_RANK.get(gate["status"], 0),
            EVIDENCE_RANK.get(evidence_level, 0),
            score_value(item, ["pay_score", "demand_score"]) - score_value(item, ["competition_risk_score", "competition_score"]),
        )

    return sorted(clusters, key=key, reverse=True)



def enrich_clusters_with_context(clusters: list[dict[str, Any]], leads: list[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    cluster_lead_map: dict[str, list[dict[str, Any]]] = {}
    for lead in leads:
        cluster_name = text(lead.get("_cluster") or lead.get("cluster_hint"), "")
        if not cluster_name:
            continue
        cluster_lead_map.setdefault(cluster_name, []).append(lead)

    enriched_clusters: list[dict[str, Any]] = []
    for cluster in clusters:
        cluster_name = text(cluster.get("cluster_name"), "")
        related_leads = cluster_lead_map.get(cluster_name, [])
        support_seed_keywords: list[str] = []
        for lead in related_leads:
            seed = text(lead.get("_seed_keyword") or lead.get("seed_keyword"), "")
            if seed and seed not in support_seed_keywords:
                support_seed_keywords.append(seed)
        route_meta = merge_cluster_route_backfill(cluster, related_leads)
        enriched = enrich_cluster(
            {**cluster, **route_meta},
            route_coverage=route_meta["route_coverage"],
            support_lead_count=len(related_leads),
            support_seed_keywords=support_seed_keywords,
        )
        enriched = enrich_cluster_with_interaction(enriched, related_leads)
        enriched.update(route_meta)
        enriched["evidence_counts"] = build_cluster_evidence_counts(enriched, related_leads, mode)
        enriched_clusters.append(enriched)
    return enriched_clusters



def prepare_data(data: dict[str, Any]) -> dict[str, Any]:
    prepared = dict(data)
    run_meta = data.get("run_meta") if isinstance(data.get("run_meta"), dict) else {}
    mode = text(run_meta.get("mode"), "full")
    leads = [annotate_lead_route_hits(annotate_lead_interaction(item)) for item in ensure_list(data.get("leads")) if isinstance(item, dict)]
    clusters = [item for item in ensure_list(data.get("clusters")) if isinstance(item, dict)]
    prepared["leads"] = leads
    prepared["clusters"] = sort_clusters(enrich_clusters_with_context(clusters, leads, mode))
    return prepared



def format_counter(counter: Counter[str], total: int, *, allow_empty: str = "- 无") -> list[str]:
    if not counter:
        return [allow_empty]
    lines: list[str] = []
    for key, count in counter.most_common():
        if total > 0:
            lines.append(f"- {key}: {count} ({count / total:.0%})")
        else:
            lines.append(f"- {key}: {count}")
    return lines



def completion_line(cluster: dict[str, Any]) -> str:
    completion = cluster.get("_field_completion") if isinstance(cluster.get("_field_completion"), dict) else cluster_completion_status(cluster)
    filled = int(completion.get("filled", 0) or 0)
    total = int(completion.get("total", 0) or 0)
    ratio = float(completion.get("ratio", 0) or 0)
    return f"{filled}/{total} ({ratio:.0%})"



def missing_fields_line(cluster: dict[str, Any]) -> str:
    completion = cluster.get("_field_completion") if isinstance(cluster.get("_field_completion"), dict) else cluster_completion_status(cluster)
    missing = ensure_list(completion.get("missing_fields"))
    return text(missing) if missing else "-"



def inferred_fields_line(cluster: dict[str, Any]) -> str:
    inferred = ensure_list(cluster.get("_inferred_fields"))
    return text(inferred) if inferred else "-"



def named_count_line(items: Any) -> str:
    rows = [item for item in ensure_list(items) if isinstance(item, dict)]
    parts: list[str] = []
    for row in rows:
        name = text(row.get("name"), "")
        count = text(row.get("count"), "")
        if name and count:
            parts.append(f"{name} {count}")
    return " / ".join(parts) if parts else "-"



def route_coverage_line(value: Any) -> str:
    coverage = value if isinstance(value, dict) else {}
    parts = [f"{route} {int(coverage.get(route, 0) or 0)}" for route in ROUTE_ORDER]
    return " / ".join(parts) if parts else "-"



def evidence_counts_summary_line(cluster: dict[str, Any]) -> str:
    evidence_counts = cluster.get("evidence_counts") if isinstance(cluster.get("evidence_counts"), dict) else {}
    status = text(evidence_counts.get("status"), "-")
    coverage_ratio = float(evidence_counts.get("coverage_ratio", 0) or 0)
    lead_count = int(evidence_counts.get("lead_count", 0) or 0)
    note_count = int(evidence_counts.get("note_count", 0) or 0)
    comment_count = int(evidence_counts.get("comment_count", 0) or 0)
    solution_count = int(evidence_counts.get("solution_count", 0) or 0)
    route_distinct = int(evidence_counts.get("route_distinct_count", 0) or 0)
    return (
        f"{status} / 覆盖 {coverage_ratio:.0%} / 线索 {lead_count} / 证据帖 {note_count} / 评论 {comment_count} / "
        f"替代方案 {solution_count} / 路由种类 {route_distinct}"
    )



def build_diagnostics(run_meta: dict[str, Any], clusters: list[dict[str, Any]], leads: list[dict[str, Any]]) -> dict[str, Any]:
    seed_counter: Counter[str] = Counter()
    cluster_counter: Counter[str] = Counter()
    lead_route_counter: Counter[str] = Counter({route: 0 for route in ROUTE_ORDER})

    for lead in leads:
        seed = text(lead.get("_seed_keyword") or lead.get("seed_keyword"), "")
        if seed:
            seed_counter[seed] += 1
        cluster_name = text(lead.get("_cluster") or lead.get("cluster_hint"), "")
        if cluster_name:
            cluster_counter[cluster_name] += 1
        for route in ensure_list(lead.get("_route_hits")) or detect_routes(lead):
            if route in ROUTE_ORDER:
                lead_route_counter[route] += 1

    total_leads = len(leads)
    quantity_summary = summarize_quantity_status(clusters)
    quantity_counter = quantity_summary.get("status_counter") if isinstance(quantity_summary.get("status_counter"), dict) else {}
    quantity_totals = quantity_summary.get("totals") if isinstance(quantity_summary.get("totals"), dict) else {}
    combined_route_counter = quantity_totals.get("route_coverage") if isinstance(quantity_totals.get("route_coverage"), dict) else {}
    supplement_route_counter = quantity_totals.get("supplement_route_coverage") if isinstance(quantity_totals.get("supplement_route_coverage"), dict) else {}

    alerts: list[str] = []
    if total_leads > 0 and len(seed_counter) > 1:
        seed_name, seed_count = seed_counter.most_common(1)[0]
        if seed_count / total_leads > 0.5:
            alerts.append(f"种子词 `{seed_name}` 贡献了 {seed_count}/{total_leads} 条线索，结果可能被单一路线带偏。")
    if total_leads > 0 and len(cluster_counter) > 1:
        cluster_name, cluster_count = cluster_counter.most_common(1)[0]
        if cluster_count / total_leads > 0.6:
            alerts.append(f"机会簇 `{cluster_name}` 占了 {cluster_count}/{total_leads} 条线索，建议补其他场景反例后再拍板。")

    mode = text(run_meta.get("mode"), "")
    min_route_hits = 1 if mode in {"full", "overnight", "review"} else 0
    weak_routes = [route for route in ROUTE_ORDER if int(combined_route_counter.get(route, 0) or 0) <= min_route_hits]
    if weak_routes and total_leads > 0:
        alerts.append("固定路由覆盖偏薄：" + " / ".join(weak_routes) + "。")
    if int(quantity_counter.get("不足", 0) or 0) > 0:
        alerts.append(f"机会簇证据量不足：{int(quantity_counter.get('不足', 0) or 0)} 个。")

    soft_gate_counter: Counter[str] = Counter()
    for cluster in clusters:
        soft_gate_counter[soft_gate_status(cluster)["status"]] += 1

    return {
        "seed_counter": seed_counter,
        "cluster_counter": cluster_counter,
        "route_counter": {
            route: {
                "count": int(combined_route_counter.get(route, 0) or 0),
                "share": round(int(lead_route_counter.get(route, 0) or 0) / total_leads, 4) if total_leads else 0.0,
                "lead_count": int(lead_route_counter.get(route, 0) or 0),
                "supplement_count": int(supplement_route_counter.get(route, 0) or 0),
            }
            for route in ROUTE_ORDER
        },
        "quantity_counter": Counter({status: int(count or 0) for status, count in quantity_counter.items()}),
        "quantity_totals": quantity_totals,
        "soft_gate_counter": soft_gate_counter,
        "alerts": alerts,
    }



def render_markdown(data: dict[str, Any], generated_at: datetime) -> str:
    run_meta = data.get("run_meta") if isinstance(data.get("run_meta"), dict) else {}
    clusters = sort_clusters(
        [item for item in ensure_list(data.get("clusters")) if isinstance(item, dict)]
    )
    leads = sort_items(
        [item for item in ensure_list(data.get("leads")) if isinstance(item, dict)],
        ["priority_score", "resonance_score"],
    )
    diagnostics = build_diagnostics(run_meta, clusters, leads)

    searched_keywords = ensure_list(run_meta.get("searched_keywords"))
    seed_keywords = ensure_list(run_meta.get("seed_keywords"))
    effective_leads = run_meta.get("effective_leads")
    if not isinstance(effective_leads, int):
        effective_leads = len(leads)
    skipped_notes = run_meta.get("skipped_notes")
    if not isinstance(skipped_notes, int):
        skipped_notes = 0

    lines: list[str] = []
    lines.append("# 小红书需求挖掘报告")
    lines.append("")
    lines.append(f"- 生成时间: {generated_at.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    lines.append(f"- 运行模式: {text(run_meta.get('mode'))}")
    lines.append(f"- 启动方式: {text(run_meta.get('start_mode'))}")
    lines.append(f"- 种子关键词: {text(seed_keywords)}")
    lines.append(f"- 实际搜索关键词数: {len(searched_keywords)}")
    lines.append(f"- 有效线索: {effective_leads}")
    lines.append(f"- 机会簇: {len(clusters)}")
    lines.append(f"- 跳过帖子: {skipped_notes}")
    lines.append(f"- 停止原因: {text(run_meta.get('stop_reason'))}")
    notes = text(run_meta.get("notes"), "")
    if notes:
        lines.append(f"- 备注: {notes}")
    lines.append("")
    lines.append("## 覆盖与偏斜诊断")
    lines.append("")
    lines.append("- 说明：柔性闸门不是一刀切淘汰；`待补关键证据` 仍可保留，但默认不能包装成成熟立项结论。")
    lines.append("- 柔性闸门分布:")
    lines.extend(format_counter(diagnostics["soft_gate_counter"], len(clusters)))
    lines.append("- 种子词覆盖:")
    lines.extend(format_counter(diagnostics["seed_counter"], len(leads)))
    lines.append("- 机会簇分布:")
    lines.extend(format_counter(diagnostics["cluster_counter"], len(leads)))
    lines.append("- 固定路由覆盖:")
    route_counter = diagnostics["route_counter"] if isinstance(diagnostics.get("route_counter"), dict) else {}
    for route in ROUTE_ORDER:
        item = route_counter.get(route) if isinstance(route_counter.get(route), dict) else {}
        count = int(item.get("count", 0) or 0)
        share = float(item.get("share", 0) or 0)
        lead_count = int(item.get("lead_count", 0) or 0)
        supplement_count = int(item.get("supplement_count", 0) or 0)
        lines.append(f"- {route}: 总计 {count} / lead {lead_count} / 补证 {supplement_count} / lead命中占比 {share:.0%}")
    lines.append("- 机会簇证据量状态:")
    lines.extend(format_counter(diagnostics.get("quantity_counter", Counter()), len(clusters)))
    quantity_totals = diagnostics.get("quantity_totals") if isinstance(diagnostics.get("quantity_totals"), dict) else {}
    if quantity_totals:
        lines.append(
            f"- 证据量合计: 线索 {text(quantity_totals.get('support_leads'))} / 证据帖 {text(quantity_totals.get('notes'))} / 评论 {text(quantity_totals.get('comments'))} / 替代方案 {text(quantity_totals.get('solutions'))}"
        )
    lines.append("- 偏斜提醒:")
    lines.extend(bullet_lines(diagnostics["alerts"]))
    lines.append("")
    lines.append("## Top 机会簇")
    lines.append("")

    if not clusters:
        lines.append("- 本次没有产出可用机会簇。")
        lines.append("")
    else:
        for index, cluster in enumerate(clusters[:5], start=1):
            gate = soft_gate_status(cluster)
            lines.append(f"### {index}. {text(cluster.get('cluster_name'))}")
            lines.append(f"- 目标人群: {text(cluster.get('target_people'))}")
            lines.append(f"- 核心需求: {text(cluster.get('core_need'))}")
            lines.append(f"- 触发场景: {text(cluster.get('trigger_scenarios'))}")
            lines.append(f"- 更适合形态: {text(cluster.get('delivery_shape') or get_nested(cluster, 'delivery_shape'))}")
            lines.append(f"- 柔性闸门: {gate['status']}")
            lines.append(f"- 闸门缺口: {text(gate['missing_buckets'])}")
            lines.append(f"- 立项建议: {text(cluster.get('project_decision'))}")
            lines.append(f"- 机会类型: {text(cluster.get('opportunity_type'))}")
            lines.append(f"- 供给状态: {text(cluster.get('supply_state'))}")
            lines.append(f"- 证据等级: {text(cluster.get('evidence_level'))}")
            lines.append(f"- 字段完整度: {completion_line(cluster)}")
            lines.append(f"- 自动补齐字段: {inferred_fields_line(cluster)}")
            lines.append(f"- 仍缺关键字段: {missing_fields_line(cluster)}")
            lines.append(f"- 谁付钱: {text(get_nested(cluster, 'payer_role'))}")
            lines.append(f"- 可接受价格带: {text(get_nested(cluster, 'acceptable_price_band'))}")
            lines.append(f"- 市场类型: {text(get_nested(cluster, 'market_type'))}")
            lines.append(f"- 商业价值强弱: {text(cluster.get('commercial_value_level'))}")
            lines.append(f"- 商业价值形态: {text(cluster.get('commercial_value_shape'))}")
            lines.append(f"- 经济杠杆: {text(get_nested(cluster, 'economic_leverage'))}")
            lines.append(f"- 帖型结构: {named_count_line(cluster.get('archetype_mix'))}")
            lines.append(f"- 互动偏向结构: {named_count_line(cluster.get('interaction_bias_mix'))}")
            lines.append(f"- 产品信号强弱: {named_count_line(cluster.get('product_signal_mix'))}")
            lines.append(f"- 解决阶段结构: {named_count_line(cluster.get('resolution_stage_mix'))}")
            lines.append(f"- 证据量状态: {evidence_counts_summary_line(cluster)}")
            lines.append(f"- 固定路由覆盖: {route_coverage_line(cluster.get('route_coverage'))}")
            lines.append(f"- lead 直出覆盖: {route_coverage_line(cluster.get('lead_route_coverage'))}")
            lines.append(f"- cluster 补证覆盖: {route_coverage_line(cluster.get('supplement_route_coverage'))}")
            evidence_counts = cluster.get('evidence_counts') if isinstance(cluster.get('evidence_counts'), dict) else {}
            lines.append(f"- 证据量缺口: {text(ensure_list(evidence_counts.get('shortfalls')))}")
            lines.append(f"- 互动解读: {text(cluster.get('cluster_interaction_takeaway'))}")
            lines.append(f"- 解决阶段解读: {text(cluster.get('cluster_resolution_takeaway'))}")
            lines.append(f"- 互动误判风险: {text(cluster.get('cluster_interaction_risk'))}")
            lines.append(f"- 子评分: {subscore_line(cluster)}")
            lines.append(f"- 评分摘要: {score_summary_line(cluster)}")
            lines.append(f"- 柔性闸门校正后排序分: {gate['adjusted_score']:.2f}")
            lines.append(f"- 为什么现在值得做: {text(cluster.get('why_now'))}")
            lines.append(f"- 为什么适合产品化: {text(cluster.get('why_now_product'))}")
            lines.append(f"- 效率楔子: {text(cluster.get('efficiency_wedge'))}")
            lines.append(f"- 现有解决方案: {text(cluster.get('existing_solutions'))}")
            lines.append(f"- 主要槽点: {text(cluster.get('solution_gaps'))}")
            lines.append(f"- MVP 假设: {text(cluster.get('mvp_hypothesis'))}")
            lines.append("- 代表性评论证据:")
            lines.extend(bullet_lines(ensure_list(cluster.get("evidence_comments"))))
            lines.append("- 反证 / 不该做的理由:")
            lines.extend(bullet_lines(ensure_list(cluster.get("counter_evidence"))))
            if text(cluster.get("why_not_build"), ""):
                lines.append(f"- why_not_build: {text(cluster.get('why_not_build'))}")
            lines.append(f"- 还缺的证据: {text(cluster.get('evidence_gaps'))}")
            lines.append("- 验证计划:")
            lines.extend(bullet_lines(ensure_list(cluster.get("validation_plan"))))
            lines.append("- kill 条件:")
            lines.extend(bullet_lines(ensure_list(cluster.get("kill_criteria"))))
            lines.append(f"- 下一步建议: {text(cluster.get('next_step'))}")
            lines.append("")

    lines.append("## 候选线索摘要")
    lines.append("")
    if not leads:
        lines.append("- 本次没有保留线索。")
        lines.append("")
    else:
        for index, lead in enumerate(leads[:10], start=1):
            feasibility = lead.get("feasibility") if isinstance(lead.get("feasibility"), dict) else {}
            route_hits = [route for route in ROUTE_ORDER if route in (ensure_list(lead.get('_route_hits')) or list(detect_routes(lead)))]
            lines.append(f"### {index}. {text(lead.get('title'))}")
            lines.append(f"- URL: {lead_url(lead)}")
            lines.append(f"- 来源ID: {lead_source_id(lead)}")
            lines.append(f"- 作者: {text(lead.get('author'))}")
            lines.append(f"- 发布时间: {format_publish_time(lead.get('publish_time'))}")
            lines.append(
                f"- 互动: 点赞 {text(lead.get('likes'), '0')} / 评论 {text(lead.get('comments'), '0')} / 收藏 {text(lead.get('collects'), '0')}"
            )
            lines.append(f"- 来源簇: {text(lead.get('_cluster') or lead.get('cluster_hint'))}")
            lines.append(f"- 来源种子词: {text(lead.get('_seed_keyword') or lead.get('seed_keyword'))}")
            lines.append(f"- 固定路由命中: {text(route_hits)}")
            lines.append(f"- 帖型: {text(lead.get('post_archetype'))}")
            lines.append(f"- 评论意图: {text(lead.get('comment_intent'))}")
            lines.append(f"- 互动偏向: {text(lead.get('interaction_bias'))}")
            lines.append(f"- 产品信号强弱: {text(lead.get('product_signal_strength'))}")
            lines.append(f"- 解决阶段: {text(lead.get('resolution_stage'))}")
            lines.append(f"- 解决阶段解读: {text(lead.get('resolution_takeaway'))}")
            lines.append(f"- 需求判断: {text(lead.get('need_summary'))}")
            lines.append(f"- 共鸣分: {text(lead.get('resonance_score'), '0')}")
            interaction_score_hint = lead.get('interaction_score_hint') if isinstance(lead.get('interaction_score_hint'), dict) else {}
            if interaction_score_hint:
                lines.append(
                    f"- 互动评分提示: 需求 {text(interaction_score_hint.get('demand'))} / 痛点 {text(interaction_score_hint.get('pain'))} / 付费 {text(interaction_score_hint.get('pay'))}"
                )
            lines.append(f"- 推荐形态: {text(lead.get('delivery_shape') or feasibility.get('delivery_shape'))}")
            lines.append(f"- 谁付钱: {text(get_nested(lead, 'payer_role'))}")
            lines.append(f"- 可接受价格带: {text(get_nested(lead, 'acceptable_price_band'))}")
            lines.append(f"- 市场类型: {text(get_nested(lead, 'market_type'))}")
            lines.append(f"- 可行性理由: {text(lead.get('reason') or feasibility.get('reason'))}")
            lines.append(f"- 价格信号: {text(lead.get('price_signal'))}")
            lines.append(f"- 负面信号: {text(lead.get('negative_signal'))}")
            lines.append(f"- 互动解读: {text(lead.get('interaction_takeaway'))}")
            lines.append(f"- 互动误判风险: {text(lead.get('interaction_risk'))}")
            engagement_intent = lead.get('engagement_intent') if isinstance(lead.get('engagement_intent'), dict) else {}
            lines.append(
                f"- 互动含义: 赞={text(engagement_intent.get('likes_meaning'))} / 评={text(engagement_intent.get('comments_meaning'))} / 藏={text(engagement_intent.get('collects_meaning'))}"
            )
            lines.append("- 评论证据:")
            lines.extend(bullet_lines(ensure_list(lead.get("comment_resonance"))))
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"



def write_outputs(data: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_at = now_shanghai()
    stamp = unique_stamp(output_dir, [("report", ".md"), ("leads", ".json")], generated_at)
    report_path = output_dir / f"report-{stamp}.md"
    json_path = output_dir / f"leads-{stamp}.json"

    prepared = prepare_data(data)
    markdown = render_markdown(prepared, generated_at)
    report_path.write_text(markdown, encoding="utf-8")
    json_path.write_text(json.dumps(prepared, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "report_path": str(report_path),
        "json_path": str(json_path),
        "cluster_count": len(ensure_list(prepared.get("clusters"))),
        "lead_count": len(ensure_list(prepared.get("leads"))),
    }



def main() -> int:
    args = parse_args()
    try:
        data = load_json(Path(args.input))
        result = write_outputs(data, Path(args.output_dir))
    except Exception as exc:  # pragma: no cover
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
