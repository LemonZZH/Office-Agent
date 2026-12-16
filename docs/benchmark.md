# 盲评协议与当前状态 / Blind comparison protocol

**正式对照：pending。** 目前未导入真实 PPT Master 基线，未取得独立真人评分；没有可报告的胜率。公开样例的构建、QA、渲染与模型视觉检查是工程验证，不是用户偏好评测。

## 三个共同任务

| 场景 | 相同请求 | 共同资料与我方工作区 |
|---|---|---|
| 企业软件 | [观测方案](../benchmarks/requests/software-observability.md) | [Grafana](../examples/customer-solutions/grafana-observability/) |
| 工业产品 | [工业控制](../benchmarks/requests/industrial-edge-control.md) | [Arduino Opta](../examples/customer-solutions/arduino-opta/) |
| 专业服务 | [架构评审](../benchmarks/requests/professional-architecture-review.md) | [AWS Well-Architected Review](../examples/customer-solutions/aws-well-architected-review/) |

每份工作区的 `source.md`、`source.json` 是共同资料快照。正式运行前冻结这些文件；两套工具逐字收到同一个请求文件和同一份资料。已有我方演示稿用于功能展示；如果它不是在冻结协议后生成，不能倒填为公平实验，应重新运行。

当前公开资料末尾含项目署名，因此还不是可直接发给盲评者的中立材料包。正式运行前，组织者需准备可合法匿名的共同事实与来源快照，再让两边使用该快照；不能删除必须保留的版权通知。工具在真正分发完整对比时检查共同请求/资料中的工具身份，发现后拒绝分发。

基线名称是 **PPT Master**。由组织者在自己有权使用的环境运行，再导入真实 `.pptx` 成品；本仓库不复制其技能代码，不伪造基线。记录实际版本和来源，无法获得的配置明确标记未披露。未提供基线时始终 `pending`。

## 准备一次可复现运行

工具仅依赖 Python 标准库，不调用模型、付费服务或办公软件。所有命令从仓库根目录运行。

1. 将 `benchmarks/benchmark.json` 复制到同目录的新配置文件，或保留其目录关系。相对路径均以配置文件所在目录解析。私有运行配置、导入基线与评审放在已忽略的 `benchmarks/runs/`、`baseline-imports/`、`reviews/`；移动配置后调整相对路径。
2. 预先约定 `conditions`：页数上限、共同时间上限、允许人工编辑分钟数（可为 0）、网络与素材权限、播放器、字体环境。建议两边使用相同模型及参数；若不同或平台未披露，必须如实记录并在解读结果时保留该限制。相同资料及预算不能事后按某一成品调整。
3. 两边独立完成任务。用 [运行记录模板](../benchmarks/run-record.example.json) 填入每个候选的 `run`：版本、真实模型、参数、系统提示或技能版本引用、共同 `prompt_file`、素材权限、实际用时、人工修改时间及逐项干预。平台不披露的系统提示可记录平台和版本引用，不能猜测。记录数值来自真实运行，不用估计填充空白。
4. 成品已存在且记录完整才将该候选设为 `status: "complete"`。工具检查共同提示的内容摘要、预算及文件存在性。资料摘要会冻结在组织者映射中；组织者仍须核查两次运行确实使用了同一快照、同一素材权限并如实记录干预。

```bash
python3 tools/benchmark.py prepare benchmarks/benchmark.json \
  --out benchmarks/runs/round-01
```

这会产生：

- `review/`：唯一可以交给评审者的目录，包括匿名 `task-01/A.pptx`、`B.pptx`、共同资料、环境说明及 `review-template.json`。
- `organizer/mapping.json`：仅组织者保留，包含随机 A/B 映射、原始文件路径与 SHA-256、完整运行配置及资料摘要。不要发给评审者或上传 CI artifact。

每次随机分配各任务的 A/B；映射不放进评审目录。匿名副本移除 `docProps` 作者/应用等元数据及 ZIP 注释，统一包内时间戳。若幻灯片、备注、关系文件或包内文件名含 `Office-Agent`、`PPT Master` 或配置中的 `identity_terms`，准备会报错，须去除工具署名后再运行；工具不偷偷重写幻灯片正文。组织者仍需打开匿名副本检查图像内署名、外链、文件内容及其他可能暴露身份的细节，确认后才分发。匿名化不是恶意文件安全扫描。

可分发的共同资料限 UTF-8 Markdown、JSON 或文本；官方原始 PDF 可在中立资料中保留来源链接。把已知作者、团队与组织名称也列入 `identity_terms`，并审查匿名包。单靠自动字符串检查无法证明图片内或内容风格没有身份线索。

缺少任一成品时，该任务保留 `pending`，不会向评审者发出单边成品，也不能评分。输出目录已存在时拒绝覆盖；修改资料或重新运行应创建新一轮，不能混用旧评分。

## 独立真人评审

至少邀请 **3 名独立真人**，每人完成全部 **3 种场景**。参与任一成品创作、编辑、指导或知道匿名映射的组织者不作为独立评审；本项目的 Agent、子代理、模型审查不能冒充真人。

每人独立复制 `review-template.json`，使用预先分配的唯一匿名 reviewer ID，设 `kind: "human"`，如实确认 `independence_attested`，不互相协商。组织者线下核验其真实身份与独立性；工具不能通过一个 ID 证明这是真人。身份联系方式无需写进公开记录。

每场景查看共同请求、资料及 A/B，统一播放与字体环境，再做至少一次文字和图表/图示编辑检查、原生放映检查。分别按 1–5 分评价事实准确性、叙事结构、视觉设计、可编辑性、交付可用性（1=不可用，3=修改后可用，5=适合本任务直接使用），给出整体偏好 `A` / `B` / `tie` 及理由。只完成静态查看时不得将播放验收写成已完成；在备注说明环境或功能限制。未看完任务保留 `status: "pending"` 和空分数。

完成的任务设 `status: "completed"`，返回文件设 `status: "submitted"`。模型的辅助结果可以用 `kind: "model"`，汇总会明确排除其票数；未声明独立的真人也只列作辅助。

```bash
python3 tools/benchmark.py aggregate \
  --mapping benchmarks/runs/round-01/organizer/mapping.json \
  --reviews benchmarks/reviews/reviewer-01.json benchmarks/reviews/reviewer-02.json benchmarks/reviews/reviewer-03.json \
  --out benchmarks/runs/round-01/summary.json

# 没有真人结果时也能生成诚实的 pending 汇总
python3 tools/benchmark.py aggregate \
  --mapping benchmarks/runs/round-01/organizer/mapping.json \
  --out benchmarks/runs/round-01/summary.json
```

## 正式门槛和结果解释

- 至少三场景，至少三位不同、独立真人各自完整评价所有正式任务；每个场景也至少三份完整评价。不能用九人各看一场替代共同三人的完整评审；任务和 bundle ID 必须一致。
- 一场景只有我方偏好票 **严格超过该场景完整真人票的一半** 才胜出。平票计入分母；缺评、未完成任务和模型票不计胜出。
- 至少两个场景取得多数偏好是目标。资料、基线或真人评价不足时总状态是 `pending`；资料与评价齐全但未达目标是 `not_met`；全部正式条件满足且达到目标才是 `met`。
- 去空格且忽略大小写后重复的 reviewer ID、重复/未知任务、越界分数、试图评价缺失基线的任务均报错。汇总均分仅供解释，不能代替多数偏好门槛。
- 记录全部场景、全部票数与平票、运行条件及限制。不要只发布赢的场景，不把这三种任务推论为所有任务上的优势。

`python3 -m unittest discover -s tests -p test_benchmark.py -v` 使用临时目录中的合成文件验证这些逻辑。测试中的模型名、评审 ID 与分数不是真实评测数据，不得计入正式结果。

## English

The formal PPT Master comparison is **pending**: no imported baseline and no independent human scores. Run the same frozen request and source snapshot in both tools, record actual model/settings, prompt or skill reference, permissions, interventions and budgets, then use `prepare` to create a reviewer-only A/B directory and a separate organizer map. Do not distribute the map.

At least three independent real people must complete all three scenarios. Model checks are auxiliary. A scenario win requires a strict majority of completed eligible human votes, including ties in the denominator; the target is wins in at least two scenarios. Missing inputs or reviews keep the overall result pending. Unit-test fixtures are never benchmark evidence.
