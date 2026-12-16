# 公开客户方案：三种决策场景

三份10页成品均由项目定义的 Office-Agent 从公开官方资料规划、构建和执行两轮改稿。最后三轮构建使用独立安装的技能及仓库之外的工作区，源码不依赖仓库相对路径。它们是独立方案示例，受众是明确列出的合理假设。

| 场景 | 成品与完整工作区 | 主要产品/服务特征 | 同资料任务 |
|---|---|---|---|
| 企业软件 | [Grafana](grafana-observability/README.md) | 数据源、Dashboard/Explore、告警、部署及权限边界 | [task.md](grafana-observability/task.md) |
| 工业产品 | [Arduino Opta](arduino-opta/README.md) | I/O、三种型号、开发语言、额定条件及保护要求 | [task.md](arduino-opta/task.md) |
| 专业服务 | [AWS Well-Architected Review](aws-well-architected-review/README.md) | 工作负载、六支柱、WA Tool、证据与改善责任 | [task.md](aws-well-architected-review/task.md) |

每个工作区包含 source.md/source.json、brief/outline/motion、build.js/theme.js/content.json/anim.json、原生可编辑PPTX、备注、精选preview，以及revisions中的请求、源码快照和逐页差异。官方结论用claim id关联URL及限制条件；P类是原创建议。未复制厂商图片、官网整图、logo或模板；原生图示自行创作。字体独立安装，见各工作区说明。

## 用安装后的技能重建

先按项目安装说明安装技能和依赖，并准备 Noto Sans CJK SC / Noto Sans。`SKILL_ROOT` 指向实际安装目录，`PPT_FONT_DIR` 可指向额外字体目录。

```bash
python3 "$SKILL_ROOT/scripts/office_agent.py" doctor
python3 "$SKILL_ROOT/scripts/office_agent.py" build examples/customer-solutions/grafana-observability --render
```

其他两份替换工作区路径即可。build.js/theme.js 通过 `OFFICE_AGENT_SKILL_ROOT` 读取共享脚本，由CLI注入该环境变量与Node依赖路径。

## 重放两轮自然语言改稿

第一轮仅补强第8页的一项事实与条件，第二轮只修改品牌颜色。以下命令在全新外部目录实际生成 baseline、round-1、round-2 三份PPTX并渲染，断言局部稿仅第8页变化，品牌稿除颜色外的页面XML不变。

```bash
python3 examples/customer-solutions/reproduce_edits.py \
  --case grafana-observability \
  --skill-root "$SKILL_ROOT" \
  --output-root "/path/to/fresh external workspace"
```

`--case` 也接受 `arduino-opta`、`aws-well-architected-review`。默认只写外部工作区；维护者明确使用 `--publish` 才会更新样例。公开执行记录用 `<installed-skill>` 与 `<external-workspace>` 替代本机路径，保留真实时间、源码哈希、产物哈希及差异结果。中间PPTX不重复提交。

ZIP时间戳和文档元数据可能让相同源码重建后的整个PPTX哈希变化。revisions/execution.json 的哈希标识当次真实改稿执行；相邻的 `<deck>.validation.json` 绑定最后一次实际构建的文件。判断改稿隔离性应看逐页XML/备注/几何、去颜色XML与PNG差异，不能仅比较整个ZIP哈希。

## 验证范围

每份10页均通过安装入口的结构与动效覆盖QA；9页有内容动效，p10因完整收束讨论静态停留。最终30页全部渲染并由制作Agent逐页查看，无阻断级溢出、遮挡或缺字。详细页面记录见各 validation.md / visual-review.json。

WPS 原生放映的公开样例检查已分批执行，逐份结果见 [WPS 原生放映检查](../../docs/wps-native-playback.md)。Grafana 客户观测方案已有代表性 WPS 记录；Arduino Opta 与 AWS Well-Architected Review 当前仍未形成完整闭环；静态 PNG 与原生动画节点不证明播放正确。此次没有三名独立真人盲评，也没有竞品胜负结论；两轮请求是获授权的Agent编辑验收场景。
