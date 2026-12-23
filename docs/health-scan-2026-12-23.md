# RoboParts 健康度扫描 · 2026-12-23

- 扫描日期：2026-12-23（Asia/Shanghai）
- 分支：main ｜ HEAD：`c2139e0 docs+data(P1): AGENTS.md 组合裁决契约 + interchangeability 数据产物 + 健康扫描报告`（author date 2026-12-22）
- 纪律：只读（不改代码 / 不 commit / 不 push / 不部署）；CI 闸门实跑并引用输出；闸门副产物已还原，工作树扫描后 clean。

---

## 1. Git 状态

- 工作树 **clean**（`git status --short` 输出为空），无未提交、无未跟踪文件。
- 领先 `origin/main` **3 个提交未推送**：`0de88ba` regen(derived) 全量再生 44 数据产物、`6f15551` feat(P1) interchangeability 五源门 adapter、`c2139e0` docs+data(P1)。未推送系用户明确指示「不 push」。
- 无 merge conflict、无 detached HEAD。

## 2. CI 闸门

- 实跑 `python scripts/ci_gate.py`（2026-12-23 02:19–02:23，日志 160 行）：**❌ BLOCKED，3 项失败 / 148 项通过**；闸门清单 `--list` 为 **91 项**（GATES=91，与「定位面闸门数一致（G-S2）」互证）。
- 3 项失败：**部署新鲜度对账**、**产物新鲜度检查（upstream mtime 兜底）**、**对外数据集端点一致性**。具体失败原因闸门日志未逐项打印（仅列名称）→ **待核实**，不猜写。
- 真红 / 假红：`--list` 首次报 `UnicodeEncodeError: 'gbk' codec can't encode character '\u2194'` → 判定为 **Windows GBK 环境假红**（AGENTS.md 已定义此类为假红），设 `PYTHONIOENCODING=utf-8`+`PYTHONUTF8=1` 后正常输出。3 项失败为真红（需修）。
- 闸门改写 `api/*.json` 副产物 **12 个**，mtime 全部为本次运行（02:23），按 AGENTS.md 规则 `git checkout -- api/` 还原，工作树恢复 clean。

## 3. 文档完备度

- 核心文档：`README.md` 18144B（最后提交 2026-11-25）、`AGENTS.md` 1891B（最后提交 2026-12-22，含组合裁决契约与工作方式/诚实要求）；`PROJECT_VISION.md` **缺失**、`CLAUDE.md` **缺失**。
- `docs/` 共 **87 个文件**，上一份健康扫描 `docs/health-scan-2026-12-08.md` 存在。
- 诚实边界声明完整：AGENTS.md 明列「对用户/Chief 必须诚实」「GBK 假红甄别」「还原副产物」等约束，未见过时描述与代码冲突（未逐项全量比对 → **未核实**）。

## 4. 数据 / 资产新鲜度

- `api/training_dataset.json` 内嵌 `meta.generated_at` = **2026-11-25T06:10:32.788Z**（约 28 天前）；`api/compose_frontier.json` = **2026-11-20T15:03:17+00:00**（约 33 天前）。
- `api/entities.json`、`api/interchangeability_classes.json`、`api/interchangeability_classes_tests.json` **无 generated_at 字段**；`api/standards.json` **不存在**（standards 数据在 `roboparts-dataset-github` 侧）。
- 来源可追溯性：生成源 SHA 前后一致、工作树 clean（既有校验结论）。但 `0de88ba` 再生 44 产物后内嵌 `generated_at` 未同步（`training_dataset.json` 仍为 11-25），与 CI「产物新鲜度检查」失败现象一致 → **待核实**。

## 5. 未决问题

- TODO / FIXME / XXX：`scripts` + `tests` 下 **18 个文件** 含标记（含 `regression.py`、`verify_asset_class.py`、`verify_ros_runtime_profile.py` 等）。
- 待决策（需 Chief / 用户）：① 3 个未推送提交是否 push（推送会触发部署）；② 是否补齐 `PROJECT_VISION.md` / `CLAUDE.md`；③ 外部情报（Live Imitation / 琮玉智源）是否归档入 `intel/`。
- 阻塞项：CI **BLOCKED**（3 项失败）；**真实外部社区讨论已核实为 0**：`api/demand-signal.json` `real_demand_signal_count = 0`（本轮 3 可达源 10 命中，确认 0 条、判为非机器人信号 10 条，判别层三态 fail-closed；历史曾误报的「10 条提问」已作废）。

## 6. 能力边界自评

- 已完成（有证据）：interchangeability 五源门 adapter + 447 行属性测试（`6f15551`）；组合裁决契约入 AGENTS.md + 数据产物（`c2139e0`）；44 数据产物再生（`0de88ba`）；CI 闸门 148 项通过。
- 未达成 / 负结果（如实）：真实外部社区讨论收集 = **0 条**（客观不存在可收集的真实讨论，非能力不足）；CI 3 项失败未闭环。
- 与目标差距：P0+P1+P2 范围内 P1 五源门已落地但 **未推送、未部署**，线上状态未体现。

## 7. 本周建议动作

- 建议1：[P1] **请 Chief 决策 3 个未推送提交是否 push** — 「部署新鲜度对账」「对外数据集端点一致性」两项失败与本地领先未部署直接相关，推送 + 部署是最直接的解锁路径。
- 建议2：[P1] **修 CI 3 项失败**：先定位「产物新鲜度检查」判据（内嵌 `generated_at` 与再生动作不同步），再生时同步内嵌时间戳或改判据；端点一致性在发布后复测。
- 建议3：[P2] **补齐定位文档** `PROJECT_VISION.md`（或明确以 AGENTS.md 为唯一定位源）；外部社区按 `f97c` 持续观察，当前 0 条时如实报 0，不用历史误报数字。

---

## 汇总

| 项目 | 级别 |
|---|---|
| 1. Git 状态 | 🟡 3 提交未推送（指示使然） |
| 2. CI 闸门 | 🔴 BLOCKED 3/148 |
| 3. 文档完备度 | 🟡 定位文档缺失 |
| 4. 数据新鲜度 | 🔴 内嵌时间戳未同步 + 检查失败 |
| 5. 未决问题 | 🟡 18 文件 TODO / 3 待决策 |
| 6. 能力边界 | 🟡 P1 落地未推送 |
| 7. 本周建议 | 3 项 |

**红项 2 / 黄项 5 / 绿项 0**

**需 Chief 决策**：① 3 个未推送提交是否 push；② CI 3 项失败是否本周内闭环（含产物新鲜度判据取舍）；③ 定位文档补齐方式。

**归档**：`docs/health-scan-2026-12-23.md`、`科研资料库/RoboParts/进度成果/health-scan-2026-12-23.md`（同内容）