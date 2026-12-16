# 记忆协议

记忆用于让 Agent 根据用户已经确认过的审美、模板和交付方式逐步适应。长期记忆的 canonical 数据是用户项目或显式指定目录下的 `memory/events.jsonl`。`profile.json`、`template-index.json` 和 `delivery-index.json` 是可重建的派生索引，`profile.md`、`feedback.md` 和 `decks.md` 是人类可读镜像。

写入前提是用户明确授权长期保留，且宿主规则允许。用户要求制作或修改 Office 文件不构成长久记忆授权。未授权时，设计决策、反馈处理和验证范围只写当前工作区的 `brief.md`、`decision-record.json` 和验证报告。

## 运行方式

```bash
python3 <skill-root>/scripts/office_agent.py memory init <workspace-or-memory-root>
python3 <skill-root>/scripts/office_agent.py memory record <workspace-or-memory-root> \
  --kind preference --key palette_id --value teal --polarity prefer \
  --scenario software --evidence "用户明确选择柔和青绿"
python3 <skill-root>/scripts/office_agent.py memory context <workspace-or-memory-root> \
  --artifact-type pptx --scenario software
python3 <skill-root>/scripts/office_agent.py memory context <workspace-or-memory-root> \
  --scenario software --materialize
python3 <skill-root>/scripts/office_agent.py memory retract <workspace-or-memory-root> <event-id>
```

`record` 只追加事件，不改写旧记录。`context` 根据作用域、来源、置信度和时间衰减返回当前适用偏好。`context --materialize` 更新派生 JSON 和 Markdown 镜像。`retract` 追加撤回事件，保留被撤回事件及其原因，便于审计和恢复。

## 事件字段

每条事件至少包含以下字段：

```json
{
  "schema_version": 1,
  "id": "evt-…",
  "kind": "preference|feedback|template|delivery|note|retract",
  "key": "palette_id",
  "value": "teal",
  "polarity": "prefer|avoid|neutral",
  "source": "explicit|observed|inferred|imported|system",
  "confidence": 1.0,
  "scope": {"artifact_type": "pptx", "scenario": "software"},
  "evidence": "用户明确选择",
  "created_at": "2026-11-03T00:00:00Z"
}
```

`scope` 可以包含 `artifact_type`、`scenario` 和 `template_id`。越接近当前任务的作用域，匹配权重越高。显式表达的偏好权重高于导入、观察和推断结果。默认使用 180 天半衰期，较旧行为会逐渐降低影响，但不会从事件日志中消失。

## 选择顺序与冲突

1. 当前任务中的明确要求、品牌规范和用户给出的参考优先。
2. 作用域更具体的长期偏好优先于全局偏好。
3. 来源为 `explicit` 的事件优先于 `observed`、`inferred` 和 `system`。
4. 最近事件和重复接受会提高排名。接近的候选标记为 `ambiguous`，Agent 应在工作区记录依据，不把不确定选择写成确定偏好。
5. 用户明确拒绝的色板或模板记录为 `avoid`，后续自动推荐降低其排名。用户再次明确指定时仍可使用。

主题目录只接受已经解析的偏好快照，不自行读取或写入记忆。`rankPalettes` 返回候选排名，`selectPalette` 返回 `PALETTE_SELECTION` 元数据。工作区的 `decision-record.json` 记录采用的候选、应用的事件 ID、未采用候选和理由，便于复盘与回滚。

## 何时记录

| 触发 | 事件 | 处理 |
|---|---|---|
| 用户说“以后都用…”或明确品牌规范 | `preference` | 标记 `source=explicit`，写明作用域和证据 |
| 用户说“这个颜色不要”或要求换模板 | `feedback` | 用 `polarity=avoid` 记录被拒绝方向，并保存当前工作区 |
| 用户接受交付或明确复用某稿 | `delivery` | 记录产物、场景、模板和工作区路径 |
| Agent 从行为推断偏好 | `preference` 或 `feedback` | 标记 `source=inferred`，降低置信度，不自动升级为明确偏好 |
| 用户要求忘记或纠正旧偏好 | `retract` | 追加撤回事件，不删除历史 |

构建、验证和测试只读取偏好快照，不在构建过程中直接修改长期记忆。模拟 E2E、测试输入、虚构人物和公开样例不能进入真实画像，测试使用隔离临时目录并在结束后清理。

## 安全与边界

- `memory/` 含个人数据，已被 `.gitignore` 排除，不提交、不贴入公开文档、不发送到外部服务，也不进入技能分发包。
- 记忆中不得保存 API key、密码、访问令牌、私钥或其他凭据。
- Markdown 镜像可以人工阅读，但以 `events.jsonl` 为准。手工修改镜像不会改变下一次 `context` 的结果。
- 旧版 `profile.md`、`feedback.md` 和 `decks.md` 可以作为导入材料，导入后标记 `source=imported`，不伪装成用户明确表达。
