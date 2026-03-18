#!/usr/bin/env python3
"""Infer interaction intent, resolution stage, and interaction-aware scoring for XHS leads/clusters."""

from __future__ import annotations

from collections import Counter
from typing import Any

REQUEST_MARKERS = {
    "怎么办",
    "怎么做",
    "怎么弄",
    "求推荐",
    "求助",
    "求一个",
    "有没有",
    "谁能帮",
    "能不能",
    "同求",
}
TUTORIAL_MARKERS = {
    "教程",
    "手把手",
    "喂饭",
    "步骤",
    "全流程",
    "方法",
    "入门",
    "跟着做",
    "详细步骤",
    "实操",
    "如何",
    "分享",
}
TOOL_REVIEW_MARKERS = {
    "替代",
    "测评",
    "避坑",
    "值不值",
    "好用",
    "太香了",
    "插件",
    "软件",
    "工具",
    "工作流",
    "自动化",
}
RESOURCE_MARKERS = {
    "模板",
    "合集",
    "提示词",
    "色卡",
    "资料",
    "汇总",
    "话术",
    "脚本",
    "清单",
    "收藏",
    "备注卡",
}
SHOWCASE_MARKERS = {
    "案例",
    "实战",
    "效果",
    "爆款",
    "打造",
    "自动生成",
    "直出",
    "揭秘",
    "接了",
    "一周",
    "前后",
    "演示",
}
SERVICE_MARKERS = {
    "代做",
    "接单",
    "报价",
    "私我",
    "收费",
    "部署",
    "接稿",
    "外包",
    "定制",
    "恰饭",
}
OPINION_MARKERS = {
    "为什么",
    "是不是",
    "真相",
    "底层",
    "本质",
    "观点",
    "创业就是",
    "离谱",
}

LEARN_COMMENT_MARKERS = {
    "详细步骤",
    "求步骤",
    "教程",
    "想跟着做",
    "分享",
    "提示词",
    "操作步骤",
    "怎么做",
    "怎么弄",
    "翻牌",
}
PROBLEM_COMMENT_MARKERS = {
    "同求",
    "我也",
    "需要",
    "想要",
    "有没有现成",
    "求一个",
    "求推荐",
    "求工具",
    "不会配置",
    "太麻烦",
    "麻烦",
    "能不能做",
    "能不能直接",
    "报错",
    "失败",
    "没写入",
    "写入失败",
    "系统取消",
    "取消工作流",
    "超时",
    "失灵",
    "不稳定",
    "识别不清晰",
    "识别不准",
    "字丑",
}
TOOL_COMMENT_MARKERS = {
    "什么软件",
    "哪个软件",
    "什么app",
    "wps",
    "飞书",
    "插件",
    "工具",
    "替代",
    "软件",
    "扫描王",
    "全能扫描王",
    "白描",
}
TRADE_COMMENT_MARKERS = {
    "多少钱",
    "收费",
    "会员",
    "代开",
    "报价",
    "值不值",
    "代做",
    "私你",
    "私我",
    "价格",
    "日卡",
    "一日会员",
    "临时会员",
    "自动续费",
}

SERVICE_PAYMENT_COMMENT_MARKERS = {
    "多少钱",
    "收费",
    "报价",
    "代做",
    "私你",
    "私我",
    "能代做吗",
    "帮我做",
    "直接帮我弄",
    "私聊",
    "打包",
    "套餐",
}

PRICE_SENSITIVITY_COMMENT_MARKERS = {
    "会员",
    "代开",
    "值不值",
    "价格",
    "日卡",
    "一日会员",
    "临时会员",
    "自动续费",
    "太贵",
    "导出来要会员",
}
CHEER_COMMENT_MARKERS = {
    "好厉害",
    "太牛",
    "赞",
    "真方便",
    "干货",
    "羡慕",
    "真好看",
    "不赖",
    "可爱",
    "笑哭",
    "飞吻",
    "好用",
}
FRICTION_COMMENT_MARKERS = {
    "跑不起来",
    "跑不通",
    "不会配置",
    "配不起来",
    "不会弄",
    "学不会",
    "做不出来",
    "卡在",
    "卡住",
    "太麻烦",
    "麻烦",
    "步骤多",
    "步骤太多",
    "折腾",
    "门槛高",
    "失败",
    "不稳定",
    "不会用",
    "报错",
    "没写入",
    "写入失败",
    "运行失败",
    "系统取消",
    "取消工作流",
    "超时",
    "失灵",
    "识别不清晰",
    "识别不准",
    "字丑",
}
READYMADE_COMMENT_MARKERS = {
    "有没有现成",
    "现成工具",
    "现成入口",
    "一键",
    "直接能用",
    "能不能直接",
    "能不能做成",
    "什么软件",
    "哪个软件",
    "什么app",
    "哪个app",
    "哪个工具",
    "有没有替代",
    "替代",
    "开会员",
    "值不值",
}
PAID_COMMENT_MARKERS = SERVICE_PAYMENT_COMMENT_MARKERS | {
    "私信",
    "报价多少",
}
EFFICIENCY_PAIN_MARKERS = {
    "太麻烦",
    "麻烦",
    "不会配置",
    "配不起来",
    "跑不起来",
    "卡住",
    "卡在",
    "复制粘贴",
    "来回切",
    "多工具",
    "步骤多",
    "折腾",
    "识别不准",
    "识别不清晰",
    "字丑",
    "出错",
    "错误率",
    "重新找",
    "翻收藏夹",
    "翻聊天记录",
    "没入口",
    "校对",
    "人工校对",
    "手动调整",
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
VERTICAL_DEFENSE_MARKERS = {
    "垂类",
    "sku",
    "批量生产",
    "批量导入导出",
    "素材管理",
    "人工精修",
    "精修",
    "风格一致性",
    "平台审核",
    "合规",
}

ARCHETYPE_ORDER = [
    "求助帖",
    "服务/接单帖",
    "工具测评/替代帖",
    "资源/模板帖",
    "教程/方法帖",
    "案例/效果展示帖",
    "观点/热点帖",
]
RESOLUTION_STAGE_ORDER = [
    "代做付费",
    "现成入口",
    "跟做卡点",
    "纯学习",
    "围观夸赞",
    "混合待判",
]
TUTORIALISH_ARCHETYPES = {"教程/方法帖", "资源/模板帖", "案例/效果展示帖"}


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
        return " ".join(item for item in (text(v) for v in value) if item)
    if isinstance(value, dict):
        return " ".join(rendered for rendered in (text(v) for v in value.values()) if rendered)
    return str(value)



def _lower(value: Any) -> str:
    return text(value).lower()



def _numeric(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    return 0.0



def _clamp(value: float, low: float = 0.0, high: float = 10.0) -> float:
    return max(low, min(high, value))



def _match_count(blob: str, markers: set[str]) -> int:
    return sum(1 for marker in markers if marker.lower() in blob)



def _comments_blob(item: dict[str, Any]) -> str:
    return _lower(item.get("comment_resonance"))



def _content_blob(item: dict[str, Any]) -> str:
    parts = [
        _lower(item.get("title")),
        _lower(item.get("need_summary")),
        _lower(item.get("content_quote")),
        _lower(item.get("comment_resonance")),
        _lower(item.get("price_signal")),
        _lower(item.get("negative_signal")),
        _lower(item.get("solution_signal")),
        _lower(item.get("raw_supply_signal")),
    ]
    return " ".join(part for part in parts if part)



def _archetype_blob(item: dict[str, Any]) -> str:
    parts = [
        _lower(item.get("title")),
        _lower(item.get("need_summary")),
        _lower(item.get("content_quote")),
        _lower(item.get("price_signal")),
        _lower(item.get("negative_signal")),
        _lower(item.get("solution_signal")),
        _lower(item.get("raw_supply_signal")),
    ]
    return " ".join(part for part in parts if part)



def _cluster_blob(cluster: dict[str, Any]) -> str:
    parts = [
        _lower(cluster.get("cluster_name")),
        _lower(cluster.get("target_people")),
        _lower(cluster.get("core_need")),
        _lower(cluster.get("trigger_scenarios")),
        _lower(cluster.get("evidence_comments")),
        _lower(cluster.get("solution_gaps")),
        _lower(cluster.get("existing_solutions")),
        _lower(cluster.get("why_now")),
        _lower(cluster.get("why_now_product")),
        _lower(cluster.get("efficiency_wedge")),
    ]
    return " ".join(part for part in parts if part)



def _get_cluster_field(cluster: dict[str, Any], key: str) -> Any:
    if key in cluster:
        return cluster.get(key)
    for container_key in ["user_profile", "market", "feasibility"]:
        nested = cluster.get(container_key)
        if isinstance(nested, dict) and key in nested:
            return nested.get(key)
    return None



def infer_post_archetype(item: dict[str, Any]) -> str:
    title_blob = _lower(item.get("title"))
    blob = _archetype_blob(item)
    scores = {
        "求助帖": _match_count(title_blob, REQUEST_MARKERS) * 3 + _match_count(blob, REQUEST_MARKERS),
        "服务/接单帖": _match_count(title_blob, SERVICE_MARKERS) * 3 + _match_count(blob, SERVICE_MARKERS),
        "工具测评/替代帖": _match_count(title_blob, TOOL_REVIEW_MARKERS) * 2 + _match_count(blob, TOOL_REVIEW_MARKERS),
        "资源/模板帖": _match_count(title_blob, RESOURCE_MARKERS) * 3 + _match_count(blob, RESOURCE_MARKERS),
        "教程/方法帖": _match_count(title_blob, TUTORIAL_MARKERS) * 3 + _match_count(blob, TUTORIAL_MARKERS),
        "案例/效果展示帖": _match_count(title_blob, SHOWCASE_MARKERS) * 2 + _match_count(blob, SHOWCASE_MARKERS),
        "观点/热点帖": _match_count(title_blob, OPINION_MARKERS) * 2 + _match_count(blob, OPINION_MARKERS),
    }
    best = max(scores.values()) if scores else 0
    if best <= 0:
        return "案例/效果展示帖"
    for name in ARCHETYPE_ORDER:
        if scores.get(name, 0) == best:
            return name
    return "案例/效果展示帖"



def infer_comment_intent(item: dict[str, Any]) -> str:
    blob = _comments_blob(item)
    if not blob:
        return "评论偏少"
    scores = {
        "学习跟做": _match_count(blob, LEARN_COMMENT_MARKERS),
        "问题求助": _match_count(blob, PROBLEM_COMMENT_MARKERS),
        "替代决策": _match_count(blob, TOOL_COMMENT_MARKERS),
        "交易询价": _match_count(blob, TRADE_COMMENT_MARKERS),
        "围观夸赞": _match_count(blob, CHEER_COMMENT_MARKERS),
    }
    best = max(scores.values()) if scores else 0
    if best <= 0:
        comments = int(item.get("comments") or 0)
        if comments <= 1:
            return "评论偏少"
        return "混合"
    priority = ["交易询价", "问题求助", "替代决策", "学习跟做", "围观夸赞"]
    for name in priority:
        if scores.get(name, 0) == best:
            return name
    return "混合"



def infer_interaction_bias(post_archetype: str, comment_intent: str) -> str:
    if comment_intent == "交易询价":
        return "服务询单型"
    if comment_intent == "问题求助":
        return "求助聚集型"
    if comment_intent == "替代决策":
        return "替代决策型"
    if comment_intent == "学习跟做":
        return "内容传播型"
    mapping = {
        "求助帖": "求助聚集型",
        "教程/方法帖": "内容传播型",
        "工具测评/替代帖": "替代决策型",
        "资源/模板帖": "资源领取型",
        "案例/效果展示帖": "效果围观型",
        "服务/接单帖": "服务询单型",
        "观点/热点帖": "争议热闹型",
    }
    return mapping.get(post_archetype, "混合型")



def infer_product_signal_strength(post_archetype: str, comment_intent: str, item: dict[str, Any]) -> str:
    comments = int(item.get("comments") or 0)
    if comment_intent == "交易询价":
        return "强"
    if comment_intent in {"问题求助", "替代决策"} and comments >= 3:
        return "中强"
    if comment_intent in {"问题求助", "替代决策"}:
        return "中"
    if post_archetype in TUTORIALISH_ARCHETYPES and comment_intent in {"学习跟做", "围观夸赞", "评论偏少"}:
        return "弱"
    if comments <= 1:
        return "弱"
    return "中"



def infer_resolution_stage(item: dict[str, Any], post_archetype: str, comment_intent: str) -> str:
    blob = _comments_blob(item)
    paid_hits = _match_count(blob, PAID_COMMENT_MARKERS)
    price_hits = _match_count(blob, PRICE_SENSITIVITY_COMMENT_MARKERS)
    ready_hits = _match_count(blob, READYMADE_COMMENT_MARKERS)
    friction_hits = _match_count(blob, FRICTION_COMMENT_MARKERS)
    learn_hits = _match_count(blob, LEARN_COMMENT_MARKERS)
    cheer_hits = _match_count(blob, CHEER_COMMENT_MARKERS)

    if paid_hits > 0:
        return "代做付费"
    if ready_hits > 0 or comment_intent == "替代决策":
        return "现成入口"
    if friction_hits > 0:
        return "跟做卡点"
    if price_hits > 0:
        if post_archetype in TUTORIALISH_ARCHETYPES:
            return "跟做卡点"
        return "现成入口"
    if comment_intent == "交易询价":
        return "现成入口"
    if comment_intent == "问题求助":
        if post_archetype in TUTORIALISH_ARCHETYPES or learn_hits > 0:
            return "跟做卡点"
        return "现成入口"
    if learn_hits > 0 or comment_intent == "学习跟做":
        return "纯学习"
    if cheer_hits > 0 or comment_intent == "围观夸赞":
        return "围观夸赞"
    if comment_intent == "评论偏少":
        return "混合待判"
    return "混合待判"



def _likes_meaning(post_archetype: str) -> str:
    mapping = {
        "求助帖": "更多表示问题共鸣，不等于愿意付费。",
        "教程/方法帖": "更多表示内容认同/觉得讲得好，不等于要买工具。",
        "工具测评/替代帖": "更多表示对某个方案的认同，价值不如评论里的替代与吐槽。",
        "资源/模板帖": "更多表示资源有用或值得先记住，本身偏弱信号。",
        "案例/效果展示帖": "更多表示羡慕效果或觉得厉害，容易高赞低需求。",
        "服务/接单帖": "更多表示对作者信任或案例认可，弱于评论询价。",
        "观点/热点帖": "更多表示态度认同，商业含义最弱。",
    }
    return mapping.get(post_archetype, "更多表示内容认同，单独看商业含义较弱。")



def _comments_meaning(comment_intent: str) -> str:
    mapping = {
        "学习跟做": "评论更偏学习/求步骤，说明内容价值高，但不自动等于产品需求。",
        "问题求助": "评论里已经出现重复问题或求现成方案，这比点赞更接近真实需求。",
        "替代决策": "评论在比较软件/方案，说明用户在做替代决策，适合看价格和槽点。",
        "交易询价": "评论已经触到报价/收费/代做，交易意图明显高于普通教程帖。",
        "围观夸赞": "评论更多是赞叹和围观，公开需求强度偏弱。",
        "评论偏少": "公开评论过少，不能仅靠评论判断需求强弱。",
        "混合": "评论意图混杂，需要结合正文和替代方案一起判断。",
    }
    return mapping.get(comment_intent, "评论能帮助分辨学习需求和产品需求。")



def _collects_meaning(post_archetype: str) -> str:
    mapping = {
        "求助帖": "更多表示这个问题会反复遇到，用户想回头看答案。",
        "教程/方法帖": "更多表示以后再学/再抄步骤，高收藏不等于高付费。",
        "工具测评/替代帖": "更多表示用户把它当候选方案清单，决策价值比点赞高。",
        "资源/模板帖": "更多表示资源/模板以后还会用，能证明重复需求存在。",
        "案例/效果展示帖": "更多表示以后参考效果或灵感，不等于购买。",
        "服务/接单帖": "更多表示回头可能联系，不能被低公开评论误杀。",
        "观点/热点帖": "更多表示回头看观点，不等于真实需求。",
    }
    return mapping.get(post_archetype, "收藏通常比点赞更有用，但仍要分清是以后学还是以后用。")



def _shares_meaning() -> str:
    return "当前未稳定采集转发数；如正文/评论出现“发给同事/老板/客户”等，可当弱传播代理，不直接当交易信号。"



def infer_interaction_takeaway(post_archetype: str, comment_intent: str, signal_strength: str) -> str:
    if post_archetype in TUTORIALISH_ARCHETYPES and signal_strength == "弱":
        return "这条更像内容消费/资料留存，不要把高收藏直接当成产品需求。"
    if comment_intent == "问题求助":
        return "这条评论里已经开始出现真实求助，价值明显高于纯夸赞高赞帖。"
    if comment_intent == "替代决策":
        return "这条更适合拿来判断现有方案哪里贵、哪里麻烦，而不是看绝对热度。"
    if comment_intent == "交易询价":
        return "这条已经接近交易信号，公开热度不高也不能轻易降权。"
    if post_archetype == "服务/接单帖":
        return "服务型帖子很多意向会转私聊，公开互动低不代表没有成交价值。"
    return "这条互动更适合做意图解释，不适合直接折算成统一热度分。"



def infer_interaction_risk(post_archetype: str, comment_intent: str) -> str:
    if post_archetype == "教程/方法帖":
        return "最容易把教程热度误判成工具需求。"
    if post_archetype == "资源/模板帖":
        return "最容易把“求模板/求资料”误判成产品付费意图。"
    if post_archetype == "案例/效果展示帖":
        return "最容易出现高赞低商业意图。"
    if post_archetype == "服务/接单帖":
        return "公开互动偏低时，容易误杀真实询单。"
    if post_archetype == "观点/热点帖":
        return "互动容易被情绪传播放大，商业判断价值最低。"
    if comment_intent == "围观夸赞":
        return "围观型评论偏多，不能据此抬高立项结论。"
    return "要结合帖型再解释互动，不能横向直接比热度。"



def infer_resolution_takeaway(stage: str, post_archetype: str) -> str:
    if stage == "纯学习":
        return "这条评论更像想学会/想抄步骤，只能弱提需求，不能直接抬付费。"
    if stage == "跟做卡点":
        return "这条评论已经从“想学”升级成“做不出来/太麻烦”，应优先抬痛点分。"
    if stage == "现成入口":
        return "这条评论已经在找现成工具/一键入口，说明用户想绕过折腾，可同步抬需求和付费。"
    if stage == "代做付费":
        return "这条评论已经触到报价/代做/收费，属于最强付费信号。"
    if stage == "围观夸赞":
        return "这条评论更像围观和认可，不宜据此抬高商业判断。"
    if post_archetype in TUTORIALISH_ARCHETYPES:
        return "这条还需要继续分辨是学习、卡点，还是已经转向要现成入口。"
    return "这条评论意图还不够明确，需要继续补更多上下文。"



def _signal_factor(signal_strength: str) -> float:
    return {
        "弱": 0.85,
        "中": 1.0,
        "中强": 1.1,
        "强": 1.2,
    }.get(signal_strength, 1.0)



def infer_lead_score_bias(stage: str, signal_strength: str, post_archetype: str) -> dict[str, float]:
    base = {
        "纯学习": {"demand": 3.2, "pain": 2.0, "pay": 1.0},
        "跟做卡点": {"demand": 6.2, "pain": 7.2, "pay": 4.2},
        "现成入口": {"demand": 7.3, "pain": 6.4, "pay": 6.5},
        "代做付费": {"demand": 7.8, "pain": 6.8, "pay": 8.6},
        "围观夸赞": {"demand": 1.8, "pain": 1.0, "pay": 0.6},
        "混合待判": {"demand": 4.0, "pain": 3.6, "pay": 2.8},
    }.get(stage, {"demand": 4.0, "pain": 3.6, "pay": 2.8})
    factor = _signal_factor(signal_strength)
    scored = {key: _clamp(value * factor) for key, value in base.items()}
    if post_archetype in TUTORIALISH_ARCHETYPES and stage == "纯学习":
        scored["demand"] = _clamp(scored["demand"] - 0.3)
        scored["pay"] = _clamp(scored["pay"] - 0.5)
    if post_archetype == "服务/接单帖" and stage == "代做付费":
        scored["pay"] = _clamp(scored["pay"] + 0.4)
    if post_archetype == "求助帖" and stage in {"跟做卡点", "现成入口"}:
        scored["pain"] = _clamp(scored["pain"] + 0.4)
    return {key: round(value, 2) for key, value in scored.items()}



def annotate_lead_interaction(lead: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(lead)
    post_archetype = infer_post_archetype(enriched)
    comment_intent = infer_comment_intent(enriched)
    interaction_bias = infer_interaction_bias(post_archetype, comment_intent)
    signal_strength = infer_product_signal_strength(post_archetype, comment_intent, enriched)
    resolution_stage = infer_resolution_stage(enriched, post_archetype, comment_intent)
    score_bias = infer_lead_score_bias(resolution_stage, signal_strength, post_archetype)
    enriched.update(
        {
            "post_archetype": post_archetype,
            "comment_intent": comment_intent,
            "interaction_bias": interaction_bias,
            "product_signal_strength": signal_strength,
            "resolution_stage": resolution_stage,
            "resolution_takeaway": infer_resolution_takeaway(resolution_stage, post_archetype),
            "interaction_score_hint": {
                "demand": score_bias["demand"],
                "pain": score_bias["pain"],
                "pay": score_bias["pay"],
            },
            "engagement_intent": {
                "likes_meaning": _likes_meaning(post_archetype),
                "comments_meaning": _comments_meaning(comment_intent),
                "collects_meaning": _collects_meaning(post_archetype),
                "shares_meaning": _shares_meaning(),
            },
            "interaction_takeaway": infer_interaction_takeaway(post_archetype, comment_intent, signal_strength),
            "interaction_risk": infer_interaction_risk(post_archetype, comment_intent),
        }
    )
    return enriched



def _resolution_cluster_takeaway(stage_counter: Counter[str], dominant_archetype: str) -> str:
    dominant_stage = stage_counter.most_common(1)[0][0] if stage_counter else ""
    if dominant_stage == "纯学习":
        return "这个机会簇当前以“想学/想抄步骤”为主，只能弱提需求，不能直接抬付费。"
    if dominant_stage == "跟做卡点":
        return "这个机会簇已经出现明显的跟做卡点，优先抬 pain_score，再看是否继续升级成现成入口或代做。"
    if dominant_stage == "现成入口":
        return "这个机会簇已经从“想学”转向“要现成工具/一键入口”，可以同步抬高 demand_score 和 pay_score。"
    if dominant_stage == "代做付费":
        return "这个机会簇已经出现直接报价/代做/收费信号，公开热度不是重点，付费线索更关键。"
    if dominant_stage == "围观夸赞":
        return "这个机会簇当前主要是围观认可，商业判断仍应保持保守。"
    if dominant_archetype in TUTORIALISH_ARCHETYPES:
        return "这个机会簇还要继续拆：到底是纯学习、跟做卡住，还是已经开始找现成入口。"
    return "这个机会簇的解决意图还偏混合，建议继续补评论证据再拍板。"



def summarize_cluster_interaction(leads: list[dict[str, Any]]) -> dict[str, Any]:
    if not leads:
        return {
            "archetype_mix": [],
            "interaction_bias_mix": [],
            "product_signal_mix": [],
            "resolution_stage_mix": [],
            "cluster_interaction_takeaway": "-",
            "cluster_interaction_risk": "-",
            "cluster_resolution_takeaway": "-",
        }
    annotated = [annotate_lead_interaction(lead) for lead in leads]
    archetype_counter = Counter(text(item.get("post_archetype")) for item in annotated if text(item.get("post_archetype")))
    bias_counter = Counter(text(item.get("interaction_bias")) for item in annotated if text(item.get("interaction_bias")))
    signal_counter = Counter(text(item.get("product_signal_strength")) for item in annotated if text(item.get("product_signal_strength")))
    stage_counter = Counter(text(item.get("resolution_stage")) for item in annotated if text(item.get("resolution_stage")))
    dominant_archetype = archetype_counter.most_common(1)[0][0] if archetype_counter else ""
    dominant_bias = bias_counter.most_common(1)[0][0] if bias_counter else ""
    weak_like = signal_counter.get("弱", 0)
    medium_like = signal_counter.get("中", 0) + signal_counter.get("中强", 0) + signal_counter.get("强", 0)
    if dominant_archetype in TUTORIALISH_ARCHETYPES and weak_like >= medium_like:
        takeaway = "这个机会簇的互动主要来自教程/资源/案例型帖子，先把高收藏解释成“以后学/以后抄/以后参考”，不要直接当产品需求。"
    elif dominant_bias == "替代决策型":
        takeaway = "这个机会簇更适合拿现有方案、价格和槽点做判断，评论价值高于总热度。"
    elif dominant_bias == "求助聚集型":
        takeaway = "这个机会簇更像真实问题在聚集，优先看重复求助和“有没有现成工具”。"
    elif dominant_bias == "服务询单型":
        takeaway = "这个机会簇里公开热度不是重点，重点是有没有报价/私聊/代做信号。"
    else:
        takeaway = "这个机会簇的互动需要按帖型拆开理解，不宜直接汇总成单一热度分。"

    if dominant_archetype == "教程/方法帖":
        risk = "教程帖占比高，最容易把内容传播误判成产品需求。"
    elif dominant_archetype == "资源/模板帖":
        risk = "资源帖占比高，最容易把“求资料/求模板”误判成愿意买工具。"
    elif dominant_archetype == "案例/效果展示帖":
        risk = "案例帖占比高，容易出现高赞高收藏但商业意图偏弱。"
    elif dominant_archetype == "服务/接单帖":
        risk = "服务帖占比高时，公开互动偏低不能直接当低需求。"
    else:
        risk = "要优先看评论意图和帖型结构，不能只看互动总量。"

    return {
        "archetype_mix": [{"name": name, "count": count} for name, count in archetype_counter.most_common()],
        "interaction_bias_mix": [{"name": name, "count": count} for name, count in bias_counter.most_common()],
        "product_signal_mix": [{"name": name, "count": count} for name, count in signal_counter.most_common()],
        "resolution_stage_mix": [{"name": name, "count": count} for name, count in stage_counter.most_common()],
        "cluster_interaction_takeaway": takeaway,
        "cluster_interaction_risk": risk,
        "cluster_resolution_takeaway": _resolution_cluster_takeaway(stage_counter, dominant_archetype),
    }



def infer_cluster_scores(cluster: dict[str, Any], leads: list[dict[str, Any]]) -> dict[str, float]:
    annotated = [annotate_lead_interaction(lead) for lead in leads]
    support_count = len(annotated)
    evidence_comments_count = len(ensure_list(cluster.get("evidence_comments")))
    cluster_blob = _cluster_blob(cluster)

    stage_counter = Counter(text(item.get("resolution_stage")) for item in annotated if text(item.get("resolution_stage")))
    archetype_counter = Counter(text(item.get("post_archetype")) for item in annotated if text(item.get("post_archetype")))
    signal_counter = Counter(text(item.get("product_signal_strength")) for item in annotated if text(item.get("product_signal_strength")))

    stage_share = lambda name: (stage_counter.get(name, 0) / support_count) if support_count else 0.0
    dominant_archetype = archetype_counter.most_common(1)[0][0] if archetype_counter else ""
    weak_signal_dominant = signal_counter.get("弱", 0) >= signal_counter.get("中", 0) + signal_counter.get("中强", 0) + signal_counter.get("强", 0)

    lead_biases = [
        infer_lead_score_bias(
            text(item.get("resolution_stage")),
            text(item.get("product_signal_strength")),
            text(item.get("post_archetype")),
        )
        for item in annotated
    ]
    avg_demand = sum(bias["demand"] for bias in lead_biases) / len(lead_biases) if lead_biases else 4.0
    avg_pain = sum(bias["pain"] for bias in lead_biases) / len(lead_biases) if lead_biases else 3.8
    avg_pay = sum(bias["pay"] for bias in lead_biases) / len(lead_biases) if lead_biases else 3.0

    support_bonus = min(1.4, support_count * 0.35)
    comment_bonus = min(0.8, evidence_comments_count * 0.1)
    pain_hits = _match_count(cluster_blob, EFFICIENCY_PAIN_MARKERS)
    red_ocean_hits = _match_count(cluster_blob, RED_OCEAN_PRESSURE_MARKERS)
    defense_hits = _match_count(cluster_blob, VERTICAL_DEFENSE_MARKERS)

    opportunity_type = text(cluster.get("opportunity_type") or _get_cluster_field(cluster, "opportunity_type"))
    supply_state = text(cluster.get("supply_state") or _get_cluster_field(cluster, "supply_state"))
    delivery_shape = text(cluster.get("delivery_shape") or _get_cluster_field(cluster, "delivery_shape"))
    evidence_level = text(cluster.get("evidence_level"))
    payer_role = text(cluster.get("payer_role") or _get_cluster_field(cluster, "payer_role"))
    price_band = text(cluster.get("acceptable_price_band") or _get_cluster_field(cluster, "acceptable_price_band"))

    demand_score = avg_demand * 0.72 + 0.8 + support_bonus + comment_bonus
    demand_score += stage_share("现成入口") * 1.1
    demand_score += stage_share("代做付费") * 0.8
    demand_score += stage_share("跟做卡点") * 0.6
    if opportunity_type in {"有市场但没供应", "有需求但供给低效", "成熟需求的效率升级", "代做先行"}:
        demand_score += 0.6
    if dominant_archetype in TUTORIALISH_ARCHETYPES and weak_signal_dominant and stage_share("纯学习") + stage_share("围观夸赞") >= 0.5:
        demand_score -= 1.4
    if stage_share("围观夸赞") >= 0.4:
        demand_score -= 0.6
    if supply_state == "红海成熟供给" and red_ocean_hits > 0:
        demand_score -= min(1.2, red_ocean_hits * 0.3)

    pain_score = avg_pain * 0.7 + 0.6 + min(2.0, pain_hits * 0.35)
    pain_score += stage_share("跟做卡点") * 1.4
    pain_score += stage_share("现成入口") * 0.6
    if dominant_archetype in TUTORIALISH_ARCHETYPES and stage_share("纯学习") >= 0.5 and stage_share("跟做卡点") < 0.2:
        pain_score -= 1.2

    pay_score = avg_pay * 0.72 + 0.4
    pay_score += stage_share("代做付费") * 1.8
    pay_score += stage_share("现成入口") * 1.2
    pay_score += stage_share("跟做卡点") * 0.3
    if price_band == "1000+":
        pay_score += 2.0
    elif price_band == "199-999":
        pay_score += 1.6
    elif price_band == "39-199":
        pay_score += 1.0
    elif price_band == "9-39":
        pay_score += 0.4
    elif price_band == "0-9":
        pay_score -= 0.8
    if payer_role == "老板付费":
        pay_score += 1.0
    elif payer_role == "团队付费":
        pay_score += 0.7
    elif payer_role == "自己付费":
        pay_score += 0.3
    if delivery_shape == "代做服务":
        pay_score += 0.6
    if dominant_archetype in TUTORIALISH_ARCHETYPES and stage_share("纯学习") >= 0.5 and stage_share("现成入口") + stage_share("代做付费") < 0.35:
        pay_score -= 1.8
    if supply_state == "红海成熟供给" and red_ocean_hits > 0:
        pay_score -= min(1.8, red_ocean_hits * 0.4)

    build_fit_score = 5.2
    if delivery_shape in {"网页工具", "微信小程序", "代做服务"}:
        build_fit_score += 0.6
    if opportunity_type == "有市场但没供应":
        build_fit_score += 1.2
    elif opportunity_type in {"有需求但供给低效", "成熟需求的效率升级", "代做先行"}:
        build_fit_score += 0.8
    if supply_state in {"内容/帖子型供给", "无明确供给"}:
        build_fit_score += 0.6
    elif supply_state == "通用工具已覆盖":
        build_fit_score -= 0.4
    elif supply_state == "红海成熟供给":
        build_fit_score -= 1.6
    if supply_state == "红海成熟供给" and red_ocean_hits > 0:
        build_fit_score -= min(1.8, red_ocean_hits * 0.45)
        if delivery_shape == "网页工具" and defense_hits <= 0:
            build_fit_score -= 0.8
    if evidence_level == "充分":
        build_fit_score += 0.5
    elif evidence_level == "蓝海假设":
        build_fit_score -= 0.2
    if delivery_shape == "暂不建议":
        build_fit_score -= 3.5

    competition_value = _numeric(cluster.get("competition_score"))
    if competition_value <= 0:
        competition_value = _numeric(cluster.get("competition_risk_score")) or 5.0
    if supply_state == "红海成熟供给":
        competition_value += 2.0
    elif supply_state == "通用工具已覆盖":
        competition_value += 1.0
    elif supply_state in {"内容/帖子型供给", "无明确供给"}:
        competition_value -= 1.2
    if supply_state == "红海成熟供给" and red_ocean_hits > 0:
        competition_value += min(2.5, red_ocean_hits * 0.55)
        if defense_hits <= 0:
            competition_value += 0.6
    if opportunity_type == "有市场但没供应":
        competition_value -= 0.8
    elif opportunity_type == "代做先行":
        competition_value -= 0.3

    frequency_score = _numeric(cluster.get("frequency_score"))
    if frequency_score <= 0:
        frequency_score = _clamp(2.5 + min(3.5, support_count * 0.7) + min(2.0, evidence_comments_count * 0.15))

    demand_score = round(_clamp(demand_score), 2)
    pain_score = round(_clamp(pain_score), 2)
    pay_score = round(_clamp(pay_score), 2)
    build_fit_score = round(_clamp(build_fit_score), 2)
    competition_risk_score = round(_clamp(competition_value), 2)
    priority_score = round(
        demand_score * 0.25
        + pain_score * 0.2
        + pay_score * 0.2
        + build_fit_score * 0.2
        + (10 - competition_risk_score) * 0.15,
        2,
    )
    interaction_opportunity_score = round(
        demand_score * 0.25
        + pain_score * 0.2
        + pay_score * 0.2
        + build_fit_score * 0.15
        + frequency_score * 0.1
        + (10 - competition_risk_score) * 0.1,
        2,
    )

    return {
        "demand_score": demand_score,
        "pain_score": pain_score,
        "pay_score": pay_score,
        "build_fit_score": build_fit_score,
        "competition_risk_score": competition_risk_score,
        "priority_score": priority_score,
        "interaction_opportunity_score": interaction_opportunity_score,
    }



def enrich_cluster_with_interaction(cluster: dict[str, Any], leads: list[dict[str, Any]]) -> dict[str, Any]:
    enriched = dict(cluster)
    interaction_summary = summarize_cluster_interaction(leads)
    enriched.update(interaction_summary)
    enriched.update(infer_cluster_scores(enriched, leads))
    return enriched
