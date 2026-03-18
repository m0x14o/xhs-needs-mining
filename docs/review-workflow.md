# review 工作流

`review` 不是重新从零大搜一遍。

它的目标是：

- 吃历史结果
- 找偏斜
- 找缺口
- 给下一轮续跑准备关键词和固定路由查询

## 基本流程

### 1. 输入历史 leads JSON

```bash
python3 scripts/review_resume.py --input output/reports/leads-xxxx.json
```

### 2. 输出两类文件

- `review-*.md`：给人看的复盘摘要
- `review-seed-*.json`：给后续续跑的结构化输入

## review 重点看什么

- `top_clusters`
- `resume_keywords`
- `validation_targets`
- `route_queries`
- `diagnostics`
- `drop_candidates`

## 什么时候该继续搜

- Top 簇还是 `待验证` 或 `蓝海假设`
- 主要缺口在付费、替代方案、具体人群场景
- 历史结果明显被单一种子词或单一机会簇带偏

## 什么时候该收口

- Top 簇已经足够清楚
- 多轮新增内容开始重复
- 主要缺口已经不是再搜帖子能解决的，而是应该去做真实验证

## 续跑原则

续跑不是平均用力，而是围绕缺口补：

- 缺付费证据 → 优先补 `交易`
- 缺现有替代 / 供给判断 → 优先补 `替代 + 吐槽`
- 缺真实需求 / 直接求助 → 优先补 `求助`
