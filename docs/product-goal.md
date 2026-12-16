# Product goal / 产品目标

## 面向谁，解决什么

Office-Agent 面向不擅长设计的售前与产品负责人，把真实产品资料制作成设计清楚、来源可追溯、方便持续修改的 PPTX、DOCX 和 XLSX。PPT 负责讲解与决策叙事，DOCX 负责结构化方案与报告，XLSX 负责公式驱动的经营分析模板；可编辑、准确和稳定改稿是三者共同的基础要求。

客户方案围绕决策问题组织价值、证据、落地条件与下一步；不把文档目录直接搬上幻灯片。视觉依行业与受众确定，整套风格一致，原生动效表达业务关系。Word 报告保留标题层级、目录、表格、图片、来源和修订记录；Excel 模板保留多表、公式、图表、筛选和冻结窗格。首版不扩展网页编辑器或云端协作。

长期使用体验依赖可审计的偏好记忆。Agent 通过作用域、来源、置信度和时间衰减记录用户确认过的色板、版式、字体、密度、动效和模板选择；当前任务的明确要求始终优先，用户拒绝的方向可以撤回但不会抹掉历史。构建读取偏好快照并写入决策记录，只有获得授权后才将反馈合并到用户级记忆，避免一次客户项目污染后续作品。

## 公开版本的证据

1. 三类公开官方资料包：企业软件、工业产品、专业服务；各产出 10–14 页可编辑 PPTX、源码、逐页来源、讲解动效和备注。
2. 案例由加载技能的 Agent 实际执行；分别记录局部与全局两轮自然语言改稿、命令与差异检查。不能把人工维护模板说成自动生成测评。
3. 与 PPT Master 使用相同资料和可比配置准备匿名对照。至少三名独立真人评审，目标至少两个场景获得多数偏好。模型审查不计真人；无基线或评分时结论保持待验证。
4. 严重溢出、遮挡、风格混乱为阻断问题。关键数字必须有来源或明确假设。局部修改不能误改无关页，全局换色不改变事实和信息关系。
5. 安装、环境诊断、独立目录构建、打包和回归均可运行；中英文说明、素材许可、贡献指南和 CI 齐全。客户材料与用户记忆不能进入分发包。
6. 结构、静态渲染、转换播放、目标软件放映分开记录，不能由节点数或截图推导原生播放已通过。

当前版本号 `0.2.0-rc.1` 表示待验证的候选版本，不代表已完成真人盲评、所有宿主 UI 实测或 GitHub 正式发布。每次验证以带哈希的产物报告和执行记录为准。

## 国内外宿主

使用同一开放 Agent Skills 技能包，不绑定某个宿主或模型。安装适配与环境检查覆盖常用国内外客户端；通用目录入口供其他有文件读写和命令执行能力的 Agent 接入。路径适配、依赖检查、完整生成、宿主实际 UI 验收分别列明，未经执行不宣称已验证。

支持本地脚本是完整工作流的能力前提。仅聊天或无本地文件/命令权限的界面不等同可执行技能宿主。Windows 需要可执行 Python、Node 和 Bash/LibreOffice/Poppler 的环境，具体范围以兼容表的实测记录为准。

## English

Office-Agent helps sales engineers and product owners turn real product material into editable, source-aware PPTX, DOCX and XLSX deliverables. PPT focuses on explainable customer presentations, DOCX on structured reports, and XLSX on formula-driven operating analysis. Native editability, evidence and stable revisions are baseline requirements. The primary differentiator is a reproducible workflow that keeps structure, sources and validation visible.

Long-term adaptation is explicit and auditable. The Agent records confirmed palette, layout, typography, density, motion and template choices with scope, provenance, confidence and time decay. Current instructions always override stored preferences, and retracted choices remain in history without affecting future recommendations.

The release candidate must not imply independent human preference results, native slideshow playback or client UI compatibility that has not actually been observed. See the compatibility and benchmark documents for evidence levels.
