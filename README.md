# 可演进 Prompt 工作流

日常使用只需要记住一个对象、三个动作：

```python
from prompt_workflow import workflow

decomposition_prompt = workflow.decompose("我要解决的问题")
optimization_prompt = workflow.optimize("MASTER_TASK_SPEC", "UNIT_CARD")
python_prompt = workflow.implement("OPTIMAL_UNIT_SPEC")
```

三个结果都是可直接交给模型的字符串。没有初始化、注册器、配置文件或第三方依赖。

## 需要更多信息时再传

```python
decomposition_prompt = workflow.decompose(
    "为内部数据流程设计改造方案",
    context="现有流程每天运行一次",
    constraints="两周内完成；不得中断生产",
)

optimization_prompt = workflow.optimize(
    "上一步得到的 MASTER_TASK_SPEC",
    "其中一个 UNIT_CARD",
    round_preferences="优先最小改动和可回滚性",
)

python_prompt = workflow.implement(
    "上一步得到的 OPTIMAL_UNIT_SPEC",
    project_location="项目目录",
    allowed_scope="允许修改的文件",
    acceptance_commands="python -m pytest",
)
```

不需要这些信息时全部省略。函数会保留目标、约束、证据、风险和验收标准，避免把“最优”误解成没有边界的空泛承诺。

## 定期从历史更新习惯

可以更新，而且更新的是同一套函数背后的偏好画像，不需要改三个调用方式。系统不会自动读取三个账号；先将你明确导出的历史转换为统一记录：

```python
from prompt_workflow import HistoryRecord, PromptWorkflow, workflow

records = [
    HistoryRecord(
        "account-a/0001",
        "以后先给结论，再给依据。",
        context_id="project-a",
        source="account-a",
    ),
]

# 1. 将每个抽取 Prompt 交给模型，收集 candidate_jsons。
extraction_prompts = workflow.history_prompts(records)

# 2. 将合并 Prompt 交给模型，人工审核返回的严格 JSON。
merge_prompt = workflow.merge_history(candidate_jsons)

# 3. 显式批准后生成新工作流；旧对象不会被原地修改。
updated = workflow.apply_update(
    reviewed_json,
    approved=True,
    known_record_ids={record.record_id for record in records},
)
updated.save("prompt_profile.json")

# 后续进程直接恢复，三步接口保持不变。
workflow = PromptWorkflow.load("prompt_profile.json")
```

建议每月或每累计 20～30 个代表性任务复审一次。明确偏好可以单条成立；推断偏好默认至少需要 3 条记录、2 个不同上下文和足够置信度。所有更新都要求证据、版本匹配与 `approved=True`，防止单次措辞污染长期习惯。

## 高级组合（可选）

只有在接入模型 API、工作流引擎或自定义协议时，才需要底层接口：

```python
from prompt_workflow import PromptSection, compose_decomposition_prompt

prompt = compose_decomposition_prompt("原始问题").with_section(
    PromptSection("custom.budget", "预算规则", "总成本不得超过预算。", order=150)
)

plain_text = prompt.render()
messages = prompt.messages()
```

`Prompt` 与画像对象均不可变，便于组合、测试、回滚和并发复用。

## 验收

```powershell
python -B -m unittest -v
python -m ruff check _prompt_core.py prompt_workflow.py test_prompt_workflow.py
python -m mypy --strict _prompt_core.py prompt_workflow.py
```

运行时仅使用 Python 3.11+ 标准库。
