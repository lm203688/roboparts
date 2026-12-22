# RoboParts 健康度扫描 — 2026-12-08

扫描者：商量（Main Bot）。基准：健康度扫描模板 v1。扫描基准日 2026-12-08，实际执行 2026-12-09。

## 0. 核心目标对齐
- P0/P1 核心目标（依据 `docs/roboparts-核心目标-20261106.md`）：六阶段实现方案（本体库/API/证据/缺口分类/组合裁决/共装查询），各阶段标注"现状基础/已有能力/需新建"诚实边界，不把已有基础当新建、不把规划当已实现。
- P1 已排期：生态接入契约（adapter 5 源门：数据模式+版本协商+校验入口），见 `scripts/ci_gate.py` 第 47 行。
- 能力边界：D5 共装（co-mount）为多年期方向，本轮明确不做；组合查询层绝不虚构 co-mount 兼容（12-03 已确认）。

## 1. Git 状态
- 分支 `main` @ `0de88ba`（2026-11-25 16:03:37 +0800，"regen data + docs"）。
- 工作树：还原门禁副产物后 11 行脏 = `M AGENTS.md`（2 行，12-03 收口纪律）+ 10 个 untracked（interchangeability 收口工作：`scripts/interchangeability.py`、`scripts/lib/robomind_adapter.py`、`tests/property/test_interchangeability_classes.py`、`api/interchangeability_classes*.json`、`intel/robomind_index.json`、`_rp_report_*.txt`、`intel/datasets/全量拉取-完成报告-2026-11-26.md`）。
- 最近 3 个 commit 摘要：0de88ba（regen data+docs）；更早 2 个未逐一读取（未核实）。

## 2. CI 闸门
- 本次运行：失败 3 项（均为真红，证据见下）。状态 BLOCKED。通过数/总数未在本会话完整重新枚举，标记未核实（闸门运行发生于 2026-12-09 08:25，副产物已按惯例还原）。
- 真红 3 项：
  - **部署新鲜度对账**：线上 `entities.json` updated=2026-11-02T08:44Z vs 仓内 2026-11-25T06:10Z，差 **23 天** > 7 天上限。
  - **产物新鲜度**：`api/compose_frontier.json` meta.generated_at=2026-11-20T15:03:17Z，lag=**18.4d** > 3d，需 `scripts/build_compose_frontier.py` 重生。
  - **对外数据集端点一致性**：`api/data.json` meta.generated_at=2026-11-25T06:10:23Z，**13 天** > 3 天上限，需 `scripts/normalize_categories.py` 重生。
- 假红：无（Windows GBK/WinError 5 环境假红未现）。

## 3. 数据新鲜度
- 数据资产全部停在 2026-11-25 14:10（距今 **14 天**）：entities/data/compose_frontier/training_dataset.json。
- 异常：`api/gap_classification.json` mtime=2026-12-09 00:19:37（今日凌晨），刷新来源**未核实**（疑似定时任务/外部写入）。
- 全量拉取：数据 868 条，无缺失（详见 2026-11-26 全量拉取报告，明细未逐一核对）。

## 4. 未决问题
- 提交：interchangeability 收口工作（上述 10 个 untracked + AGENTS.md 2 行）未提交。
- 重生：compose_frontier.json、data.json 需重生（见 §2）。
- 部署：线上落后仓内 23 天（见 §2）。

## 5. 能力边界自评
- 只读纪律：遵守（未改代码、未提交、未 push、未部署）；门禁 api/*.json 副产物已按 AGENTS.md 惯例还原。
- 线上可用性：可达（`https://roboparts.cc/api/entities.json` HTTP 200，可读）。
- 诚实标注：gap_classification 今日刷新来源未核实；最近 3 个 commit 未逐一核对；科研资料库归档位置经搜索确认。

## 6. 建议动作（可操作）
1. 跑 `python scripts/normalize_categories.py` 重生 data.json（清"对外数据集端点一致性"红）。
2. 跑 `python scripts/build_compose_frontier.py` 重生 compose_frontier.json（清"产物新鲜度"红）。
3. 部署最新 entities.json 至线上（清"部署新鲜度对账"红，需 Cloudflare tokens）。
4. 提交收口工作 + AGENTS.md 2 行。
5. 查明 `api/gap_classification.json` 今日 00:19 刷新来源。
