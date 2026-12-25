---
name: Office-Agent Studio Design System
description: Cool Stone & Oxblood — Editorial desktop publishing studio for PPTX, DOCX, and XLSX creation.
colors:
  oxblood: "#7C2D36"
  oxblood-deep: "#63222A"
  oxblood-soft: "#F6ECEE"
  canvas-paper: "#FCFCFB"
  surface-white: "#FFFFFF"
  chrome-stone: "#F3F3F1"
  subtle-stone: "#ECECE9"
  stage-mat: "#E6E6E2"
  ink-obsidian: "#171616"
  ink-graphite: "#575353"
  ink-ash: "#878282"
  format-pptx: "#A84426"
  format-pptx-soft: "#FBF0EC"
  format-docx: "#2C4A6E"
  format-docx-soft: "#EDF2F7"
  format-xlsx: "#265C47"
  format-xlsx-soft: "#ECF4F0"
  status-success: "#265C47"
  status-success-soft: "#ECF4F0"
  status-warning: "#9A5B13"
  status-warning-soft: "#FDF6EB"
  status-danger: "#A92828"
  status-danger-soft: "#FDF2F2"
  code-bg: "#151414"
  code-bar: "#1D1C1C"
typography:
  page-title:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', 'Segoe UI', sans-serif"
    fontSize: "1.5rem"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.025em"
  section-title:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', 'Segoe UI', sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "-0.015em"
  card-title:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', 'Segoe UI', sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "-0.01em"
  body:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', 'Segoe UI', sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.65
    letterSpacing: "0em"
  ui:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', 'Segoe UI', sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.4
    letterSpacing: "0em"
  caption:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', 'Segoe UI', sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 400
    lineHeight: 1.45
    letterSpacing: "0.01em"
  mono:
    fontFamily: "'JetBrains Mono', 'SF Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
    fontSize: "0.6875rem"
    fontWeight: 500
    lineHeight: 1.4
    letterSpacing: "0em"
rounded:
  xs: "4px"
  sm: "6px"
  md: "8px"
  lg: "12px"
  xl: "16px"
  pill: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  2xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.ink-obsidian}"
    textColor: "{colors.canvas-paper}"
    rounded: "{rounded.md}"
    padding: "6px 14px"
  button-primary-hover:
    backgroundColor: "{colors.oxblood}"
    textColor: "{colors.canvas-paper}"
  button-accent:
    backgroundColor: "{colors.oxblood}"
    textColor: "{colors.canvas-paper}"
    rounded: "{rounded.md}"
    padding: "6px 14px"
  button-accent-hover:
    backgroundColor: "{colors.oxblood-deep}"
  button-secondary:
    backgroundColor: "{colors.surface-white}"
    textColor: "{colors.ink-obsidian}"
    rounded: "{rounded.md}"
    padding: "6px 12px"
  composer:
    backgroundColor: "{colors.surface-white}"
    textColor: "{colors.ink-obsidian}"
    rounded: "{rounded.xl}"
    padding: "12px 14px"
  topbar:
    backgroundColor: "{colors.chrome-stone}"
    textColor: "{colors.ink-obsidian}"
    height: "48px"
---

# Design System: Office-Agent Studio

> **单一视觉真源声明（Single Source of Truth）**  
> 本文件是 `Office-Agent` 前端 UI 的唯一设计规范。后续所有页面新增、交互微调、主题换肤与组件重构，**必须严格引用本文档定义的语义令牌**（实现于 [`frontend/src/index.css`](frontend/src/index.css) 的 `@theme` 与 `:root`），**严禁在组件中随意硬编码新的十六进制色值、临时字号或未登记的圆角与阴影**。  
> 若需整体调整品牌主色、中性阶或暗黑模式，**仅需同步修改本文档与 `frontend/src/index.css` 顶部的语义令牌区**，即可全站生效。

---

## Overview

**Creative North Star: "The Editorial Press Desk（冷岩与勃艮第暗红 · 纸质期刊与桌面排版工作室）"**

Office-Agent 不是一个通用 AI 聊天套壳，而是一套面向 **PPTX 演示文稿、DOCX 专业方案、XLSX 动态表格** 的专业桌面文档创作工作台。我们的视觉世界取法经典纸质期刊（The Economist / Monocle）、瑞士平面排版与 macOS Keynote 制图台：用 94% 克制冷峻的冷岩中性纸面让用户正在创作的文档成为绝对主角，只在焦点、关键激活态与品牌锚点处点亮一抹沉稳典雅的**勃艮第暗红（Oxblood `#7C2D36`）**。

我们明确拒绝三类「AI 生成套壳」视觉套路：
- 拒绝蓝紫霓虹渐变、发光描边与深色科技炫光；
- 拒绝泛滥的「奶油米黄 + 墨绿」聊天机器人配色与 ChatGPT 三栏常驻历史侧栏；
- 拒绝 Tailwind 默认高饱和蓝（`#2563EB` / `#1D4ED8`）、纯死灰（`#F3F4F6`）以及多层卡片套卡片（Card-in-Card）。

**Key Characteristics:**
- **文档画布优先（Canvas-First）**：首页是 Keynote / Pitch 风格视觉模板启动台，进入项目后默认展开「左侧 `440px` 紧凑协作栏 + 右侧 65% 点阵制图主画布」。
- **零外部字体阻塞**：完全依赖操作系统原生高清排版字体栈，离线与弱网环境下首屏零阻塞。
- **印刷级低饱和色彩**：主色勃艮第暗红 `#7C2D36` 搭配冷岩灰与低饱和三格式原色，长时间阅读与审稿零视觉疲劳。
- **物理响应与可中断动效**：基于 Emil Kowalski 与 Apple HIG 流体曲线，所有弹层、抽屉支持 `Escape` 即时中断，全面适配 `prefers-reduced-motion` 与移动端安全区。

---

## Colors

全站采用 **「冷岩中性阶（94%）+ 勃艮第暗红主色（4%）+ 印刷级格式/语义色（2%）」** 的克制配比。所有组件必须通过语义变量 / Tailwind v4 `@theme` 类名调用，严禁散写裸 Hex。

### Brand Primary（勃艮第暗红 · Oxblood）

| 语义令牌 | Tailwind 类 | 色值 | 使用场景与规则 |
| :--- | :--- | :--- | :--- |
| `--color-accent` | `bg-accent` / `text-accent` | **`#7C2D36`** | 键盘焦点环（`:focus-visible`）、输入光标（`caret-color`）、品牌强调链接、`@Slide/@Sheet` 锚定标签、选项激活态、主按钮悬停态 |
| `--color-accent-hover` | `hover:bg-accent-hover` | **`#63222A`** | 品牌主色悬停与按压深态 |
| `--color-accent-soft` | `bg-accent-soft` | **`#F6ECEE`** | 激活选项胶囊底色、`@Slide` 锚定条底色、拖拽上传蒙层底色 |
| `--color-accent-border` | `border-accent-border` | `rgba(124, 45, 54, 0.24)` | 品牌强调细描边（如「定向修改此页」按钮、选中态微框） |

### Neutral Surfaces（冷岩中性纸面体系）

| 语义令牌 | Tailwind 类 | 色值 | 使用场景与规则 |
| :--- | :--- | :--- | :--- |
| `--color-canvas` | `bg-canvas` | **`#FCFCFB`** | 全局主纸面底色、对话流阅读区（微温光学白，比纯 `#FFFFFF` 更耐读） |
| `--color-surface` | `bg-surface` | **`#FFFFFF`** | 抬升卡片、弹窗主体、输入框卡片、数据表格主体 |
| `--color-chrome` | `bg-chrome` | **`#F3F3F1`** | 顶部 `48px` 工具栏、滑出式项目抽屉、启动台顶带、弹窗底栏 |
| `--color-subtle` | `bg-subtle` | **`#ECECE9`** | 分段控制器轨道、轻量格式下拉胶囊、用户消息底、标签底色 |
| `--color-stage` | `bg-stage` | **`#E6E6E2`** | 右侧制图画布台底色（配合 `16px` 微弱点阵），精准承托深浅幻灯片与 A4 白纸 |

### Ink & Hairlines（铅墨文字与发丝线）

| 语义令牌 | Tailwind 类 | 色值 | 对比度（对 `#FCFCFB`） | 使用场景 |
| :--- | :--- | :--- | :---: | :--- |
| `--color-ink` | `text-ink` / `bg-ink` | **`#171616`** | **17.6 : 1** | 主标题、核心正文、主按钮默认底色（导出/保存/发送） |
| `--color-ink-secondary` | `text-ink-secondary` | **`#575353`** | **7.5 : 1** | 次级文字、工具栏标签、默认图标色、摘要描述 |
| `--color-ink-muted` | `text-ink-muted` | **`#878282`** | **3.8 : 1** | 时间戳、占位符、弱计数、禁用图标（不用于长段正文） |
| `--color-ink-inverse` | `text-ink-inverse` | **`#FCFCFB`** | — | 深墨/勃艮第底色上的反白文字 |
| `--color-hairline` | `border-hairline` | `rgba(23, 22, 22, 0.08)` | — | 全站标准 `1px` 结构分割线 |
| `--color-hairline-strong` | `border-hairline-strong` | `rgba(23, 22, 22, 0.15)` | — | 输入框边框、悬停态边框、虚线空态框 |

### Office Format Tri-Palette（印刷级文档格式标识色）

仅用于小尺寸格式微标（`ArtifactBadge`）、格式图标与微缩模板预览，**严禁用于整块背景或通用 UI 按钮**：

| 格式 | 语义令牌（主色 / 浅底） | 色值 | 视觉含义 |
| :--- | :--- | :--- | :--- |
| **PPTX** | `--color-pptx` / `--color-pptx-soft` | `#A84426` / `#FBF0EC` | 赭石砖红（演示文稿） |
| **DOCX** | `--color-docx` / `--color-docx-soft` | `#2C4A6E` / `#EDF2F7` | 石板钢蓝（方案文档） |
| **XLSX** | `--color-xlsx` / `--color-xlsx-soft` | `#265C47` / `#ECF4F0` | 松柏暗绿（数据表格） |

### Semantic Status & Code Surface

| 状态 | 语义令牌（主色 / 浅底） | 色值 | 使用场景 |
| :--- | :--- | :--- | :--- |
| **Success** | `--color-success` / `--color-success-soft` | `#265C47` / `#ECF4F0` | QA Passed、视觉审片通过、模型已连接、公式单元格 |
| **Warning** | `--color-warning` / `--color-warning-soft` | `#9A5B13` / `#FDF6EB` | HITL 大纲先审暂停、上下文黄区预警、建议微调 |
| **Danger** | `--color-danger` / `--color-danger-soft` | `#A92828` / `#FDF2F2` | 异常报错、停止生成、删除确认、红区高危告警 |
| **Code IDE** | `--color-code-bg` / `--color-code-bar` | `#151414` / `#1D1C1C` | 源码查看器、Unified Diff 暗色终端面板 |

### Named Color Rules

- **The 94/4/2 Restraint Rule**：冷岩中性色占页面可见面积 ≥ 94%；勃艮第暗红 `#7C2D36` 严格控制在 ≤ 4%（焦点、锚定、关键选中与主按钮交互）；文档与语义状态色 ≤ 2%。
- **The Ink-First Action Rule**：默认主操作按钮（导出、保存、发送、新建）使用深铅墨 `#171616`，悬停或强强调态过渡至勃艮第暗红 `#7C2D36` / `#63222A`，避免满屏鲜红按钮制造压迫感。

---

## Typography

**UI & Editorial Sans**：`-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', 'Segoe UI', sans-serif`（零外部阻塞加载，原生支持 macOS / iOS 光学字距与清晰中文排版）。  
**Data & Code Mono**：`'JetBrains Mono', 'SF Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace`（**仅用于代码、文件名、公式、耗时、页码、Token 与 SHA**，严禁作为装饰性字体用在普通标题或营销标签上）。

### Hierarchy（固定 7 级字阶，禁止在组件内发明零散字号）

| 角色 | 规范大小 | 字重 | 行高 | 字距 | 适用范围 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Page Title** | `24px` (`text-2xl`) | `600` | `1.25` | `-0.025em` | 启动台主标题（全站最大字号） |
| **Section Title** | `15px` (`text-[15px]`) | `600` | `1.35` | `-0.015em` | 弹窗/抽屉标题、正文二级大标题 |
| **Body** | `14px` (`text-sm`) | `400` | `1.65` | `0em` | 对话正文、用户消息、Markdown 段落（最大行宽 `68ch`） |
| **Card Title** | `13px` (`text-[13px]`) | `600` | `1.4` | `-0.01em` | 文档名、模板卡片标题、顶栏标题、项目列表行 |
| **UI Control** | `12px` (`text-xs`) | `500` | `1.4` | `0em` | 按钮、Tab、下拉菜单、表单标签、次级正文 |
| **Caption** | `11px` (`text-[11px]`) | `400` | `1.45` | `0.01em` | 辅助说明、占位提示、时间戳、脚注 |
| **Mono Micro** | `10px–11px` | `500` | `1.3` | `0em` | 格式微标、耗时（`82ms`）、页码（`1 / 5`）、`tabular-nums` |

### Typography Rules

- **Tabular Numerals Everywhere**：所有动态数字（页码、Token 数、耗时、版本号、表格数值）必须加 `tabular-nums`，防止更新时数字抖动。
- **Touch Input Anti-Zoom**：移动端粗指针设备（`@media (pointer: coarse)`）下的 `input` / `textarea` / `select` 强制 `font-size: 16px`，彻底杜绝 iOS Safari 自动放大，同时严禁使用 `user-scalable=no`。

---

## Layout

### Viewport & Shell Architecture

- **全屏应用壳**：`height: 100dvh` + `overflow: hidden` + `overscroll-behavior: none`；内层滚动容器统一使用 `overscroll-behavior: contain`。
- **顶栏高度**：固定 `48px`（`min-h-12`），移动端自动叠加 `pt-[env(safe-area-inset-top)]`。
- **双模式空间切换**：
  1. **启动台模式（无消息）**：全宽单栏滚动，内容容器最大宽度 `1040px`（`max-w-[1040px]`），顶部为 `chrome` 色创建带，下方为「最近编辑的文档（4 列）」与「视觉模板画廊（3 列）」。
  2. **文档工作台模式（有消息）**：
     - 桌面端（`>= 1024px`）：**左侧紧凑协作栏**（`416px` / `xl: 448px`）+ **右侧主文档画布**（`flex-1`，占 60%–68% 视口，常驻可见）；
     - 移动端（`< 1024px`）：全宽对话与输入栏，点击顶栏「画布」展开全屏文档抽屉（附独立双行顶栏与等宽 4 列 Tab）；
     - 历史项目列表统一收纳于左侧滑出抽屉（`280px`，`Escape` 或点击遮罩关闭），不常驻挤占主视野。

### Breakpoints & Spacing Rhythm

| 断点 | 宽度 | 结构响应 |
| :--- | :---: | :--- |
| Mobile | `< 640px` | 单列模板画廊；顶栏隐藏冗余文字仅留核心图标 + 文档标题；输入栏保持单行底栏 |
| Tablet | `640px – 1023px` | 2 列模板画廊；顶栏展示完整模型名；画布仍为全屏抽屉 |
| Desktop | `1024px – 1279px` | 启用左右分栏（`416px` 协作 + 右侧主画布）；顶栏中央显示分段视图切换器 |
| Wide | `>= 1280px` | 协作栏拓宽至 `448px`；顶栏展示 Token 水位计数 |

基础间距以 `4px` 为最小网格（`4 / 8 / 12 / 16 / 24 / 32px`）。

---

## Elevation & Depth

**The Single-Elevation Rule（单一层级声明原则）**：任何卡片或面板只使用一种层级表达——要么是 `1px` 发丝线（`border-hairline`），要么是带垂直偏移的柔和阴影 + 极细描边（`shadow-sheet` / `shadow-canvas`），**绝不在柔和宽阴影下叠加粗实线边框**。

### Shadow Vocabulary

| 令牌 | CSS 值 | 用途 |
| :--- | :--- | :--- |
| `--shadow-control` | `0 1px 2px rgba(23, 22, 22, 0.08)` | 分段控制器激活项、轻量悬浮胶囊 |
| `--shadow-composer` | `0 2px 14px -3px rgba(23, 22, 22, 0.08), 0 0 0 1px rgba(23, 22, 22, 0.10)` | 输入栏静态抬升 |
| `--shadow-composer-focus` | `0 8px 28px -8px rgba(23, 22, 22, 0.14), 0 0 0 1.5px var(--color-accent)` | 输入栏聚焦态（勃艮第暗红精准描边） |
| `--shadow-popover` | `0 12px 36px -8px rgba(23, 22, 22, 0.20), 0 0 0 1px rgba(23, 22, 22, 0.08)` | 格式下拉菜单、策略选项弹层 |
| `--shadow-canvas` | `0 20px 50px -15px rgba(23, 22, 22, 0.26), 0 0 0 1px rgba(23, 22, 22, 0.08)` | 右侧制图台上的 16:9 幻灯片与 A4 纸张 |
| `--shadow-modal` | `0 24px 64px -16px rgba(23, 22, 22, 0.28), 0 0 0 1px rgba(23, 22, 22, 0.08)` | 偏好设置与模板库弹窗 |

### Motion Tokens

- `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)` — 弹层进入、按钮微压（`130ms–200ms`）
- `--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1)` — 左右抽屉滑入（`240ms`）
- **高频无动画原则**：Tab 切换、幻灯片左右翻页、格式单选切换**不加多余入场动画**，保持即时手感。
- **可中断与降级**：所有弹层从 `scale(0.96) + opacity: 0` 出现（严禁 `scale(0)`）；`@media (prefers-reduced-motion: reduce)` 下关闭位移动画。

---

## Shapes

| 级别 | 数值 | 使用场景 |
| :--- | :---: | :--- |
| `rounded-xs` | `4px` | 微缩色块、代码行高亮、微标 |
| `rounded-md` | `6px–8px` | 顶栏按钮、下拉选项行、输入框、表单按钮 |
| `rounded-xl` | `12px` | 模板预览卡、内联交付条、弹窗卡片、制图台幻灯片 |
| `rounded-2xl` | `16px` | 底部主输入栏（Composer）、模态弹窗外框 |
| `rounded-full` | `9999px` | 输入栏操作胶囊、圆形发送键、悬浮翻页器、iOS 开关、Toast |

---

## Components

### 1. Top Studio Toolbar (`App.tsx`)
- **气质**：类似 macOS Keynote / Figma 的冷静铝合金顶栏。
- **结构**：`h-12 bg-chrome border-b border-hairline`；左（品牌 + 项目抽屉 + 文档面包屑）、中（桌面端分段画布切换器）、右（Token 计数 + 模板 + 记忆 + 模型状态 + 主「导出」按钮）。

### 2. Signature Composer (`ChatPanel.tsx`)
- **气质**：一整块纯白悬浮纸面，绝不切分出灰色底栏，绝不平铺超过 4 个按钮。
- **结构**：
  - 顶部上下文区（按需出现）：`@Slide/@Sheet` 勃艮第锚定胶囊 + 带双色色片的模板胶囊；
  - 中部文本区：空态 `overflow-y-hidden` 无虚假滚动条，聚焦时外框平滑过渡为勃艮第暗红；
  - 底部单行操作栏：左 3 控件（`📎` 附件 + `PPTX ▾` 格式弹层 + `选项` iOS 开关弹层）+ 右 1 圆形主发送键 `↑`（始终锚定右下角）。

### 3. Execution Trace (`ProcessTimeline.tsx`)
- **气质**：单条细发丝线垂直日志轨（零嵌套盒子），完成后默认收起为单行摘要（`执行记录 · 5/5 步骤 · 6 次调用 · 审片 9.2/10 · 69.6s`），流式生成或 HITL 暂停时自动展开。

### 4. Hero Document Stage (`WorkbenchPane.tsx`)
- **气质**：点阵制图台（`bg-stage`）承托真实投影文档，底部配悬浮翻页器、勃艮第描边「定向修改此页」胶囊与 Keynote 缩略图胶片条。桌面端展示时，左侧协作栏的交付卡片自动收起预览图，消除左右双份重复预览。

### 5. Flat Overlays (`SettingsModal.tsx`, `TemplateModal.tsx`, `MemoryDrawer.tsx`, `Sidebar.tsx`)
- **气质**：纯白主体、扁平发丝线分组、零装饰性图标方块、顶部简洁页签切换、全部支持 `Escape` 与点击遮罩即时关闭。

---

## Do's and Don'ts

### Do:
- **Do** 在新增或修改任何颜色时，先查 `DESIGN.md` 与 `frontend/src/index.css` 中的 `@theme` 语义类（`bg-canvas`、`bg-chrome`、`text-ink`、`text-accent`、`bg-accent-soft` 等）。
- **Do** 仅将勃艮第暗红 `#7C2D36` 用作焦点、选中、锚定与关键强调，保持全站 94% 以上的冷岩中性呼吸感。
- **Do** 为所有按钮和可点击项加上 `.press-tactile`（`:active` 缩放 `0.975`）、`touch-action: manipulation` 与清晰的 `:focus-visible` 焦点环。
- **Do** 在交付任何前端改动前跑通 `npx tsc --noEmit && npm run build` 与 `unslop-anything detect frontend/src --platform web --json`（必须 `0 findings / exit 0`）。
- **Do** 当你想整体更换品牌主色或推出暗色模式时，**只改 `DESIGN.md` 与 `frontend/src/index.css` 的令牌定义区**，不逐文件散改色值。

### Don't:
- **Don't** 在任何 TSX 组件里硬编码未登记的 Tailwind 裸色（如 `bg-blue-600`、`text-[#1D4ED8]`、`bg-[#FAF9F6]`、`bg-[#255E57]`）。
- **Don't** 在标题上方放 Eyebrow / Kicker 徽章，或在圆角卡片单侧加竖条装饰线（`border-l-2` / `w-0.5`）。
- **Don't** 在弹窗或抽屉头部放彩色圆角图标底块，或把 3 层边框盒子嵌套在一起。
- **Don't** 在底部输入栏平铺超过 4 个操作按钮，或放置无文字说明的神秘纯图标开关。
- **Don't** 引入外部阻塞式 Web Font（如 `fonts.googleapis.com`），也不得用 `user-scalable=no` 禁用无障碍缩放。
