# Office-Agent · Office 产物生成 Agent

本项目提供面向客户方案的 PPTX、DOCX 和 XLSX 生成与验证 Agent 技能，可在国内外支持本地技能/命令执行的宿主中使用。ZCode 只是项目入口之一。产品目标见 docs/product-goal.md。

## 接到 Office 请求时

1. **先加载技能** `.agents/skills/office-agent/SKILL.md`，严格按其主流程执行。技能的 references/ 与 scripts/ 是流程的一部分，按 SKILL.md 的指引按需读取。
2. 宿主支持子代理时，PPTX、DOCX、XLSX 任务可派发给加载同一技能的 `office-agent` 执行；否则由当前 Agent 按主流程完成。宿主不存在的视觉审查工具不得伪称已调用。

3. 新工作区通过 `OFFICE_AGENT_SKILL_ROOT` 定位工具与配色，不依赖两层仓库相对目录。使用 Noto Sans CJK SC / Noto Sans 等开源字体为默认，有明确品牌要求时覆盖；以字体诊断和渲染记录说明实际环境。

## 目录约定

- `decks/<deck-name>/` — 每份 PPT 一个工作区：`brief.md`（需求纪要+风格与动效决策）、`outline.md`（逐页论点、读序与触发，内容唯一事实源）、`theme.js`（设计 token）、`build.js`（pptxgenjs 构建脚本）、`anim.json`（必需的原生动效或静态声明）、`assets/`（配图素材）、产物 `.pptx`。**改动 PPT = 改这些源文件后重建**，不直接编辑 .pptx 二进制。
- `memory/` — Agent 的长期记忆（profile.md 偏好画像 / feedback.md 反馈沉淀 / decks.md 作品索引）。每次任务开始可读取已授权偏好；写入须有用户明确授权并符合宿主规则。含个人数据，已被 .gitignore 排除，不要提交。
- `examples/` — 验收样例，供贡献者参考"一份合格的 deck 工作区长什么样"。

## 硬性约束

- 同一份 PPT 全套使用同一背景色和背景素材，封面/重点页/封底不切换深浅；用构图、留白和字号形成节奏，保持字体、字阶与强调色一致。
- 所有 PPT 默认按 `references/palette-selection.md` 的内容/受众/目的选择六套配色之一，使用 `themes/palette-catalog.js`；用户品牌与明确选择优先，不把鼠尾草绿或藏蓝设为全局固定色。实际查看参考页，先做封面/证据/流程代表页再扩展。
- 构建一律 pptxgenjs + LAYOUT_WIDE（13.33×7.5"），配色/字体从 theme.js 常量引用，禁止散落硬编码；换肤 = `THEME=./theme-x.js OUT=xxx.pptx node build.js`。
- PPTX 由 Office-Agent 主动规划和实现叙事动效：按每页目的安排读序、同时/分步的内容分组和自动/点击触发；效果与数量随内容决定，不用全场切换或装饰运动替代内容动效。用户明确要求静态时按其要求执行。
- 每个工作区必须有 `anim.json`。每页须有实际原生内容动效，或在顶层 `static_slides` 用页码字符串映射非空理由；整份静态仅用于用户明确要求，并以非空 `static_reason` 记录原因、移除全部动画与切换。不能只填空数组、配置 transition 或只动装饰来通过覆盖要求。
- 交付统一调用 `scripts/build_deck.py --render`，执行素材生成、构建、SVG 位图副本修复、每次重建后的动画重新注入、实际内容动效覆盖检查、QA 和渲染。`node build.js` 单独成功不等于完整验收；新稿与布局改动须视觉检查，仅动效修改须确认全部静态页与旧版一致。
- 验证记录分开写结构检查、静态渲染、转换后播放和 PowerPoint/WPS 原生播放；OOXML 有动画节点或 PNG 正常不能证明播放效果，未实际播放须标为未验证。
- DOCX 先用 `scripts/ingest_docx.py` 保留来源块、表格与原始图片；企业产品按 `references/product-storyboard.md` 设计。已授权完整制作时说明假设后继续，关键缺失信息才等待答复。
- 渲染依赖 LibreOffice（soffice）与 poppler（pdftoppm）；宿主演示文稿技能可用时加载适用规范，库 API 以实际安装的 pptxgenjs 为准。
- 回归运行 `npm test`；公开样例完整验证运行 `npm run verify:examples -- --render`。模拟偏好不能写入真实用户画像。
- 涉及 dreamina 生图会消耗积分，先告知用户再执行。
- 不复制第三方技能/插件的文本内容进本仓库（开源合规，MIT）。
