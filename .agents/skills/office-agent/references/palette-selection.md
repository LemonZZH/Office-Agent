# Agent 默认多配色与按内容选色

本规则适用于 Agent 后续所有 PPT 任务。某个案例的暖米绿只是一个已选案例，不能变成所有任务的固定配色。默认能力是“多套颜色组合＋内容场景选择”，由 Agent 读取材料后自行判断，用户无需每次挑颜色。

## 选择顺序

1. 用户明确指定的颜色、品牌规范或参考模板优先；按该约束定制 theme.js，检查可读性和整套一致性。
2. 未指定时，读取实际内容、受众、演示目的与信息密度，确定主场景；不要仅凭文件名、一个关键词或“高端/路演”标签选色。
3. 按下表选择候选。内容跨多个领域时，以整份演示的主要受众与目的为准：技术产品的客户销售介绍可用 service；以架构和性能解释为主则用 technical；以经营数据和比较为主则用 report。
4. 检查原始界面、图表系列、风险语义色、投影对比度是否协调，需要时在同一配色上微调。文字和风险色保持足够深，不能为柔和感牺牲可读性。
5. 在 brief 中记录“主场景＋主要内容/受众依据＋选中色板＋必要调整”。一旦确定，整套使用同一 BG、字体和强调色，不逐页自动换配色。

场景判断由 Agent 自行完成，不把选色变成每次制作的必答题。材料不完整时，按受众和目的作合理假设并写明；只有缺失信息会改变任务结论或用户要求先选方向时才等待。

## 默认配色库

下表是本项目的设计选择规则，不宣称颜色与行业存在必然心理关系。

| 主场景 | scenario | 默认组合 | 底色 / 主色 / 强调色 |
|---|---|---|---|
| 企业管理、审批合规、公共服务 | governance | 暖米白与鼠尾草绿 | F7F6F1 / 3F6A5C / 965D3C |
| 客户沟通、消费服务、生活方式 | service | 奶油白与杏橙 | FCF7F0 / 8A5438 / 476B60 |
| 软件产品、数字运营、业务流程 | software | 珍珠白与柔和青绿 | F3F8F5 / 2E7068 / 965D3C |
| 工程制造、技术架构、科研说明 | technical | 暖白与雾蓝 | F4F8FC / 426880 / 965D3C |
| 教育培训、知识讲解、创意分享 | education | 暖白与雾紫 | F8F5FB / 75618D / 477168 |
| 财务经营、数据复盘、密集比较 | report | 清瓷白与石墨灰 | F7F8F9 / 535F6B / 5C755F |

藏蓝、黑金等已有深色样例可保留供明确需求参考；“发布会、高端、融资”本身不会自动触发深色背景。没有明确品牌或用户要求时，先从上述多套浅色组合中按内容选择。

## 构建时使用

```javascript
const path = require("node:path");
const { selectPalette } = require(path.join(process.env.OFFICE_AGENT_SKILL_ROOT, "themes/palette-catalog.js"));
module.exports = {
  ...selectPalette({ scenario: "technical" }), // 本次 brief 判定的内容场景，示例不是全局固定值
  W: 13.333333, H: 7.5, M: 0.72,
  FONT: "微软雅黑", FONT_DISPLAY: "微软雅黑", FONT_LATIN: "Arial",
};
```

用户明确选择库中的另一套时，传 `paletteId`，例如 `selectPalette({ scenario: "report", paletteId: "apricot" })`；显式选择优先。用户给定任意品牌色时，直接按品牌编写 theme.js，不强行套用目录里的颜色。

`selectPalette` 只负责稳定映射和校验：缺失/无效场景或色板会报错，不悄悄落回鼠尾草绿；每次返回独立主题。它不对原始文档做关键词分类，语义判断由读取内容的 Agent 完成。原三套亲和主题仍可从 `friendly-palettes.js` 导入，用于已明确选择的样例和历史工作稿。

## 让选择逐渐贴近用户

Agent 可以把已经解析好的用户偏好传给 `selectPalette`，但主题目录不负责读取或写入用户记忆。偏好应来自获授权的运行时上下文，建议使用版本化结构：

```javascript
const preferences = {
  version: 1,
  palette_preferences: [
    { id: "teal", polarity: "positive", score: 2.4 },
    { id: "graphite", polarity: "negative", score: 1.0 },
  ],
  scenario_preferences: { software: ["teal", "sage"] },
  avoid_palette_ids: ["graphite"],
  recent_palette_ids: ["teal", "sage"],
};
const theme = selectPalette({ scenario: "software", preferences });
```

`scenario` 仍然决定内容默认值。偏好只在未显式指定 `paletteId` 时参与排序，用户当前明确选择始终优先。`rankPalettes({ scenario, preferences })` 可用于在 brief 中记录候选及原因；返回主题中的 `PALETTE_SELECTION` 保存来源、请求值和排序摘要，方便复盘。适配器只做确定性排序，不把一次临时选择永久写回画像，也不把测试或演示输入当成用户偏好。
