# 输出结构

公开版默认使用一个统一 JSON 结构：

```json
{
  "run_meta": {},
  "clusters": [],
  "leads": []
}
```

## run_meta

至少建议保留：

- `mode`
- `start_mode`
- `seed_keywords`
- `searched_keywords`
- `effective_leads`
- `skipped_notes`
- `stop_reason`
- `max_runtime_hours`
- `notes`

## leads

lead 是原始证据层，建议尽量保留：

- 标题/作者/发布时间
- note_id/feed_id
- `comment_resonance`
- `need_signal / constraint_signal / solution_signal / negative_signal / price_signal`
- `cluster_hint`
- `seed_keyword`
- 互动解释相关字段

## clusters

cluster 是高层判断层，建议尽量补齐：

- `cluster_name`
- `target_people`
- `core_need`
- `trigger_scenarios`
- `existing_solutions`
- `solution_gaps`
- `supply_state`
- `opportunity_type`
- `delivery_shape`
- `payer_role`
- `acceptable_price_band`
- `market_type`
- `project_decision`
- `commercial_value_level`
- `commercial_value_shape`
- `counter_evidence`
- `why_not_build`
- `validation_plan`
- `kill_criteria`

## 报告脚本会额外补的内容

`render_report.py` 与 `review_resume.py` 会继续补一些衍生字段，比如：

- `evidence_counts`
- `route_coverage`
- `_field_completion`
- `_inferred_fields`
- `archetype_mix`
- `interaction_bias_mix`
- `product_signal_mix`
- `resolution_stage_mix`

这些字段的目标不是“冒充硬证据”，而是让报告更完整、缺口更可见。
