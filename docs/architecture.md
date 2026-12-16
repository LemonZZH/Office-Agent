# 架构与设计决策

## 定位

Office-Agent 是面向客户方案的可移植 Agent 技能，命令行构建可独立运行，由**工作流 + 设计系统 + 可再生工作区**组成，统一产出 PPTX、DOCX 和 XLSX。ZCode 配置保留为一种项目入口，核心技能不依赖专有宿主或模型。产品目标见 [product-goal.md](product-goal.md)。

- **多模态摄入** — 一段话、一份文档（docx/pdf/md/xlsx）、一张图片（内容照片或风格参考）都可以是起点。
- **可再生的 Office 工作区** — PPT 保留大纲/设计 token/构建脚本，DOCX 保留文档结构，XLSX 保留工作表与公式配置；对话式改进 = 改源文件后重建，可 diff、可验证、可接管。
- **记忆** — 跨 deck 沉淀用户偏好与设计反馈，越用越懂用户。

## 三类产物工作区

```
memory/（跨 deck，用户级）          decks/<name>/（单 deck 状态）
├── events.jsonl 追加式反馈事件      ├── brief.md    需求纪要+风格决策
├── profile.json 派生偏好画像        ├── outline.md  逐页大纲（内容事实源）
├── template-index.json 模板偏好     ├── artifact.json 产物类型与模板
├── delivery-index.json 作品索引     ├── decision-record.json 选择快照
├── profile.md / feedback.md         ├── theme.js / build.js / document.json / workbook.json
└── decks.md 人类可读镜像            ├── anim.json   PPT 动效编排与静态理由
                                   ├── assets/     配图
                                   └── <artifact>.pptx/.docx/.xlsx 产物
```

为什么不在 .pptx 上直接改？二进制编辑每次都要逆向推断设计意图，改动不可复现；而"改源码再重建"让任何一次修改都可审查、可回滚，新会话读 `brief.md + outline.md + theme.js` 就能无缝接手。需要编辑用户给定的既有 .pptx 且要求保留原模板时，走官方 pptx 技能的模板继承流程，产物仍落回工作区。

## 主流程

```
读记忆 → 多模态摄入 → 结构与设计决策 → artifact workspace → 构建
   ↑                                                    ↓
记忆更新 ← 交付 ← 来源/结构/静态验证 ← 渲染或重算 ←──────┘
                        （对话式迭代回到大纲/token层，循环重建）
```

## 分层职责

| 层 | 位置 | 职责 |
|---|---|---|
| 接入层 | 标准技能包、宿主目录适配及 `.zcode/agents/office-agent.md` | 加载同一核心技能；有子代理时可派发，无子代理由当前 Agent 执行 |
| 流程层 | `.agents/skills/office-agent/SKILL.md` + references/ | 摄入/风格/大纲/QA/记忆协议/风格预设 |
| 机制层 | pptxgenjs + python-pptx / python-docx / openpyxl / lxml | PPTX、DOCX、XLSX 构建与 OOXML 处理 |
| 工具层 | `.agents/skills/office-agent/scripts/` | 统一 CLI、PPT 构建、DOCX 构建、XLSX 构建、来源摄入、验证与渲染 |
| 宿主参考 | 可用的演示文稿技能 | 按宿主能力选用模板继承与视觉规范，不是命令行构建的必需依赖 |

本项目侧重客户决策叙事、场景化设计与可复现交付；PPT 构建 API 以已安装的 pptxgenjs 版本为准，DOCX 使用 python-docx，XLSX 使用 openpyxl，静态渲染与公式重算使用 LibreOffice（可选系统依赖）。

验证报告以产物 SHA-256 绑定证据。重复运行 `validate` 时，只有哈希完全一致才会保留已有的静态渲染、公式重算和 Office 原生 UI 记录，内容重建后会自动丢弃旧证据。XLSX 结构验证还会检查公式工作表与单元格引用、循环引用和图表数据范围。

安装后的技能根目录由构建入口注入 `OFFICE_AGENT_SKILL_ROOT`，Node 依赖路径包含技能本身的 node_modules。新 workspace 的 build/theme 使用该根目录加载共享工具，不依赖源码仓库相对路径；源码仓库旧样例仍可回归。分发包仅含核心技能、运行时清单与许可，不携带客户资料、用户记忆、缓存或模型凭据。

## 可执行构建链

统一入口 `scripts/build_deck.py` 执行以下步骤，失败即返回非零退出码：

1. `build.js` 通过 `deck_workspace.js` 解析调用目录下的 `THEME` / `OUT`，以工作区为素材根目录。
2. 先按当前主题调用 `make_bg.py`。同一场景参数生成 SVG/PNG，支持几何曲面、科技轨迹、丝绸曲线。`addBackground` 按 BG 深浅为整套选择同一张素材，封面、正文与封底也使用相同的原生 BG；角色参数不再切换底色或素材。生成器的其他角色素材和 JPG 仅保留为兼容资源。
3. `fix_svg_fallbacks.py` 修复 Node 构建中的 SVG 位图副本；缺少同名位图时失败。原生 SVG 仍保留，整页 SVG 背景以图片对象嵌入。
4. 清理 PptxGenJS 默认写入图片替代说明的本机绝对路径，仅保留文件名；已有语义说明和原始媒体字节不变。然后注入动画：`anim.json` 为构建前置条件；注入后逐页检查实际内容动效。仅有切换或 `decor-` / `amb-orb-` / `glow` 装饰目标不算内容覆盖。没有内容动效的页面须在 `static_slides` 声明非空理由，整份静态用 `static_reason` 记录用户要求且不得仍有动画/切换。配置缺失、页码越界、理由为空或静态声明与内容动画冲突时失败；再比较每页实际底色和 `decor-bg` 背景素材，阻止一份 PPT 内部发生背景漂移。所有闸门通过后才执行 `qa_check.py`，失败时保留旧交付文件。
5. `--render` 启用 LibreOffice → PDF → PNG，使用独立临时用户配置，成功后替换旧预览。

输出和报告不能是目录或符号链接。发布任一文件失败时恢复旧 PPTX 与旧报告。通过后生成同名 `.validation.json`，记录 PPTX SHA-256、背景一致性、结构检查、逐页动效/静态理由和静态渲染状态。转换播放与原生播放默认为未执行，不沿用旧文件的播放结论；报告不包含维护者个人绝对路径，也不声称自动完成事实审计。

macOS 的独立渲染配置会链接系统字体；可用 `PPT_FONT_DIR` 指定其他字体目录。临时链接随渲染清理，不修改桌面应用或 bundled runtime。加载字体仍不等于字形一致，须核对实际 PDF 字体与页面。

DOCX 在规划前由 `ingest_docx.py` 读取包内 XML，按文档顺序输出段落、表格、图片引用与原图尺寸/哈希。源材料和任务指令有明确边界；不抓取外部图片，越出媒体目录的嵌入引用会失败。逐页证据由 Agent 在 outline 中映射到来源块，尚未实现自动事实验证。

`BACKGROUND_STYLE: "solid"` 跳过背景生成和图片插入，使用原生页面底色。`addEvidenceImage` 接收原始像素与可选裁切区域，计算保持比例的 PPT 视口，包内原图不变。回归测试核对最终视口、裁切比例和原图字节，避免将软件界面拉伸。

新稿默认按 `references/palette-selection.md` 由 Agent 读取内容后判断主场景，再在 theme.js 中调用 `themes/palette-catalog.js` 的 `selectPalette({scenario})`。六套场景选择不等于关键词分类器；用户品牌/参考/明确选择优先，自定义品牌色仍直接写入 theme.js。缺失或无效场景会报错，不静默回落到某个固定配色。每次选择返回独立主题与系列数组，避免前一稿的图表调整影响下一稿；全套背景一致仍由共享构建器保证。

`node build.js` 只负责构建和 SVG 副本修复。不要把这一步单独成功视为完整验收。

`outline.md` 是内容维护约定，仍由 Agent 与 `build.js` 同步；当前没有 Markdown 到幻灯片的自动编译器。单页修改可比较其他页 XML，但字体、渲染器会影响最终像素，不能保证跨环境像素相同。

动画序列在解析阶段仅展开一次，图表过滤与命名目标共用这一序列。自动编排采用英寸坐标分行并继承已有时间偏移；同时开始的效果按最长持续时间推进正文时钟。段落目标包含所属形状 ID，时间节点有唯一 ID，重复次数使用 OOXML 的千分之一单位。

Agent 在大纲阶段判断每页动效的目的、读序、触发方式和静态例外，再同步 `objectName` 与 `anim.json`。覆盖检查只保证规划没有静默遗漏，不判断讲述顺序是否合理，也不证明播放器能正确执行；转换播放和原生放映分开记录。

QA 覆盖文字启发式溢出与重叠、全部内容对象边界（含组坐标变换和实际表格行列尺寸）、表格占位符、图片格式与内部关系、动画节点/目标/段落范围。`decor-`、`amb-orb-` 与 `glow` 命名前缀只豁免无文字装饰的越界；不豁免文字。旋转后精确轮廓、字体实际替换、视觉质量和原生播放仍需人工验收。

背景与 GIF 光斑共用四边完全透明的径向遮罩。GIF 用统一调色板与抖动缓解色带；图表区和绘图区保持透明，完整样例验证会检查这一点，防止实色底框截断背景。背景、辉光及氛围图片不会加入正文自动进场。

回归入口与实际验证范围见 [validation.md](validation.md)。公开样例构建不读取用户记忆、不消耗生成积分、不要求联网；动效素材默认提供本地 GIF 回退。

## 风格体系

三种风格预设（汇报 / 路演 / 高端）是设计起点而非门槛：Agent 按场景自动选择并说明理由，用户可用自然语言覆盖任意细节。高端风格逐案确定产品主视觉、证据与页型；优先使用现有素材，按缺口选用 AI 概念配图（消耗积分时先告知）。官方案例与归纳见 [发布会与产品介绍设计研究](../.agents/skills/office-agent/references/launch-design-research.md)。

设计 token 统一遵循 BACKGROUND → PRIMARY → ACCENT 三角色模型，见 `references/design-tokens.md`。

## 记忆与适应架构

记忆分为四层，避免把一次性的稿件决策误当成用户长期偏好：

| 层 | 记录内容 | 生命周期 | 用途 |
|---|---|---|---|
| 当前任务 | `brief.md`、`outline.md`、`decision-record.json` | 当前工作区 | 记录本次内容、来源、假设、采用的模板和被应用的偏好 |
| 反馈事件 | 追加式偏好事件 | 本地长期保存 | 记录用户明确喜欢、拒绝、修改或接受的选择 |
| 派生画像 | `profile.md` 与结构化偏好索引 | 可重建 | 汇总颜色、版式、密度、字体、动效和禁忌，并保留来源与置信度 |
| 作品与模板 | `decks.md`、模板目录及选择记录 | 可重建 | 复用用户已接受的作品、场景模板和素材，不复制二进制成品代替源码 |

每次任务按同一闭环运行：

```text
读取当前提示与来源
        ↓
检索画像、反馈事件、已接受作品和候选模板
        ↓
按“当前明确要求 > 用户明确偏好 > 最近接受反馈 > 重复行为 > 默认规则”排序
        ↓
生成可解释的设计决策记录，构建并验证 Office 产物
        ↓
记录用户的接受、修改和拒绝事件
        ↓
在获得长期记忆授权时合并画像，保留旧值、来源、时间和冲突状态
```

偏好必须带有 `scope`、`source`、`confidence`、`observed_at` 和 `status`。`scope` 区分全局、内容场景和单个工作区，避免一次客户稿的配色污染后续任务。明确表达的偏好优先级最高，推断结果只能作为候选，不能覆盖明确要求。旧偏好不会被静默删除，冲突时标记为被取代并保留替代原因。

设计系统从模板目录读取候选色板与版式。候选项包含适用场景、禁用条件、可读性约束、可复用母题、预览和历史接受记录。选择函数返回候选排名、选择来源和偏好版本，结果写入 `decision-record.json`。同一输入、同一偏好快照和同一模板目录必须产生稳定选择，用户明确指定色板或品牌色时直接覆盖自动排名。用户拒绝某个方向后，后续排名会降低该候选，但仍允许用户再次明确选择。

偏好应用与记忆写入分开。构建和验证只读取快照，不在构建过程中修改长期记忆；用户反馈先追加到工作区事件，再由显式授权的记忆更新步骤合并。测试、演示和模拟任务使用隔离的临时记忆目录，不能改变真实画像。

运行时通过统一入口 `scripts/office_agent.py memory ...` 调用 `memory_manager.py`。`memory init` 创建事件日志和派生索引，`memory record` 追加偏好/反馈/模板/交付事件，`memory context` 按作用域、来源置信度和 180 天半衰期生成当前上下文，`memory retract` 追加撤回事件而不改写历史。`memory context --materialize` 将当前上下文写入 `profile.json`、`template-index.json` 和 `delivery-index.json`；Markdown 文件作为人类可读入口。完整文件格式、授权边界和迁移规则见 [`references/memory.md`](../.agents/skills/office-agent/references/memory.md)。`memory/` 与 `decks/` 含个人数据，已由 `.gitignore` 排除，不进入技能分发包。

## 扩展路线

- Lark Slides / Google Slides 输出适配器
- 从 xlsx 数据文件直接驱动数据页
- 风格参考图驱动的模板生成（"照这个风格做"的深化）
- 多语言 deck
