# 个人 Prompt 工作流设计

## 目标

- 新人不写 Python，也能通过 `python -m prompt_workflow` 完成第一次使用。
- 每个用户拥有独立的明文偏好和可选历史来源，不共享或猜测身份。
- 保留原有 `decompose / optimize / implement` API 及高级纯函数。
- 历史读取必须显式、只读、最小化，并且不能自动改变长期画像。

## 用户路径

```mermaid
flowchart LR
    S["setup"] --> F["my_preferences.txt"] --> W["个人 PromptWorkflow"]
    W --> D["decompose"] --> O["optimize"] --> I["implement"]

    U["用户显式运行 history"] --> C["选定的 Codex 数据目录"]
    C --> R["只提取 user + final answer"] --> B["HistoryRecord 批次"]
    B --> E["抽取与合并 Prompt"] --> A["证据审核 + 显式批准"] --> W
```

## 模块边界

- `prompt_workflow.py`：公开 Python API、个人化入口和新人 CLI。
- `_prompt_core.py`：三阶段 Prompt、不可变画像、补丁验证和持久化。
- `history_sources.py`：显式历史来源适配器；不在导入时扫描任何目录。
- `test_prompt_workflow.py`：核心与兼容性回归。
- `test_onboarding.py`：新人入口、个人偏好和历史隐私边界回归。

## 关键决策与权衡

| 决策 | 理由 | 代价 / 回滚 |
|---|---|---|
| CLI 与 Python API 共用同一 facade | 新人和开发者得到完全一致的行为 | 若 CLI 增长，可原样迁入独立模块 |
| 明文偏好文件 | 每行一条，新人可直接编辑且易于版本对比 | 不表达复杂阶段规则；高级用户仍用 `PreferenceRule` |
| 个人文件加入 `.gitignore` | 防止偏好与历史意外提交 | 需要用户自行备份个人文件 |
| 历史必须显式调用 | 避免后台扫描和隐私惊喜 | 不能做到无感自动同步 |
| 当前读取本地 rollout JSONL | 本机 WindowsApps CLI 无法由项目可靠启动；JSONL 路径可验证 | 格式可能随 Codex 演进；适配器独立，可替换为 App Server |
| 只保留用户消息和最终回答 | 足够抽取沟通偏好，显著减少敏感面和噪声 | 不用工具轨迹推断偏好 |
| 默认只读归档会话，最多 50 个 | 与用户问题匹配并控制成本 | 用户可显式包含 active 或调整上限 |
| 历史更新仍需人工批准 | 防止单次行为、Prompt 注入和错误归因污染画像 | 多一个审核步骤 |

## 身份与数据边界

`Codex home` 是数据来源，不等同于经过验证的 Pro 账号身份。三个账号必须分别导出或分别指定数据根目录，并通过 `source` 标签标识。项目不读取 `auth.json`，不复用凭据，也不尝试跨账号登录。

历史 JSONL 被视为不可信数据：

1. 只接受已知 envelope 中的 `event_msg.user_message` 与最终 `agent_message`。
2. 忽略 reasoning、tool calls、command output、file diffs 和未知事件。
3. 损坏或非 JSON 行不会被执行。
4. 长期画像只保存去标识化规则、摘要、检查和版本记录。
5. `core.*` 规则锁定；历史补丁必须引用证据、匹配版本并显式批准。

## 个人化语义

`personalize()` 把用户直接书写的偏好转换成 `personal.*` 显式规则，通过现有补丁门更新画像并返回新对象。默认工作流不会被原地修改。重复个人化会替换旧 `personal.*` 规则，同时保留核心规则和历史规则。

## 已知限制

- 项目生成 Prompt，不内置模型调用或自动收集模型返回值。
- 本地 JSONL 是当前兼容适配器，不承诺替代 Codex App Server 的长期稳定 API。
- 同一 `~/.codex` 中若混有多个登录账号的旧任务，项目无法可靠反推账号；必须由用户提供来源边界。
- 图片、音频和工具执行不会进入历史偏好抽取。
- CLI 面向本地单用户；多租户服务应在上层提供认证、授权和隔离存储。

## 演进条件

当本机可稳定启动 App Server，或项目成为需要认证的多用户产品时，新增 `HistorySource` 适配实现并保持 `HistoryRecord` 边界不变。只有出现多个真实后端后才抽象注册器，不提前建立插件框架。

## 版本策略

- 产品版本遵循 Semantic Versioning，唯一代码来源是 `prompt_workflow.__version__`。
- Git 标签使用小写 `vMAJOR.MINOR.PATCH`，并指向通过发布门禁的 `main` 提交。
- `TEMPLATE_VERSION` 独立表示 Prompt/画像协议版本，不随产品版本机械递增。

## 变更历史

- 2026-08-11 / 模板协议 2.0.0：建立三阶段 Prompt、证据化画像与版本门。
- 2026-08-11 / UX facade：默认体验收敛为一个对象、三个动词。
- 2026-08-11 / onboarding：增加明文个人偏好、新人 CLI、显式 Codex 历史导入与隐私边界。
- 2026-08-11 / 产品 v1.0.0：首次稳定发布，建立 SemVer、发布门禁与可审计 Release Notes。
