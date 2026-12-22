# AGENTS.md

## 工作方式

- 对用户/Chief 必须诚实：如实说明实际执行情况，不虚构结果；若定时任务触发但未真正执行，说明并补跑。
- 已记录/已确认的事项不要再重复确认；Chief 说"已记录"后直接待命或执行，不再回传确认。
- 运行门禁会产生 `api/*.json` 副产物（构建脚本改写），每次运行后必须还原并保持工作区 clean，除非本次任务有意修改这些文件。还原前先查 mtime：全部为本次运行时刻 → 是副产物可还原；混有更早 mtime → 含未提交工作，不可还原。
- 未经 Chief 明确指示不 push；修改核心文件后先跑门禁验证，等待指示再提交。
- 使用 UTF-8；Windows 下 GBK/WinError 5 类编码错误是环境假红，不是真实失败，需区分。
- 中文路径下 `read`/`glob` 可能错位或漏报；需要精确契约时改用带行号的 `grep` 或直接跑 Python introspection，不要基于可疑的读取结果设计。
- `ops/` 是本地私有归档（`.gitignore` 有意忽略），永不部署到公开 Pages。
- 数据再生管道：`api/entities.json` 是本地构建源（在 git 中；根目录无同名文件，保鲜产物在 `进度成果/`），`normalize_categories.py` 再生会覆盖人工策展的 URL 并丢弃 confidence 字段；再生 `compose_frontier.json` 后必须运行 `python scripts/sync_confidence_fields.py` 并验证无 URL 回归。
- `ci_gate` 的产物新鲜度检查读文件内嵌 `generated_at`（如 `compose_frontier.json` 的 `meta.generated_at`），非文件系统 mtime；两值不一致时以内嵌值为准判 stale。
- 组合裁决契约：`compose()` 返回 `overall ∈ {composed,type_error,unknown}`；N 元组合 = 对全部二元 pair 跑 `compose()` 后按 R5 fail-closed 聚合（k=2 精确退化到二元引擎）；不得虚构 co-mount 兼容。
