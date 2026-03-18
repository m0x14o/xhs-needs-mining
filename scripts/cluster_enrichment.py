#!/usr/bin/env python3
"""Conservative cluster enrichment for xhs-need-mining outputs.

Fill missing high-level fields from existing evidence without overriding explicit judgments.
The goal is not to fabricate certainty, but to reduce blank reports and keep the skill
compatible with two important cases:
- 有市场但没供应
- 有解法但供给低效（改成更短路径/更近入口后明显更高效）
"""

from __future__ import annotations

from typing import Any

RAW_SUPPLY_MARKERS = {
    "教程",
    "帖子",
    "评论区",
    "模板",
    "模板包",
    "提示词",
    "工作流",
    "流程表",
    "色卡",
    "截图",
    "收藏",
    "互助",
    "文档",
    "资料",
}
MATURE_TOOL_MARKERS = {
    "wps",
    "excel",
    "飞书",
    "notion",
    "chatgpt",
    "claude",
    "coze",
    "扣子",
    "canva",
    "稿定",
    "ocr",
    "扫描王",
    "扫描全能王",
    "白描",
    "zapier",
    "make",
    "comfyui",
    "voiceflow",
    "n8n",
}
EFFICIENCY_MARKERS = {
    "复制粘贴",
    "来回切",
    "多工具",
    "串不起来",
    "步骤多",
    "重新找",
    "反复搜",
    "手工",
    "手动",
    "批量",
    "导入导出",
    "一键",
    "效率",
    "省时间",
    "门槛",
    "麻烦",
    "复杂",
    "折腾",
    "识别不准",
    "识别不清晰",
    "字丑",
    "校对",
    "人工校对",
    "手动调整",
    "出错",
    "报错",
    "没写入",
    "写入失败",
    "失灵",
    "超时",
    "重试",
    "接管",
}
RED_OCEAN_PRESSURE_MARKERS = {
    "供大于求",
    "价格越卷越低",
    "越卷越低",
    "行情价",
    "低价",
    "打包",
    "5毛钱",
    "一键都做起了",
}
TOOL_READY_MARKERS = {
    "什么软件",
    "请问网址",
    "测试版",
    "现成工具",
    "一键",
    "canva",
    "稿定",
    "comfyui",
}
SERVICE_PACKAGE_MARKERS = {
    "代做",
    "外包",
    "报价",
    "多少钱",
    "打包",
    "行情价",
    "一张",
}
SERVICE_MARKERS = {
    "代做",
    "报价",
    "私我",
    "私聊",
    "谁能帮我做",
    "帮我做",
    "外包",
    "代装",
    "上门",
}
SELF_PAY_MARKERS = {
    "个人",
    "自媒体",
    "博主",
    "店主",
    "小商家",
    "学生",
    "自由职业",
    "宝妈",
    "卖家",
    "创业者",
}
CONSUMER_SELF_PAY_MARKERS = {
    "自拍",
    "探店",
    "出片",
    "拍照爱好者",
    "爱好者",
    "女性用户",
    "女生",
    "补光",
}
TEAM_PAY_MARKERS = {
    "团队",
    "公司",
    "运营",
    "行政",
    "项目助理",
    "销售",
    "客服",
    "业务员",
    "跟单",
    "小团队",
    "老板",
    "工作室",
    "跨境",
    "外贸",
}
BOSS_PAY_MARKERS = {
    "ceo",
    "cfo",
    "创始人",
    "负责人",
    "主管",
    "老板",
}
TIME_LEVERAGE_MARKERS = {"省时间", "效率", "一键", "批量", "自动", "更快"}
ERROR_LEVERAGE_MARKERS = {"识别", "准确率", "出错", "错", "不准", "审核", "风控"}
CONVERSION_MARKERS = {"转化", "成交", "获客", "催单", "跟进", "询盘", "线索", "售后", "详情页"}
LABOR_MARKERS = {"人力", "人工", "自动化", "代替", "替代", "编排", "协同", "工作流"}
NARROW_MARKERS = {"外贸", "跨境", "详情页", "催单", "多维表格", "项目助理", "飞书", "企微", "销售"}
HIGH_TICKET_MARKERS = {"私有", "部署", "安全", "体检", "集成", "企业", "团队", "老板", "公司"}
CONSUMER_BROAD_MARKERS = {"自拍", "探店", "拍照", "人像", "出片", "补光", "女生", "女性"}
BROAD_MARKERS = {"内容", "自媒体", "运营", "表格", "办公", "电商"}
CONTENT_FLOW_MARKERS = {"教程", "资料", "合集", "模板", "提示词", "干货", "喂饭版", "收藏", "存图", "色卡"}
ENTRANCE_MARKERS = {"现成入口", "小程序", "现成工具", "一打开就能用", "打开就能用", "网址", "入口"}


FIELD_LABELS = [
    ("project_decision", "立项建议"),
    ("opportunity_type", "机会类型"),
    ("supply_state", "供给状态"),
    ("payer_role", "谁付钱"),
    ("acceptable_price_band", "价格带"),
    ("market_type", "市场类型"),
    ("commercial_value_level", "商业价值强弱"),
    ("commercial_value_shape", "商业价值形态"),
    ("economic_leverage", "经济杠杆"),
    ("why_now_product", "产品化理由"),
    ("efficiency_wedge", "效率楔子"),
    ("counter_evidence", "反证"),
    ("validation_plan", "验证计划"),
    ("kill_criteria", "kill 条件"),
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
        items = [text(item, "").strip() for item in value]
        items = [item for item in items if item]
        return " / ".join(items) if items else default
    if isinstance(value, dict):
        parts: list[str] = []
        for key, item in value.items():
            rendered = text(item, "")
            if rendered:
                parts.append(f"{key}: {rendered}")
        return " / ".join(parts) if parts else default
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



def get_nested(item: dict[str, Any], key: str) -> Any:
    if key in item:
        return item.get(key)
    for container_key in ["user_profile", "market", "feasibility"]:
        nested = item.get(container_key)
        if isinstance(nested, dict) and key in nested:
            return nested.get(key)
    return None



def _cluster_blob(cluster: dict[str, Any]) -> str:
    parts = [
        text(cluster.get("cluster_name")),
        text(cluster.get("target_people")),
        text(cluster.get("core_need")),
        text(cluster.get("trigger_scenarios")),
        text(cluster.get("existing_solutions")),
        text(cluster.get("solution_gaps")),
        text(cluster.get("evidence_comments")),
        text(cluster.get("evidence_gaps")),
        text(cluster.get("counter_evidence")),
        text(cluster.get("why_not_build")),
        text(cluster.get("delivery_shape") or get_nested(cluster, "delivery_shape")),
    ]
    return " ".join(part for part in parts if part).lower()



def _has_any(blob: str, markers: set[str]) -> bool:
    return any(marker.lower() in blob for marker in markers)



def _infer_payer_role(blob: str) -> str:
    if _has_any(blob, BOSS_PAY_MARKERS):
        return "老板付费"
    if _has_any(blob, TEAM_PAY_MARKERS):
        return "团队付费"
    if _has_any(blob, SELF_PAY_MARKERS):
        return "自己付费"
    if _has_any(blob, CONSUMER_SELF_PAY_MARKERS):
        return "自己付费"
    return ""



def _infer_economic_leverage(blob: str) -> str:
    if _has_any(blob, CONVERSION_MARKERS):
        return "提转化"
    if _has_any(blob, LABOR_MARKERS):
        return "替代人工"
    if _has_any(blob, ERROR_LEVERAGE_MARKERS):
        return "降错误"
    if _has_any(blob, TIME_LEVERAGE_MARKERS):
        return "省时间"
    return ""



def _infer_market_type(blob: str, payer_role: str, delivery_shape: str) -> str:
    has_narrow = _has_any(blob, NARROW_MARKERS)
    has_broad = _has_any(blob, BROAD_MARKERS) or _has_any(blob, CONSUMER_BROAD_MARKERS)
    has_high_ticket = _has_any(blob, HIGH_TICKET_MARKERS)
    if delivery_shape == "代做服务" and has_high_ticket:
        return "小市场高客单"
    if has_narrow:
        return "中市场中客单"
    if has_broad:
        if payer_role == "自己付费":
            return "大市场低客单"
        return "中市场中客单"
    if delivery_shape == "代做服务":
        return "中市场中客单"
    if payer_role in {"老板付费", "团队付费"}:
        return "中市场中客单"
    if payer_role == "自己付费":
        return "大市场低客单"
    return ""



def _infer_price_band(blob: str, payer_role: str, delivery_shape: str, market_type: str) -> str:
    if delivery_shape == "代做服务":
        if _has_any(blob, HIGH_TICKET_MARKERS) and market_type == "小市场高客单":
            return "1000+"
        return "199-999"
    if delivery_shape == "网页工具":
        if payer_role == "自己付费":
            return "9-39" if market_type == "大市场低客单" else "39-199"
        if payer_role in {"老板付费", "团队付费"}:
            return "39-199"
    if delivery_shape == "微信小程序":
        if payer_role == "自己付费":
            return "9-39"
        return "39-199"
    return ""



def _has_direct_service_intent(blob: str, route_coverage: dict[str, int]) -> bool:
    del route_coverage  # 预留参数，保持调用侧稳定
    direct_markers = ["代做", "代装", "上门", "私聊", "私我", "谁能帮我做", "帮我做", "求代做", "代做 报价", "外包 多少钱", "私我报价"]
    return any(word in blob for word in direct_markers)



def _has_red_ocean_pressure(blob: str) -> bool:
    explicit_pressure = _has_any(blob, RED_OCEAN_PRESSURE_MARKERS)
    tool_ready = _has_any(blob, TOOL_READY_MARKERS)
    service_package = _has_any(blob, SERVICE_PACKAGE_MARKERS)
    return explicit_pressure or (tool_ready and service_package)



def _infer_supply_state(blob: str, delivery_shape: str, has_solutions: bool, route_coverage: dict[str, int]) -> str:
    has_raw_supply = _has_any(blob, RAW_SUPPLY_MARKERS)
    has_mature_tool = _has_any(blob, MATURE_TOOL_MARKERS)
    has_service = _has_any(blob, SERVICE_MARKERS)
    has_efficiency_gap = _has_any(blob, EFFICIENCY_MARKERS)
    direct_service = _has_direct_service_intent(blob, route_coverage)
    red_ocean_pressure = _has_red_ocean_pressure(blob)
    if delivery_shape == "代做服务" or (has_service and direct_service):
        return "服务型供给"
    if not has_solutions and has_raw_supply:
        return "内容/帖子型供给"
    if not has_solutions:
        return "无明确供给"
    if has_raw_supply and not has_mature_tool:
        return "内容/帖子型供给"
    if has_mature_tool and (red_ocean_pressure or (not has_efficiency_gap and any(word in blob for word in ["会员", "值不值", "低价", "一日会员", "日卡", "24小时", "临时会员", "代开"]))):
        return "红海成熟供给"
    if has_mature_tool:
        return "通用工具已覆盖"
    if has_raw_supply:
        return "内容/帖子型供给"
    return "无明确供给"



def _infer_opportunity_type(blob: str, delivery_shape: str, supply_state: str, route_coverage: dict[str, int]) -> str:
    has_efficiency_gap = _has_any(blob, EFFICIENCY_MARKERS)
    has_service = _has_any(blob, SERVICE_MARKERS)
    direct_service = _has_direct_service_intent(blob, route_coverage)
    if delivery_shape == "代做服务" or (has_service and direct_service):
        return "代做先行"
    if supply_state in {"无明确供给", "内容/帖子型供给"}:
        return "有市场但没供应"
    if supply_state == "通用工具已覆盖" and has_efficiency_gap:
        return "有需求但供给低效"
    if supply_state in {"通用工具已覆盖", "红海成熟供给"}:
        return "成熟需求的效率升级"
    return ""



def _infer_why_now_product(opportunity_type: str, supply_state: str = "") -> str:
    if supply_state == "红海成熟供给" and opportunity_type == "成熟需求的效率升级":
        return "这条线不是空白市场，机会只剩在垂直场景、批量协同或人工精修协同上；泛化入口默认不占优。"
    mapping = {
        "有市场但没供应": "用户已经反复在问、在找、在抄，但当前供给还停留在教程、模板、帖子或评论区互助，值得把分散解法收敛成产品。",
        "有需求但供给低效": "现有方案不是没有，而是要反复搜索、复制粘贴或来回切工具；如果做成更短路径的入口，效率会明显提升。",
        "成熟需求的效率升级": "需求已被验证，机会不在发明新能力，而在把高频单点动作做得更顺手、更近入口。",
        "代做先行": "用户更像在买结果而不是买工具，先用服务承接真实需求，再从交付里抽象产品会更稳。",
    }
    return mapping.get(opportunity_type, "")



def _infer_efficiency_wedge(opportunity_type: str, delivery_shape: str, supply_state: str = "") -> str:
    if supply_state == "红海成熟供给" and opportunity_type == "成熟需求的效率升级":
        return "不要做通用换壳；只保留能把垂直类目、批量协同或人工精修协同明显做深的那一步。"
    if opportunity_type == "有市场但没供应":
        if delivery_shape == "微信小程序":
            return "把原本散落在帖子、模板和评论区里的步骤收敛到微信内一次即用的入口。"
        return "把分散在帖子、教程、模板包里的做法收敛成一个可复用入口，减少每次重新搜索和拼装。"
    if opportunity_type in {"有需求但供给低效", "成熟需求的效率升级"}:
        return "把现有解法里最费时、最容易出错、最需要来回切工具的那一步压缩成单点动作。"
    if opportunity_type == "代做先行":
        return "先把客户最怕折腾、最容易做错的步骤吃掉，用标准交付换取确定性。"
    return ""



def _infer_project_decision(evidence_level: str, opportunity_type: str, delivery_shape: str, route_coverage: dict[str, int], price_band: str, supply_state: str) -> str:
    trade_hits = route_coverage.get("交易", 0)
    if evidence_level == "放弃":
        return "放弃"
    if delivery_shape == "代做服务" or opportunity_type == "代做先行":
        return "先服务后产品"
    if supply_state == "红海成熟供给" and opportunity_type == "成熟需求的效率升级":
        return "先验证再立项"
    if evidence_level == "充分" and opportunity_type in {"有市场但没供应", "有需求但供给低效", "成熟需求的效率升级"}:
        if trade_hits > 0 or price_band in {"39-199", "199-999", "1000+"}:
            return "可立项"
    return "先验证再立项"



def _infer_mvp(delivery_shape: str, opportunity_type: str) -> str:
    if delivery_shape == "代做服务":
        return "先做表单收集 + 人工/半自动交付 + 标准报价页，验证是否有人愿意为一次性解决付费。"
    if delivery_shape == "微信小程序":
        return "先做一个微信内可直接打开的轻表单/生成器，只覆盖一个最短输入-输出闭环。"
    if opportunity_type == "有市场但没供应":
        return "先把分散在帖子/模板/评论区里的步骤收敛成单页工具，只做一个高频场景。"
    if opportunity_type in {"有需求但供给低效", "成熟需求的效率升级"}:
        return "先只做最费时/最容易出错的单点动作，验证能否显著缩短流程。"
    return ""



def _infer_validation_plan(delivery_shape: str, opportunity_type: str, supply_state: str = "") -> list[str]:
    if supply_state == "红海成熟供给" and opportunity_type == "成熟需求的效率升级":
        return [
            "先验证是否存在明确垂类、批量协同或人工精修协同切口，而不是继续做泛入口。",
            "如果用户主要还是拿它和低价工具/低价代做比价，就不继续做通用工具。",
        ]
    if delivery_shape == "代做服务" or opportunity_type == "代做先行":
        return [
            "先挂最小报价页，测试有没有咨询与成交。",
            "完成 5-10 单交付后，总结共性步骤，再判断是否值得工具化。",
        ]
    if opportunity_type == "有市场但没供应":
        return [
            "继续补 3-5 条直接求现成工具/求代做的证据，确认不是单纯求教程。",
            "验证用户是否愿意用结构化输入替代搜帖子、抄模板和翻评论区。",
        ]
    if opportunity_type in {"有需求但供给低效", "成熟需求的效率升级"}:
        return [
            "对比现有方案与 MVP 的步骤数、耗时和错误率，确认效率提升是否足够大。",
            "验证用户是否愿意为更短路径、更近入口或更高准确率付费。",
        ]
    return []



def _infer_next_step(delivery_shape: str, opportunity_type: str, supply_state: str = "") -> str:
    if supply_state == "红海成熟供给" and opportunity_type == "成熟需求的效率升级":
        return "先收窄到一个高频垂类或批量协同环节，验证能否避开低价工具和低价代做的双向挤压。"
    if delivery_shape == "代做服务":
        return "先用报价页或表单测试真实咨询，再从交付里抽共性流程。"
    if opportunity_type == "有市场但没供应":
        return "先做一个只覆盖单场景的最小入口，验证用户是否愿意用结构化工具替代搜帖子和抄模板。"
    if opportunity_type in {"有需求但供给低效", "成熟需求的效率升级"}:
        return "先对现有方案最费时的一步做最小替代，验证是否真能明显更快、更省心。"
    return ""



def _infer_commercial_value_shape(
    blob: str,
    delivery_shape: str,
    payer_role: str,
    market_type: str,
    opportunity_type: str,
    supply_state: str,
) -> str:
    if delivery_shape == "代做服务" or opportunity_type == "代做先行":
        return "服务先行"
    if supply_state == "红海成熟供给":
        return "红海挤压"
    if delivery_shape == "微信小程序" and payer_role == "自己付费" and market_type == "大市场低客单":
        return "小程序入口"
    if (
        supply_state in {"无明确供给", "内容/帖子型供给"}
        and _has_any(blob, CONTENT_FLOW_MARKERS)
        and not (_has_any(blob, ENTRANCE_MARKERS) or _has_any(blob, SERVICE_MARKERS))
    ):
        return "内容导流"
    if delivery_shape in {"网页工具", "微信小程序"}:
        return "轻工具"
    return "待验证"


COMMERCIAL_VALUE_LEVEL_SCORE = {
    "放弃": -3,
    "蓝海假设": 0,
    "待验证": 1,
    "充分": 2,
}


def _infer_commercial_value_level(
    evidence_level: str,
    project_decision: str,
    opportunity_type: str,
    supply_state: str,
    payer_role: str,
    market_type: str,
    acceptable_price_band: str,
    commercial_value_shape: str,
) -> str:
    score = 1
    score += COMMERCIAL_VALUE_LEVEL_SCORE.get(evidence_level, 0)

    if project_decision == "可立项":
        score += 1
    elif project_decision == "先服务后产品":
        score += 1
    elif project_decision == "放弃":
        score -= 3

    if opportunity_type in {"有市场但没供应", "有需求但供给低效"}:
        score += 1

    if payer_role in {"老板付费", "团队付费"}:
        score += 1
    elif payer_role == "自己付费" and market_type == "大市场低客单":
        score -= 1

    if acceptable_price_band in {"39-199", "199-999", "1000+"}:
        score += 1

    if supply_state == "红海成熟供给":
        score -= 2

    if commercial_value_shape in {"内容导流", "红海挤压"}:
        score -= 1

    if score <= 0:
        return "弱"
    if score <= 3:
        return "中"
    if score <= 5:
        return "中强"
    return "强"


def _infer_counter_evidence(opportunity_type: str, supply_state: str) -> tuple[list[str], str]:
    if opportunity_type == "有市场但没供应":
        return (
            ["评论里可能更多是在求教程/求资料，不一定等于愿意为独立产品付费。"],
            "如果补证据后发现用户真正想要的是教程、模板或社群资料，而不是稳定工具入口，这条线更适合内容获客，不适合单独立项。",
        )
    if opportunity_type in {"有需求但供给低效", "成熟需求的效率升级"}:
        extra = "现有通用工具已经能覆盖大半需求，差异化如果只剩换壳，很容易被吞掉。"
        why_not = "如果产品化后只是把现有工具重新包一层，但没有明显更短的路径、更近的入口或更高的准确率，就不值得做。"
        if supply_state == "红海成熟供给":
            extra = "同一场景里如果既有低价工具又有低价到中价服务套餐，泛 SaaS 很容易被双向挤压。"
            why_not = "如果这条线同时被低价工具和低价服务占住，而产品又没有明确垂类、批量协同或人工精修协同优势，就不值得做。"
        return (
            [extra],
            why_not,
        )
    if opportunity_type == "代做先行":
        return (
            ["这类需求可能更适合服务交付，标准化不足时很难直接做成低成本产品。"],
            "如果每单都依赖大量人工判断、审美或配置，先做服务比先做产品更稳；过早产品化会把交付难点藏起来。",
        )
    return ([], "")



def _infer_kill_criteria(opportunity_type: str) -> list[str]:
    common = ["补搜后仍只有围观/求教程，没有直接求助或付费信号，就降级或放弃。"]
    if opportunity_type == "有市场但没供应":
        common.append("验证后如果用户更想要资料包，而不是稳定可复用的入口，不继续做工具。")
    elif opportunity_type in {"有需求但供给低效", "成熟需求的效率升级"}:
        common.append("如果和现有通用工具相比，不能显著减少步骤、时间或错误率，就不继续做。")
    elif opportunity_type == "代做先行":
        common.append("如果询盘不少但交付高度定制、无法抽出共性流程，就停在服务，不急着产品化。")
    return common



def completion_status(cluster: dict[str, Any]) -> dict[str, Any]:
    present: list[str] = []
    missing: list[str] = []
    for key, label in FIELD_LABELS:
        if key in {"payer_role", "acceptable_price_band", "market_type", "economic_leverage"}:
            value = get_nested(cluster, key)
        else:
            value = cluster.get(key)
        if key == "counter_evidence" and not has_meaningful_value(value):
            value = cluster.get("why_not_build")
        if has_meaningful_value(value):
            present.append(label)
        else:
            missing.append(label)
    total = len(FIELD_LABELS)
    filled = len(present)
    ratio = round(filled / total, 4) if total else 0.0
    return {
        "filled": filled,
        "total": total,
        "ratio": ratio,
        "present_fields": present,
        "missing_fields": missing,
    }



def enrich_cluster(
    cluster: dict[str, Any],
    *,
    route_coverage: dict[str, int] | None = None,
    support_lead_count: int = 0,
    support_seed_keywords: list[str] | None = None,
) -> dict[str, Any]:
    enriched = dict(cluster)
    inferred_fields: list[str] = []
    route_coverage = route_coverage or {}
    support_seed_keywords = support_seed_keywords or []
    if support_seed_keywords and not has_meaningful_value(enriched.get("support_seed_keywords")):
        enriched["support_seed_keywords"] = support_seed_keywords

    blob = _cluster_blob(enriched)
    delivery_shape = text(enriched.get("delivery_shape") or get_nested(enriched, "delivery_shape"))
    evidence_level = text(enriched.get("evidence_level"))
    has_solutions = has_meaningful_value(enriched.get("existing_solutions"))

    payer_role = text(get_nested(enriched, "payer_role"))
    if not payer_role:
        inferred = _infer_payer_role(blob)
        if inferred:
            enriched["payer_role"] = inferred
            inferred_fields.append("payer_role")
            payer_role = inferred

    economic_leverage = text(get_nested(enriched, "economic_leverage"))
    if not economic_leverage:
        inferred = _infer_economic_leverage(blob)
        if inferred:
            enriched["economic_leverage"] = inferred
            inferred_fields.append("economic_leverage")
            economic_leverage = inferred

    market_type = text(get_nested(enriched, "market_type"))
    if not market_type:
        inferred = _infer_market_type(blob, payer_role, delivery_shape)
        if inferred:
            enriched["market_type"] = inferred
            inferred_fields.append("market_type")
            market_type = inferred

    acceptable_price_band = text(get_nested(enriched, "acceptable_price_band"))
    if not acceptable_price_band:
        inferred = _infer_price_band(blob, payer_role, delivery_shape, market_type)
        if inferred:
            enriched["acceptable_price_band"] = inferred
            inferred_fields.append("acceptable_price_band")
            acceptable_price_band = inferred

    supply_state = text(enriched.get("supply_state"))
    inferred_supply_state = _infer_supply_state(blob, delivery_shape, has_solutions, route_coverage)
    if inferred_supply_state and (not supply_state or (supply_state == "通用工具已覆盖" and inferred_supply_state == "红海成熟供给")):
        if supply_state != inferred_supply_state:
            enriched["supply_state"] = inferred_supply_state
            inferred_fields.append("supply_state")
            supply_state = inferred_supply_state

    opportunity_type = text(enriched.get("opportunity_type"))
    inferred_opportunity_type = _infer_opportunity_type(blob, delivery_shape, supply_state, route_coverage)
    if inferred_opportunity_type and (
        not opportunity_type
        or (supply_state == "红海成熟供给" and opportunity_type == "有需求但供给低效" and inferred_opportunity_type != opportunity_type)
    ):
        enriched["opportunity_type"] = inferred_opportunity_type
        inferred_fields.append("opportunity_type")
        opportunity_type = inferred_opportunity_type

    why_now_product = text(enriched.get("why_now_product"))
    inferred_why_now = _infer_why_now_product(opportunity_type, supply_state)
    needs_red_ocean_why_now = supply_state == "红海成熟供给" and "垂直" not in why_now_product and "泛化入口默认不占优" not in why_now_product
    if inferred_why_now and (not why_now_product or needs_red_ocean_why_now):
        enriched["why_now_product"] = inferred_why_now
        inferred_fields.append("why_now_product")

    efficiency_wedge = text(enriched.get("efficiency_wedge"))
    inferred_wedge = _infer_efficiency_wedge(opportunity_type, delivery_shape, supply_state)
    needs_red_ocean_wedge = supply_state == "红海成熟供给" and "通用换壳" not in efficiency_wedge and "垂直类目" not in efficiency_wedge
    if inferred_wedge and (not efficiency_wedge or needs_red_ocean_wedge):
        enriched["efficiency_wedge"] = inferred_wedge
        inferred_fields.append("efficiency_wedge")

    project_decision = text(enriched.get("project_decision"))
    inferred_project_decision = _infer_project_decision(evidence_level, opportunity_type, delivery_shape, route_coverage, acceptable_price_band, supply_state)
    if inferred_project_decision and (
        not project_decision
        or (supply_state == "红海成熟供给" and project_decision == "可立项" and inferred_project_decision != project_decision)
    ):
        enriched["project_decision"] = inferred_project_decision
        inferred_fields.append("project_decision")
        project_decision = inferred_project_decision

    commercial_value_shape = text(enriched.get("commercial_value_shape"))
    inferred_value_shape = _infer_commercial_value_shape(
        blob,
        delivery_shape,
        payer_role,
        market_type,
        opportunity_type,
        supply_state,
    )
    needs_shape_refresh = (
        (delivery_shape == "代做服务" and commercial_value_shape != "服务先行")
        or (supply_state == "红海成熟供给" and commercial_value_shape != "红海挤压")
    )
    if inferred_value_shape and (not commercial_value_shape or needs_shape_refresh):
        enriched["commercial_value_shape"] = inferred_value_shape
        inferred_fields.append("commercial_value_shape")
        commercial_value_shape = inferred_value_shape

    commercial_value_level = text(enriched.get("commercial_value_level"))
    inferred_value_level = _infer_commercial_value_level(
        evidence_level,
        project_decision,
        opportunity_type,
        supply_state,
        payer_role,
        market_type,
        acceptable_price_band,
        commercial_value_shape,
    )
    needs_level_refresh = supply_state == "红海成熟供给" and commercial_value_level in {"中强", "强"}
    if inferred_value_level and (not commercial_value_level or needs_level_refresh):
        enriched["commercial_value_level"] = inferred_value_level
        inferred_fields.append("commercial_value_level")

    mvp_hypothesis = text(enriched.get("mvp_hypothesis"))
    if not mvp_hypothesis:
        inferred = _infer_mvp(delivery_shape, opportunity_type)
        if inferred:
            enriched["mvp_hypothesis"] = inferred
            inferred_fields.append("mvp_hypothesis")

    existing_validation_plan = ensure_list(enriched.get("validation_plan"))
    existing_validation_text = text(existing_validation_plan)
    inferred_plan = _infer_validation_plan(delivery_shape, opportunity_type, supply_state)
    needs_red_ocean_validation = supply_state == "红海成熟供给" and "低价工具" not in existing_validation_text and "垂类" not in existing_validation_text
    if inferred_plan and (not has_meaningful_value(enriched.get("validation_plan")) or needs_red_ocean_validation):
        enriched["validation_plan"] = inferred_plan
        inferred_fields.append("validation_plan")

    next_step = text(enriched.get("next_step"))
    inferred_next_step = _infer_next_step(delivery_shape, opportunity_type, supply_state)
    needs_red_ocean_next_step = supply_state == "红海成熟供给" and "双向挤压" not in next_step and "垂类" not in next_step
    if inferred_next_step and (not next_step or needs_red_ocean_next_step):
        enriched["next_step"] = inferred_next_step
        inferred_fields.append("next_step")

    has_counter_evidence = has_meaningful_value(enriched.get("counter_evidence")) or has_meaningful_value(enriched.get("why_not_build"))
    inferred_counter, inferred_why_not = _infer_counter_evidence(opportunity_type, supply_state)
    existing_counter_text = text(enriched.get("counter_evidence"))
    existing_why_not = text(enriched.get("why_not_build"))
    needs_red_ocean_refresh = supply_state == "红海成熟供给" and "双向挤压" not in f"{existing_counter_text} {existing_why_not}"
    if (not has_counter_evidence or needs_red_ocean_refresh) and inferred_counter:
        existing_counter = ensure_list(enriched.get("counter_evidence"))
        merged_counter = [text(item) for item in existing_counter if text(item)]
        for item in inferred_counter:
            if item not in merged_counter:
                merged_counter.append(item)
        enriched["counter_evidence"] = merged_counter
        inferred_fields.append("counter_evidence")
    if (not has_counter_evidence or needs_red_ocean_refresh) and inferred_why_not:
        enriched["why_not_build"] = inferred_why_not
        inferred_fields.append("why_not_build")

    if not has_meaningful_value(enriched.get("kill_criteria")):
        inferred_kill = _infer_kill_criteria(opportunity_type)
        if inferred_kill:
            enriched["kill_criteria"] = inferred_kill
            inferred_fields.append("kill_criteria")

    completion = completion_status(enriched)
    enriched["_field_completion"] = completion
    enriched["_inferred_fields"] = inferred_fields
    if support_lead_count and not has_meaningful_value(enriched.get("support_lead_count")):
        enriched["support_lead_count"] = support_lead_count
    return enriched
