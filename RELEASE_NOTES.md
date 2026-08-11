# Release Notes

## v1.0.0 — 2026-08-11

这是项目的首次正式发布。仓库此前没有产品版本、Git 标签或 GitHub Release，因此不存在升级基线；本说明覆盖 `v1.0.0` 标签可达的全部开发提交。

### 发布摘要

- 提供 `decompose → optimize → implement` 三阶段 Prompt 工作流。
- 同时支持不可变 Python API 与面向新人的命令行入口。
- 支持明文个人偏好、证据化画像更新和可回滚持久化。
- 支持显式、只读导入本地 Codex 归档或活动会话。
- 默认最小化历史数据，只保留用户消息与最终回答。
- 运行时仅依赖 Python 3.11+ 标准库。

### 按提交汇总

- `9cb44f8` — `ADD: 提示词工作流工程`
  - 建立可组合、不可变的三阶段 Prompt 核心。
  - 建立偏好画像、历史抽取、证据门、版本门和回归检查。
  - 建立公开 facade、设计文档和核心单元测试。
- `2116f78` — `feat: add personal onboarding and Codex history import`
  - 增加 `setup`、`decompose`、`optimize`、`implement`、`history` CLI。
  - 增加 `personalize()` 与 `personalize_from_file()`，保留原有公开 API。
  - 增加 Codex JSONL 只读适配器、归档/活动范围和多来源标签。
  - 增加新人文档、个人文件 Git 隔离以及历史隐私边界测试。
- `chore(release): v1.0.0` — 发布元数据提交（由 `v1.0.0` 标签唯一定位）
  - 增加独立产品版本、`--version` 接口、版本一致性测试和本说明。
  - 明确产品 SemVer 与内部 `TEMPLATE_VERSION` 的边界。

### 兼容性

- 首次正式发布，无前序产品版本迁移要求。
- Python API 的 `workflow.decompose()`、`workflow.optimize()`、`workflow.implement()` 保持稳定。
- `TEMPLATE_VERSION = 2.0.0` 是 Prompt/画像协议版本；产品版本为 `1.0.0`，二者独立演进。

### 安全与隐私

- 不会在导入模块或普通命令执行时静默扫描 Codex 历史。
- `history` 必须由用户显式调用，默认只读取归档会话且最多 50 个文件。
- 忽略 reasoning、工具调用、命令输出、文件差异、未知事件与凭据。
- 个人偏好及历史导出默认由 `.gitignore` 排除。
- 不读取或复制 `auth.json`，不尝试跨账号认证。

### 发布门禁

- `python -B -m unittest -v`：13 项测试通过。
- Ruff 静态检查：通过。
- Ruff 格式检查：通过。
- Mypy `--strict`：通过。
- `git diff --check`：通过。

### 已知限制

- 当前 Codex 历史接入基于本地 JSONL 兼容适配器；未来格式变化可能需要更新解析器。
- 项目生成 Prompt，不直接调用模型，也不自动收集模型回答。
- 同一 Codex 数据目录内的历史不能可靠反推出不同 Pro 账号，账号来源必须由用户明确分隔和标注。
