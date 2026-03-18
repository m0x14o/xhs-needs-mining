#!/usr/bin/env python3
"""Prepare review and resume artifacts from prior XHS mining JSON files."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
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
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"
REVIEWS_DIR = PROJECT_ROOT / "output" / "reviews"
STOPWORDS = {
    "工具",
    "需求",
    "小红书",
    "用户",
    "问题",
    "场景",
    "方案",
    "功能",
    "使用",
    "行业",
    "产品",
    "服务",
    "系统",
    "平台",
    "方法",
    "流程",
    "运营",
    "自动化",
    "工作流",
    "AI",
    "ai",
}
BROAD_ROUTE_TERMS = {
    "内容运营",
    "表格",
    "运营",
    "电商上新",
    "外贸跟进",
    "自媒体",
    "小团队",
    "网页工具",
    "微信小程序",
}
ACTION_HINTS = [
    "选题脚本",
    "批量生成",
    "配图",
    "分镜",
    "发布",
    "复盘",
    "图片表格",
    "转excel",
    "多维表格",
    "自动填",
    "催单",
    "跟进",
    "邮件话术",
    "详情页",
    "主图",
    "改图",
    "改写",
    "识别",
    "导入",
    "批量",
    "报价",
    "代做",
]
BROAD_SOLUTION_TERMS = {
    "各类OCR",
    "工具组合",
    "流程表",
    "插件",
    "教程",
    "国外",
    "电商作图工具",
}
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
    parser = argparse.ArgumentParser(description="Prepare review/resume files for XHS mining")
    parser.add_argument(
        "--input",
        action="append",
        default=[],
        help="Path to a prior leads JSON file; repeatable",
    )
    parser.add_argument(
        "--output-dir",
        default=str(REVIEWS_DIR),
        help="Directory to write review outputs",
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
        raise ValueError(f"invalid JSON object: {path}")
    return data



def ensure_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]



def text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return " / ".join(item for item in (text(v) for v in value) if item)
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            rendered = text(item)
            if rendered:
                parts.append(f"{key}: {rendered}")
        return " / ".join(parts)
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



def pick_inputs(paths: list[str]) -> list[Path]:
    if paths:
        return [Path(path).expanduser() for path in paths]
    candidates = sorted(REPORTS_DIR.glob("leads-*.json"))
    if not candidates:
        raise FileNotFoundError("no prior leads-*.json found")
    return [candidates[-1]]



def dedupe_keep_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        normalized = value.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        output.append(normalized)
    return output



def tokenize(text_value: str) -> list[str]:
    tokens = re.split(r"[^0-9A-Za-z\u4e00-\u9fff]+", text_value)
    output: list[str] = []
    for token in tokens:
        token = token.strip()
        if len(token) < 2 or len(token) > 16:
            continue
        if token in STOPWORDS:
            continue
        output.append(token)
    return output



def split_terms(value: str) -> list[str]:
    return [token for token in tokenize(value) if token not in STOPWORDS]



def get_nested(item: dict[str, Any], key: str) -> Any:
    if key in item:
        return item.get(key)
    for container_key in ["user_profile", "market", "feasibility"]:
        nested = item.get(container_key)
        if isinstance(nested, dict) and key in nested:
            return nested.get(key)
    return None



def detect_routes(item: dict[str, Any]) -> set[str]:
    return detect_evidence_routes(item)



def soft_gate_status(cluster: dict[str, Any]) -> dict[str, Any]:
    evidence_counts = cluster.get("evidence_counts") if isinstance(cluster.get("evidence_counts"), dict) else {}
    quantity_status = text(evidence_counts.get("status"))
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
    evidence_level = text(cluster.get("evidence_level"))
    project_decision = text(cluster.get("project_decision"))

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
        completion = item.get("_field_completion") if isinstance(item.get("_field_completion"), dict) else cluster_completion_status(item)
        evidence_counts = item.get("evidence_counts") if isinstance(item.get("evidence_counts"), dict) else {}
        quantity_status = text(evidence_counts.get("status"))
        coverage_ratio = float(evidence_counts.get("coverage_ratio", 0) or 0)
        return (
            gate["adjusted_score"],
            coverage_ratio,
            float(completion.get("ratio", 0) or 0),
            QUANTITY_RANK.get(quantity_status, 0),
            SOFT_GATE_RANK.get(gate["status"], 0),
            EVIDENCE_RANK.get(text(item.get("evidence_level")), 0),
            score_value(item, ["pay_score", "demand_score"]) - score_value(item, ["competition_risk_score"]),
        )

    return sorted(clusters, key=key, reverse=True)



def named_count_line(items: Any) -> str:
    rows = [item for item in ensure_list(items) if isinstance(item, dict)]
    parts: list[str] = []
    for row in rows:
        name = text(row.get("name"))
        count = text(row.get("count"))
        if name and count:
            parts.append(f"{name} {count}")
    return " / ".join(parts) if parts else "-"



def route_coverage_line(value: Any) -> str:
    coverage = value if isinstance(value, dict) else {}
    parts = [f"{route} {int(coverage.get(route, 0) or 0)}" for route in ROUTE_ORDER]
    return " / ".join(parts) if parts else "-"



def evidence_counts_summary_line(cluster: dict[str, Any]) -> str:
    evidence_counts = cluster.get("evidence_counts") if isinstance(cluster.get("evidence_counts"), dict) else {}
    status = text(evidence_counts.get("status")) or "-"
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



def summarize_cluster(cluster: dict[str, Any], related_leads: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    support_seed_keywords = dedupe_keep_order(
        [text(lead.get("_seed_keyword") or lead.get("seed_keyword")) for lead in related_leads if text(lead.get("_seed_keyword") or lead.get("seed_keyword"))]
    )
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
    gate = soft_gate_status(enriched)
    completion = enriched.get("_field_completion") if isinstance(enriched.get("_field_completion"), dict) else cluster_completion_status(enriched)
    inherited_inferred = ensure_list(cluster.get("inferred_fields")) + ensure_list(cluster.get("_inferred_fields"))
    inferred_fields = dedupe_keep_order([text(item) for item in inherited_inferred + ensure_list(enriched.get("_inferred_fields")) if text(item)])

    return {
        "cluster_name": text(enriched.get("cluster_name")),
        "delivery_shape": text(enriched.get("delivery_shape") or get_nested(enriched, "delivery_shape")),
        "evidence_level": text(enriched.get("evidence_level")),
        "opportunity_score": score_value(enriched, ["interaction_opportunity_score", "priority_score", "opportunity_score"]),
        "interaction_opportunity_score": score_value(enriched, ["interaction_opportunity_score"]),
        "raw_opportunity_score": score_value(enriched, ["opportunity_score"]),
        "priority_score": score_value(enriched, ["priority_score"]),
        "adjusted_score": gate["adjusted_score"],
        "gate_status": gate["status"],
        "gate_missing_buckets": gate["missing_buckets"],
        "field_completion": completion,
        "inferred_fields": inferred_fields,
        "core_need": text(enriched.get("core_need")),
        "why_now": text(enriched.get("why_now")),
        "why_now_product": text(enriched.get("why_now_product")),
        "efficiency_wedge": text(enriched.get("efficiency_wedge")),
        "project_decision": text(enriched.get("project_decision")),
        "opportunity_type": text(enriched.get("opportunity_type")),
        "supply_state": text(enriched.get("supply_state")),
        "payer_role": text(get_nested(enriched, "payer_role")),
        "acceptable_price_band": text(get_nested(enriched, "acceptable_price_band")),
        "market_type": text(get_nested(enriched, "market_type")),
        "commercial_value_level": text(enriched.get("commercial_value_level")),
        "commercial_value_shape": text(enriched.get("commercial_value_shape")),
        "economic_leverage": text(get_nested(enriched, "economic_leverage")),
        "evidence_gaps": ensure_list(enriched.get("evidence_gaps")),
        "derived_keywords": ensure_list(enriched.get("derived_keywords")),
        "existing_solutions": ensure_list(enriched.get("existing_solutions")),
        "solution_gaps": ensure_list(enriched.get("solution_gaps")),
        "evidence_comments": ensure_list(enriched.get("evidence_comments")),
        "counter_evidence": ensure_list(enriched.get("counter_evidence")),
        "why_not_build": text(enriched.get("why_not_build")),
        "next_step": text(enriched.get("next_step")),
        "validation_plan": ensure_list(enriched.get("validation_plan")),
        "kill_criteria": ensure_list(enriched.get("kill_criteria")),
        "mvp_hypothesis": text(enriched.get("mvp_hypothesis")),
        "support_lead_count": len(related_leads),
        "support_seed_keywords": support_seed_keywords,
        "route_coverage": route_meta["route_coverage"],
        "lead_route_coverage": route_meta["lead_route_coverage"],
        "supplement_route_coverage": route_meta["supplement_route_coverage"],
        "route_backfill_meta": route_meta["route_backfill_meta"],
        "evidence_counts": enriched.get("evidence_counts"),
        "archetype_mix": ensure_list(enriched.get("archetype_mix")),
        "interaction_bias_mix": ensure_list(enriched.get("interaction_bias_mix")),
        "product_signal_mix": ensure_list(enriched.get("product_signal_mix")),
        "resolution_stage_mix": ensure_list(enriched.get("resolution_stage_mix")),
        "cluster_interaction_takeaway": text(enriched.get("cluster_interaction_takeaway")) or "-",
        "cluster_interaction_risk": text(enriched.get("cluster_interaction_risk")) or "-",
        "cluster_resolution_takeaway": text(enriched.get("cluster_resolution_takeaway")) or "-",
        "demand_score": score_value(enriched, ["demand_score"]),
        "pain_score": score_value(enriched, ["pain_score"]),
        "pay_score": score_value(enriched, ["pay_score"]),
        "build_fit_score": score_value(enriched, ["build_fit_score"]),
        "competition_risk_score": score_value(enriched, ["competition_risk_score"]),
    }



def infer_missing_checks(cluster: dict[str, Any]) -> list[str]:
    checks: list[str] = []
    if not text(cluster.get("payer_role")):
        checks.append("补谁付钱")
    if not text(cluster.get("acceptable_price_band")):
        checks.append("补价格带/付费意愿")
    if not text(cluster.get("market_type")):
        checks.append("补市场类型")
    if not text(cluster.get("commercial_value_level")):
        checks.append("补商业价值强弱")
    if not text(cluster.get("commercial_value_shape")):
        checks.append("补商业价值形态")
    if not ensure_list(cluster.get("counter_evidence")) and not text(cluster.get("why_not_build")):
        checks.append("补反证/why_not_build")
    if not ensure_list(cluster.get("validation_plan")):
        checks.append("补验证计划")
    if not ensure_list(cluster.get("kill_criteria")):
        checks.append("补 kill 条件")
    if not text(cluster.get("project_decision")):
        checks.append("补立项建议")
    evidence_counts = cluster.get("evidence_counts") if isinstance(cluster.get("evidence_counts"), dict) else {}
    for shortfall in ensure_list(evidence_counts.get("shortfalls")):
        shortfall_text = text(shortfall)
        if shortfall_text:
            checks.append(shortfall_text)
    if cluster.get("gate_status") == "待补关键证据":
        for bucket in ensure_list(cluster.get("gate_missing_buckets")):
            checks.append(f"柔性闸门待补：{text(bucket)}")
    return dedupe_keep_order(checks)



def build_diagnostics(leads: list[dict[str, Any]], clusters: list[dict[str, Any]]) -> dict[str, Any]:
    seed_counter: Counter[str] = Counter()
    cluster_counter: Counter[str] = Counter()
    lead_route_counter: Counter[str] = Counter({route: 0 for route in ROUTE_ORDER})

    for lead in leads:
        seed = text(lead.get("_seed_keyword") or lead.get("seed_keyword"))
        if seed:
            seed_counter[seed] += 1
        cluster_name = text(lead.get("_cluster") or lead.get("cluster_hint"))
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
            alerts.append(f"机会簇 `{cluster_name}` 占了 {cluster_count}/{total_leads} 条线索，建议先补其他场景反例。")

    weak_routes = [route for route in ROUTE_ORDER if int(combined_route_counter.get(route, 0) or 0) == 0]
    if weak_routes and total_leads > 0:
        alerts.append("固定路由完全缺失：" + " / ".join(weak_routes) + "。")
    thin_routes = [
        route
        for route in ROUTE_ORDER
        if 0 < int(combined_route_counter.get(route, 0) or 0) < max(2, round(total_leads * 0.15))
    ]
    if thin_routes and total_leads > 0:
        alerts.append("固定路由证据偏薄：" + " / ".join(thin_routes) + "。")
    if int(quantity_counter.get("不足", 0) or 0) > 0:
        alerts.append(f"机会簇证据量不足：{int(quantity_counter.get('不足', 0) or 0)} 个。")

    return {
        "seed_coverage": [
            {"name": name, "count": count, "share": round(count / total_leads, 4) if total_leads else 0.0}
            for name, count in seed_counter.most_common()
        ],
        "cluster_distribution": [
            {"name": name, "count": count, "share": round(count / total_leads, 4) if total_leads else 0.0}
            for name, count in cluster_counter.most_common()
        ],
        "route_coverage": {
            route: {
                "count": int(combined_route_counter.get(route, 0) or 0),
                "share": round(int(lead_route_counter.get(route, 0) or 0) / total_leads, 4) if total_leads else 0.0,
                "lead_count": int(lead_route_counter.get(route, 0) or 0),
                "supplement_count": int(supplement_route_counter.get(route, 0) or 0),
            }
            for route in ROUTE_ORDER
        },
        "quantity_status": {status: int(count or 0) for status, count in quantity_counter.items()},
        "quantity_totals": quantity_totals,
        "alerts": alerts,
    }



def split_scene_terms(value: str) -> list[str]:
    if not value:
        return []
    normalized = value.replace("→", "->")
    terms: list[str] = []
    if "->" in normalized:
        left, right = normalized.split("->", 1)
        left_terms = split_scene_terms(left)
        right_terms = split_scene_terms(right)
        if left_terms and right_terms:
            terms.append(f"{left_terms[-1]}转{right_terms[0]}")
    normalized = normalized.replace("->", "/").replace("｜", "/").replace("|", "/")
    for chunk in re.split(r"[、，,；;（）()\[\]\n/]+", normalized):
        chunk = chunk.strip("：:·-— ")
        if not chunk:
            continue
        terms.extend(split_terms(chunk))
    return dedupe_keep_order([term for term in terms if term and term not in STOPWORDS])



def normalize_solution_term(term: str) -> str:
    normalized = term.strip()
    if not normalized:
        return ""
    if normalized in {"扫描王", "扫描全能王"}:
        return "全能扫描王"
    if normalized.lower() == "excel":
        return "WPS"
    if normalized.endswith("插件") and len(normalized) > 2:
        normalized = normalized[:-2]
    if normalized.endswith("工作流") and len(normalized) > 3:
        normalized = normalized[:-3]
    if normalized.endswith("流程表") and len(normalized) > 3:
        normalized = normalized[:-3]
    if normalized.endswith("自动化") and "飞书" in normalized:
        normalized = normalized[:-3]
    if normalized in BROAD_SOLUTION_TERMS:
        return ""
    return normalized



def extract_solution_terms(cluster: dict[str, Any]) -> list[str]:
    terms: list[str] = []
    for item in ensure_list(cluster.get("existing_solutions")):
        item_text = text(item)
        if not item_text:
            continue
        terms.extend(split_terms(item_text))
    normalized = [normalize_solution_term(term) for term in terms]
    return dedupe_keep_order([term for term in normalized if term and term not in STOPWORDS])[:6]



def extract_issue_terms(cluster: dict[str, Any]) -> list[str]:
    combined = " ".join(
        [
            text(cluster.get("core_need")),
            text(cluster.get("why_not_build")),
            text(cluster.get("evidence_gaps")),
            text(cluster.get("counter_evidence")),
            text(cluster.get("existing_solutions")),
            text(cluster.get("solution_gaps")),
            text(cluster.get("evidence_comments")),
        ]
    )
    issues: list[str] = []
    keyword_map = [
        ("太贵", ["贵", "会员", "收费", "付费", "日卡", "代开"]),
        ("太麻烦", ["麻烦", "复杂", "折腾", "步骤", "来回切", "复制粘贴"]),
        ("识别不准", ["识别", "准确率", "出错", "不准", "会错"]),
        ("门槛高", ["门槛", "部署", "配置", "不会", "上手"]),
        ("风控", ["风控", "封号", "合规", "审核"]),
        ("批量处理", ["批量", "导入导出", "多图", "多sku"]),
        ("自动续费", ["自动续费", "扣费"]),
    ]
    for label, keywords in keyword_map:
        if any(keyword in combined for keyword in keywords):
            issues.append(label)
    return dedupe_keep_order(issues) or ["太麻烦"]



def extract_anchor_terms(cluster: dict[str, Any], kind: str) -> list[str]:
    blob = " ".join(
        [
            text(cluster.get("evidence_comments")),
            text(cluster.get("evidence_gaps")),
            text(cluster.get("counter_evidence")),
            text(cluster.get("why_not_build")),
            text(cluster.get("solution_gaps")),
            text(cluster.get("existing_solutions")),
        ]
    )
    if kind == "payment":
        keyword_map = [
            ("自动续费", ["自动续费", "扣费"]),
            ("一日会员", ["一日会员", "一天会员", "日卡"]),
            ("代开", ["代开"]),
            ("会员", ["会员", "开会员"]),
            ("报价", ["报价", "收费", "多少钱", "付费"]),
            ("值不值", ["值不值"]),
        ]
    else:
        keyword_map = [
            ("自动续费", ["自动续费", "扣费"]),
            ("识别不准", ["识别不准", "识别错", "会错", "不准", "出错"]),
            ("门槛高", ["门槛", "部署", "配置", "不会"]),
            ("风控", ["风控", "封号", "审核"]),
            ("太麻烦", ["麻烦", "复杂", "折腾", "步骤"]),
            ("批量处理", ["批量", "多图", "多sku", "导入导出"]),
        ]
    anchors: list[str] = []
    for label, keywords in keyword_map:
        if any(keyword in blob for keyword in keywords):
            anchors.append(label)
    return dedupe_keep_order(anchors)



def solution_specific_complaints(solution: str, complaint_anchors: list[str]) -> list[str]:
    queries: list[str] = []
    if solution == "全能扫描王":
        for anchor in ["自动续费", "识别不准", "扣费"]:
            if anchor in complaint_anchors or anchor == "识别不准":
                queries.append(f"{solution} {anchor if anchor != '扣费' else '自动续费'}")
    elif solution == "WPS":
        for anchor in ["一日会员", "自动续费"]:
            if anchor in complaint_anchors:
                queries.append(f"{solution} {anchor}")
    elif solution in {"Coze", "扣子"}:
        if "风控" in complaint_anchors:
            queries.append(f"{solution} 风控")
    elif solution == "ComfyUI":
        queries.append("ComfyUI 门槛高")
    return dedupe_keep_order(queries)



def solution_specific_payment_queries(solution: str, payment_anchors: list[str], focus_payment: bool) -> list[str]:
    queries: list[str] = []
    if solution == "WPS":
        queries.extend(["WPS 一日会员", "WPS 会员"])
    elif solution == "全能扫描王":
        queries.extend(["全能扫描王 自动续费", "全能扫描王 代开"])
    elif solution in {"白描", "稿定", "Canva", "Coze", "扣子", "飞书多维表格", "Notion", "ComfyUI"}:
        if "会员" in payment_anchors or focus_payment:
            queries.append(f"{solution} 会员")
        queries.append(f"{solution} 值不值")
    return dedupe_keep_order(queries)



def normalize_scene_term(term: str, cluster: dict[str, Any]) -> str:
    solutions_blob = text(cluster.get("existing_solutions")).lower()
    if term.endswith("转可编辑表格") and any(marker in solutions_blob for marker in ["excel", "wps"]):
        return term.replace("转可编辑表格", "转excel")
    if term == "可编辑表格" and any(marker in solutions_blob for marker in ["excel", "wps"]):
        return "转excel"
    return term



def extract_scene_terms(cluster: dict[str, Any]) -> list[str]:
    core_need = text(cluster.get("core_need"))
    cluster_terms = split_scene_terms(text(cluster.get("cluster_name")))
    quoted_terms: list[str] = []
    for quoted in re.findall(r"[\"'‘“](.*?)[\"'’”]", core_need):
        quoted_terms.extend(split_scene_terms(quoted))
    core_terms = split_scene_terms(core_need)
    seed_terms: list[str] = []
    for seed_keyword in ensure_list(cluster.get("support_seed_keywords")):
        seed_terms.extend(split_scene_terms(text(seed_keyword)))
    derived_terms: list[str] = []
    for keyword in ensure_list(cluster.get("derived_keywords")):
        derived_terms.extend(split_scene_terms(text(keyword)))

    quoted_set = set(quoted_terms)
    cluster_set = set(cluster_terms)
    seed_set = set(seed_terms)
    candidates = dedupe_keep_order(quoted_terms + cluster_terms + core_terms + derived_terms + seed_terms)

    def score(term: str) -> tuple[int, int]:
        points = 0
        if len(term) <= 2:
            points -= 4
        elif 3 <= len(term) <= 10:
            points += 2
        else:
            points += 1
        if term in quoted_set:
            points += 4
        if term in cluster_set:
            points += 2
        if term in seed_set:
            points += 1
        if term in BROAD_ROUTE_TERMS:
            points -= 5
        if term.endswith("工具") or term.endswith("服务") or term.endswith("模板"):
            points -= 2
        if any(hint.lower() in term.lower() for hint in ACTION_HINTS):
            points += 4
        return points, len(term)

    ranked = sorted(candidates, key=score, reverse=True)
    normalized_ranked = [normalize_scene_term(term, cluster) for term in ranked if score(term)[0] > 0]
    return dedupe_keep_order(normalized_ranked) or cluster_terms or seed_terms



def infer_query_focus(cluster: dict[str, Any]) -> dict[str, bool]:
    focus_blob = " ".join(
        [
            text(cluster.get("evidence_level")),
            text(cluster.get("evidence_gaps")),
            text(cluster.get("gate_missing_buckets")),
            text(cluster.get("why_not_build")),
            text(cluster.get("validation_plan")),
            text(cluster.get("kill_criteria")),
            text(cluster.get("next_step")),
        ]
    )
    return {
        "needs_payment": any(keyword in focus_blob for keyword in ["付费", "价格", "谁付钱", "价格带", "市场类型", "报价", "会员", "日卡", "代开", "付费画像"]),
        "needs_supply": any(keyword in focus_blob for keyword in ["替代", "供给", "现有", "解决方案", "供给判断", "竞争"]),
        "needs_risk": any(keyword in focus_blob for keyword in ["反证", "why_not_build", "kill", "风险", "失败", "吐槽"]),
        "needs_demand": text(cluster.get("evidence_level")) in {"待验证", "蓝海假设"} or any(keyword in focus_blob for keyword in ["重复帖子", "求工具", "求助", "评论区直接求助", "直接求助"]),
    }



def build_cluster_route_queries(cluster: dict[str, Any]) -> dict[str, list[str]]:
    scene_terms = extract_scene_terms(cluster)
    primary = scene_terms[0] if scene_terms else text(cluster.get("cluster_name")) or "这个场景"
    alternates = [term for term in scene_terms[1:] if term != primary]
    secondary = alternates[0] if alternates else primary
    tertiary = alternates[1] if len(alternates) > 1 else secondary
    solution_terms = extract_solution_terms(cluster)
    issue_terms = extract_issue_terms(cluster)
    complaint_anchors = extract_anchor_terms(cluster, "complaint")
    payment_anchors = extract_anchor_terms(cluster, "payment")
    focus = infer_query_focus(cluster)
    delivery_shape = text(cluster.get("delivery_shape"))
    project_decision = text(cluster.get("project_decision"))

    help_queries = [f"{primary} 有没有现成工具", f"{primary} 求推荐"]
    if focus["needs_demand"] and secondary != primary:
        help_queries.append(f"{secondary} 有没有现成工具")
    if delivery_shape == "代做服务" or project_decision == "先服务后产品":
        help_queries.append(f"{primary} 谁能帮我做")
    else:
        help_queries.append(f"{primary} 有没有模板")
    if focus["needs_demand"] and tertiary not in {primary, secondary}:
        help_queries.append(f"{tertiary} 求推荐")

    alternative_queries = [f"{primary} 用什么工具"]
    if focus["needs_supply"] and secondary != primary:
        alternative_queries.append(f"{secondary} 用什么工具")
    for solution in solution_terms[:2]:
        alternative_queries.append(f"{primary} {solution} 替代")
        if focus["needs_supply"]:
            alternative_queries.append(f"{primary} 不用{solution}怎么做")

    complaint_queries: list[str] = []
    for anchor in complaint_anchors[:2]:
        complaint_queries.append(f"{primary} {anchor}")
    for issue in issue_terms[:2]:
        complaint_queries.append(f"{primary} {issue}")
    for solution in solution_terms[:2]:
        complaint_queries.extend(solution_specific_complaints(solution, complaint_anchors))
    if focus["needs_supply"] and "太麻烦" not in issue_terms:
        complaint_queries.append(f"{primary} 太麻烦")
    if focus["needs_risk"] and "门槛高" not in issue_terms:
        complaint_queries.append(f"{primary} 门槛高")
    if focus["needs_risk"] and "风控" not in issue_terms and any(token in primary for token in ["发布", "矩阵", "账号", "催单", "邮件", "话术"]):
        complaint_queries.append(f"{primary} 风控")

    transaction_queries: list[str] = []
    for anchor in payment_anchors[:2]:
        transaction_queries.append(f"{primary} {anchor}")
    transaction_queries.append(f"{primary} 多少钱")
    if delivery_shape == "代做服务" or project_decision == "先服务后产品":
        transaction_queries.append(f"{primary} 代做 报价")
        if focus["needs_payment"] and secondary != primary:
            transaction_queries.append(f"{secondary} 外包 多少钱")
    else:
        transaction_queries.append(f"{primary} 值不值")
        if focus["needs_payment"]:
            transaction_queries.append(f"{primary} 会员")
    for solution in solution_terms[:2]:
        transaction_queries.extend(solution_specific_payment_queries(solution, payment_anchors, focus["needs_payment"]))
    if focus["needs_payment"] and secondary != primary:
        transaction_queries.append(f"{secondary} 多少钱")

    return {
        "求助": dedupe_keep_order(help_queries)[:4],
        "替代": dedupe_keep_order(alternative_queries)[:4],
        "吐槽": dedupe_keep_order(complaint_queries)[:4],
        "交易": dedupe_keep_order(transaction_queries)[:4],
    }



def is_specific_resume_keyword(keyword: str) -> bool:
    normalized = text(keyword)
    if not normalized:
        return False
    if normalized in STOPWORDS or normalized in BROAD_ROUTE_TERMS:
        return False
    if len(normalized) <= 2 or len(normalized) > 12:
        return False
    if normalized.startswith(("把", "让", "将", "在", "每次", "现在", "没有", "不同人")):
        return False
    if any(token in normalized for token in ["尽量", "需要", "可以", "应该", "这样", "因为", "拆成", "做成", "可复用", "低门槛"]):
        return False
    if normalized in {"自己付费", "团队付费", "老板付费", "大市场低客单", "中市场中客单", "小市场高客单", "有需求但供给低效", "有市场但没供应", "成熟需求的效率升级", "代做先行"}:
        return False
    if normalized in {"0-9", "9-39", "39-199", "199-999", "1000+"}:
        return False
    if normalized.endswith("工具") and len(normalized) <= 4:
        return False
    return True



def build_resume_keywords(top_clusters: list[dict[str, Any]], keyword_counter: Counter[str]) -> list[str]:
    prioritized: list[str] = []
    for cluster in top_clusters[:3]:
        for term in extract_scene_terms(cluster)[:4]:
            if is_specific_resume_keyword(term):
                prioritized.append(term)
        cluster_routes = build_cluster_route_queries(cluster)
        for route in ROUTE_ORDER:
            for query in cluster_routes.get(route, [])[:1]:
                head = query.split()[0].strip()
                if is_specific_resume_keyword(head):
                    prioritized.append(head)
    for keyword, _ in keyword_counter.most_common(20):
        if is_specific_resume_keyword(keyword):
            prioritized.append(keyword)
    return dedupe_keep_order(prioritized)[:12]



def build_review(data_sets: list[tuple[Path, dict[str, Any]]]) -> dict[str, Any]:
    all_clusters: list[dict[str, Any]] = []
    all_leads: list[dict[str, Any]] = []
    source_files: list[str] = []
    source_modes: list[str] = []
    gap_counter: Counter[str] = Counter()
    keyword_counter: Counter[str] = Counter()
    drop_candidates: list[dict[str, Any]] = []
    validation_targets: list[str] = []
    mode_candidates: list[str] = []

    for path, data in data_sets:
        source_files.append(str(path))
        run_meta = data.get("run_meta") if isinstance(data.get("run_meta"), dict) else {}
        mode = text(run_meta.get("mode"))
        if mode:
            source_modes.append(mode)
            mode_candidates.append(mode)
        clusters = [item for item in ensure_list(data.get("clusters")) if isinstance(item, dict)]
        leads = [annotate_lead_route_hits(annotate_lead_interaction(item)) for item in ensure_list(data.get("leads")) if isinstance(item, dict)]
        all_clusters.extend(clusters)
        all_leads.extend(leads)

    cluster_lead_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for lead in all_leads:
        cluster_name = text(lead.get("_cluster") or lead.get("cluster_hint"))
        if cluster_name:
            cluster_lead_map[cluster_name].append(lead)

    deduped_clusters: dict[str, dict[str, Any]] = {}
    for cluster in sort_clusters(all_clusters):
        name = text(cluster.get("cluster_name"))
        if not name:
            continue
        deduped_clusters.setdefault(name, cluster)

    summary_mode = "review" if "review" in mode_candidates else (mode_candidates[0] if mode_candidates else "full")

    active_clusters: list[dict[str, Any]] = []
    for cluster in deduped_clusters.values():
        summary = summarize_cluster(cluster, cluster_lead_map.get(text(cluster.get("cluster_name")), []), summary_mode)
        evidence_level = summary["evidence_level"]
        project_decision = summary["project_decision"]
        if evidence_level == "放弃" or project_decision == "放弃":
            drop_candidates.append(summary)
            continue
        active_clusters.append(dict(summary))
        for gap in ensure_list(summary.get("evidence_gaps")):
            gap_text = text(gap)
            if gap_text:
                gap_counter[gap_text] += 1
        for extra in infer_missing_checks(summary):
            gap_counter[extra] += 1
        for keyword in ensure_list(summary.get("derived_keywords")):
            keyword_text = text(keyword)
            if keyword_text:
                keyword_counter[keyword_text] += 2
        for field in ["cluster_name", "core_need", "target_people"]:
            for token in tokenize(text(summary.get(field))):
                keyword_counter[token] += 1
        payer_role = summary["payer_role"]
        if payer_role:
            keyword_counter[payer_role] += 1
        price_band = summary["acceptable_price_band"]
        if price_band:
            keyword_counter[price_band] += 1
        if summary["evidence_level"] in {"待验证", "蓝海假设"}:
            validation_targets.append(summary["cluster_name"])

    active_clusters = sort_clusters(active_clusters)
    top_clusters = active_clusters[:5]

    for cluster in top_clusters:
        for gap in ensure_list(cluster.get("evidence_gaps")):
            gap_text = text(gap)
            if gap_text:
                gap_counter[gap_text] += 2
        for extra in infer_missing_checks(cluster):
            gap_counter[extra] += 2
        for keyword in ensure_list(cluster.get("derived_keywords")):
            keyword_text = text(keyword)
            if keyword_text:
                keyword_counter[keyword_text] += 3
        for token in tokenize(cluster.get("core_need", "")):
            keyword_counter[token] += 2
        for token in tokenize(cluster.get("cluster_name", "")):
            keyword_counter[token] += 2
        for seed_keyword in ensure_list(cluster.get("support_seed_keywords")):
            keyword_counter[text(seed_keyword)] += 1

    resume_keywords = build_resume_keywords(top_clusters, keyword_counter)
    missing_evidence = [gap for gap, _ in gap_counter.most_common(12)]
    validation_targets = dedupe_keep_order(validation_targets)[:5]
    diagnostics = build_diagnostics(all_leads, active_clusters)

    route_queries: dict[str, list[str]] = {route: [] for route in ROUTE_ORDER}
    for cluster in top_clusters[:3]:
        cluster_routes = build_cluster_route_queries(cluster)
        for route in ROUTE_ORDER:
            route_queries[route].extend(cluster_routes[route])
    route_queries = {route: dedupe_keep_order(queries)[:8] for route, queries in route_queries.items()}

    review_meta = {
        "mode": "review",
        "source_files": source_files,
        "source_modes": dedupe_keep_order(source_modes),
        "source_count": len(source_files),
        "cluster_count": len(all_clusters),
        "lead_count": len(all_leads),
        "prepared_at": now_shanghai().isoformat(),
    }

    return {
        "review_meta": review_meta,
        "top_clusters": top_clusters,
        "resume_keywords": resume_keywords,
        "validation_targets": missing_evidence if missing_evidence else validation_targets,
        "route_queries": route_queries,
        "diagnostics": diagnostics,
        "drop_candidates": drop_candidates[:5],
        "all_source_files": source_files,
    }



def render_markdown(review: dict[str, Any]) -> str:
    meta = review["review_meta"]
    lines: list[str] = []
    lines.append("# 小红书需求复盘")
    lines.append("")
    lines.append(f"- 生成时间: {text(meta.get('prepared_at'))}")
    lines.append(f"- 来源文件数: {text(meta.get('source_count'))}")
    lines.append(f"- 累计机会簇: {text(meta.get('cluster_count'))}")
    lines.append(f"- 累计线索: {text(meta.get('lead_count'))}")
    lines.append(f"- 来源模式: {text(meta.get('source_modes')) or '-'}")
    lines.append("")
    lines.append("## 当前最值得继续看的机会")
    lines.append("")
    top_clusters = ensure_list(review.get("top_clusters"))
    if not top_clusters:
        lines.append("- 没有可复盘的机会簇。")
        lines.append("")
    else:
        for index, cluster in enumerate(top_clusters, start=1):
            if not isinstance(cluster, dict):
                continue
            lines.append(f"### {index}. {text(cluster.get('cluster_name'))}")
            lines.append(f"- 推荐形态: {text(cluster.get('delivery_shape')) or '-'}")
            lines.append(f"- 证据等级: {text(cluster.get('evidence_level')) or '-'}")
            lines.append(f"- 柔性闸门: {text(cluster.get('gate_status')) or '-'}")
            lines.append(f"- 闸门缺口: {text(cluster.get('gate_missing_buckets')) or '-'}")
            lines.append(f"- 立项建议: {text(cluster.get('project_decision')) or '-'}")
            lines.append(f"- 机会类型: {text(cluster.get('opportunity_type')) or '-'}")
            completion = cluster.get('field_completion') if isinstance(cluster.get('field_completion'), dict) else {}
            filled = int(completion.get('filled', 0) or 0)
            total = int(completion.get('total', 0) or 0)
            ratio = float(completion.get('ratio', 0) or 0)
            lines.append(f"- 供给状态: {text(cluster.get('supply_state')) or '-'}")
            lines.append(f"- 字段完整度: {filled}/{total} ({ratio:.0%})" if total else "- 字段完整度: -")
            lines.append(f"- 自动补齐字段: {text(cluster.get('inferred_fields')) or '-'}")
            lines.append(f"- 仍缺关键字段: {text(completion.get('missing_fields')) or '-'}")
            lines.append(f"- 谁付钱: {text(cluster.get('payer_role')) or '-'}")
            lines.append(f"- 价格带: {text(cluster.get('acceptable_price_band')) or '-'}")
            lines.append(f"- 市场类型: {text(cluster.get('market_type')) or '-'}")
            lines.append(f"- 商业价值强弱: {text(cluster.get('commercial_value_level')) or '-'}")
            lines.append(f"- 商业价值形态: {text(cluster.get('commercial_value_shape')) or '-'}")
            lines.append(f"- 经济杠杆: {text(cluster.get('economic_leverage')) or '-'}")
            lines.append(f"- 帖型结构: {named_count_line(cluster.get('archetype_mix'))}")
            lines.append(f"- 互动偏向结构: {named_count_line(cluster.get('interaction_bias_mix'))}")
            lines.append(f"- 产品信号强弱: {named_count_line(cluster.get('product_signal_mix'))}")
            lines.append(f"- 解决阶段结构: {named_count_line(cluster.get('resolution_stage_mix'))}")
            lines.append(f"- 互动解读: {text(cluster.get('cluster_interaction_takeaway')) or '-'}")
            lines.append(f"- 解决阶段解读: {text(cluster.get('cluster_resolution_takeaway')) or '-'}")
            lines.append(f"- 互动误判风险: {text(cluster.get('cluster_interaction_risk')) or '-'}")
            lines.append(
                f"- 评分摘要: 互动校正机会分 {text(cluster.get('interaction_opportunity_score') or cluster.get('opportunity_score')) or '-'} / 排序优先级分 {text(cluster.get('priority_score')) or '-'} / 原始机会分 {text(cluster.get('raw_opportunity_score')) or '-'}"
            )
            adjusted_score = cluster.get('adjusted_score')
            if isinstance(adjusted_score, (int, float)):
                lines.append(f"- 柔性闸门校正后排序分: {adjusted_score:.2f}")
            else:
                lines.append(f"- 柔性闸门校正后排序分: {text(cluster.get('adjusted_score')) or '-'}")
            lines.append(
                f"- 子评分: 需求 {text(cluster.get('demand_score') or '-')} / 痛点 {text(cluster.get('pain_score') or '-')} / 付费 {text(cluster.get('pay_score') or '-')} / 匹配 {text(cluster.get('build_fit_score') or '-')} / 竞争风险 {text(cluster.get('competition_risk_score') or '-')}"
            )
            lines.append(f"- 支撑线索数: {text(cluster.get('support_lead_count')) or '-'}")
            lines.append(f"- 主要来源种子词: {text(cluster.get('support_seed_keywords')) or '-'}")
            lines.append(f"- 证据量状态: {evidence_counts_summary_line(cluster)}")
            lines.append(f"- 固定路由覆盖: {route_coverage_line(cluster.get('route_coverage'))}")
            lines.append(f"- lead 直出覆盖: {route_coverage_line(cluster.get('lead_route_coverage'))}")
            lines.append(f"- cluster 补证覆盖: {route_coverage_line(cluster.get('supplement_route_coverage'))}")
            evidence_counts = cluster.get('evidence_counts') if isinstance(cluster.get('evidence_counts'), dict) else {}
            shortfalls = ensure_list(evidence_counts.get('shortfalls'))
            lines.append(f"- 证据量缺口: {text(shortfalls) or '-'}")
            lines.append(f"- 核心需求: {text(cluster.get('core_need')) or '-'}")
            lines.append(f"- 为什么值得继续看: {text(cluster.get('why_now')) or '-'}")
            lines.append(f"- 为什么适合产品化: {text(cluster.get('why_now_product')) or '-'}")
            lines.append(f"- 效率楔子: {text(cluster.get('efficiency_wedge')) or '-'}")
            lines.append(f"- MVP 假设: {text(cluster.get('mvp_hypothesis')) or '-'}")
            lines.append(f"- 还缺的证据: {text(cluster.get('evidence_gaps')) or '-'}")
            lines.append(f"- 反证: {text(cluster.get('counter_evidence')) or '-'}")
            lines.append(f"- why_not_build: {text(cluster.get('why_not_build')) or '-'}")
            lines.append(f"- 验证计划: {text(cluster.get('validation_plan')) or '-'}")
            lines.append(f"- kill 条件: {text(cluster.get('kill_criteria')) or '-'}")
            lines.append(f"- 下一步建议: {text(cluster.get('next_step')) or '-'}")
            lines.append("")

    diagnostics = review.get("diagnostics") if isinstance(review.get("diagnostics"), dict) else {}
    lines.append("## 结果偏斜与覆盖诊断")
    lines.append("")
    lines.append("- 种子词覆盖:")
    seed_coverage = ensure_list(diagnostics.get("seed_coverage"))
    if seed_coverage:
        for item in seed_coverage:
            if isinstance(item, dict):
                lines.append(f"- {text(item.get('name'))}: {text(item.get('count'))} ({float(item.get('share', 0)):.0%})")
    else:
        lines.append("- 无")
    lines.append("- 机会簇分布:")
    cluster_distribution = ensure_list(diagnostics.get("cluster_distribution"))
    if cluster_distribution:
        for item in cluster_distribution:
            if isinstance(item, dict):
                lines.append(f"- {text(item.get('name'))}: {text(item.get('count'))} ({float(item.get('share', 0)):.0%})")
    else:
        lines.append("- 无")
    lines.append("- 固定路由覆盖:")
    route_coverage = diagnostics.get("route_coverage") if isinstance(diagnostics.get("route_coverage"), dict) else {}
    if route_coverage:
        for route in ROUTE_ORDER:
            item = route_coverage.get(route) if isinstance(route_coverage.get(route), dict) else {}
            count = int(item.get("count", 0) or 0)
            share = float(item.get("share", 0) or 0)
            lead_count = int(item.get("lead_count", 0) or 0)
            supplement_count = int(item.get("supplement_count", 0) or 0)
            lines.append(f"- {route}: 总计 {count} / lead {lead_count} / 补证 {supplement_count} / lead命中占比 {share:.0%}")
    else:
        lines.append("- 无")
    lines.append("- 机会簇证据量状态:")
    quantity_status = diagnostics.get("quantity_status") if isinstance(diagnostics.get("quantity_status"), dict) else {}
    if quantity_status:
        for status, count in quantity_status.items():
            lines.append(f"- {text(status)}: {text(count)}")
    else:
        lines.append("- 无")
    quantity_totals = diagnostics.get("quantity_totals") if isinstance(diagnostics.get("quantity_totals"), dict) else {}
    if quantity_totals:
        lines.append(
            f"- 证据量合计: 线索 {text(quantity_totals.get('support_leads'))} / 证据帖 {text(quantity_totals.get('notes'))} / 评论 {text(quantity_totals.get('comments'))} / 替代方案 {text(quantity_totals.get('solutions'))}"
        )
    lines.append("- 偏斜提醒:")
    alerts = ensure_list(diagnostics.get("alerts"))
    if alerts:
        for alert in alerts:
            lines.append(f"- {text(alert)}")
    else:
        lines.append("- 当前没有明显偏斜报警。")
    lines.append("")

    lines.append("## 下一轮固定补证据路由")
    lines.append("")
    route_queries = review.get("route_queries") if isinstance(review.get("route_queries"), dict) else {}
    for route in ROUTE_ORDER:
        lines.append(f"### {route}路由")
        queries = ensure_list(route_queries.get(route))
        if queries:
            for query in queries:
                lines.append(f"- {text(query)}")
        else:
            lines.append("- 无")
        lines.append("")

    lines.append("## 下一轮优先补搜的关键词")
    lines.append("")
    for keyword in ensure_list(review.get("resume_keywords"))[:10]:
        lines.append(f"- {text(keyword)}")
    if not ensure_list(review.get("resume_keywords")):
        lines.append("- 无")
    lines.append("")

    lines.append("## 优先补的验证项")
    lines.append("")
    for target in ensure_list(review.get("validation_targets"))[:12]:
        lines.append(f"- {text(target)}")
    if not ensure_list(review.get("validation_targets")):
        lines.append("- 无")
    lines.append("")

    lines.append("## 可降权或放弃的簇")
    lines.append("")
    drops = [item for item in ensure_list(review.get("drop_candidates")) if isinstance(item, dict)]
    if not drops:
        lines.append("- 当前没有明确的放弃簇。")
        lines.append("")
    else:
        for item in drops[:5]:
            lines.append(
                f"- {text(item.get('cluster_name'))}: {text(item.get('evidence_level')) or '放弃'} / {text(item.get('project_decision')) or '放弃'}"
            )
        lines.append("")

    lines.append("## 来源文件")
    lines.append("")
    for path in ensure_list(review.get("all_source_files")):
        lines.append(f"- {text(path)}")
    return "\n".join(lines).rstrip() + "\n"



def build_seed(review: dict[str, Any]) -> dict[str, Any]:
    top_clusters = [item for item in ensure_list(review.get("top_clusters")) if isinstance(item, dict)]
    diagnostics = review.get("diagnostics") if isinstance(review.get("diagnostics"), dict) else {}
    return {
        "run_meta": {
            "mode": "review",
            "source_files": review["review_meta"].get("source_files", []),
            "prepared_at": review["review_meta"].get("prepared_at"),
            "stop_reason": "review seed prepared from prior runs",
        },
        "resume_keywords": ensure_list(review.get("resume_keywords"))[:10],
        "validation_targets": ensure_list(review.get("validation_targets"))[:12],
        "route_queries": review.get("route_queries", {}),
        "diagnostics": {
            "route_coverage": diagnostics.get("route_coverage", {}),
            "quantity_status": diagnostics.get("quantity_status", {}),
            "quantity_totals": diagnostics.get("quantity_totals", {}),
            "alerts": ensure_list(diagnostics.get("alerts")),
        },
        "focus_clusters": top_clusters[:3],
        "drop_candidates": ensure_list(review.get("drop_candidates"))[:5],
    }



def write_outputs(review: dict[str, Any], output_dir: Path) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_at = now_shanghai()
    stamp = unique_stamp(output_dir, [("review", ".md"), ("review-seed", ".json")], generated_at)
    review_path = output_dir / f"review-{stamp}.md"
    seed_path = output_dir / f"review-seed-{stamp}.json"
    review_path.write_text(render_markdown(review), encoding="utf-8")
    seed_path.write_text(json.dumps(build_seed(review), ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "review_path": str(review_path),
        "seed_path": str(seed_path),
    }



def main() -> int:
    args = parse_args()
    try:
        input_paths = pick_inputs(args.input)
        data_sets = [(path, load_json(path)) for path in input_paths]
        review = build_review(data_sets)
        result = write_outputs(review, Path(args.output_dir))
        result["inputs"] = [str(path) for path in input_paths]
    except Exception as exc:  # pragma: no cover
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
