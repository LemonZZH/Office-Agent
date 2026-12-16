# Grafana 客户观测方案 · 验证记录

制作：Office-Agent 项目定义的 Office-Agent，在Codex Desktop实际摄入、规划、生成和改稿。受众是示例假设。未取得宿主精确模型标识，不编造外部模型或真人反馈。

## 实际执行

先读Agent/主技能、企业产品storyboard、友好设计/配色与presentations规范，联网核实官方事实，再落盘brief/outline/motion。初版用源码技能的build_deck.py构建渲染，证据见 revisions/source-entry-prototype.json；它与最后安装版执行分开记录。初版全页查看后修了节点留白与Grafana连线/开放页型。

最后的 baseline→局部改稿→品牌改稿三轮在仓库外、带空格及中文的工作区，通过独立安装技能的 scripts/office_agent.py build --render 实际完成；安装目录有自身依赖。每轮重新生成PPTX、注入anim.json、检查真实内容动效覆盖、运行QA并渲染，没有把已有成品改名充当生成。逐轮命令、UTC时间、源码与产物哈希、逐页比较在 revisions/execution.json。公开记录使用路径占位，真实命令和日志保存在维护者的ignored验证目录。

Grafana没有参与最后两份的排印修改。

## 两轮改稿结果

第一轮请求见 revisions/requests.json。仅第8页新增一项条件说明及对应claim锚点，内容、outline、source页映射与成品备注同步。baseline与round_1逐页比较：slide XML、notes XML和PNG都只有p8变化；几何、动效目标和背景未变。其他9页PNG字节一致。

第二轮在theme.js改全局品牌色。round_1与round_2比较：10页的slide XML和PNG全部变化；将srgbClr颜色值归一后的完整slide XML全部一致，notes、对象几何、动效目标和BG全部一致。事实与信息关系保留。

源码快照在 revisions/baseline-source、revisions/round-1-source；当前工作区就是最终品牌稿源码。中间二进制不重复提交；可用同级 reproduce_edits.py 在全新外部目录重放三轮。

## 结构、资料与字体

10页均通过每轮统一构建QA；每份有9页原生内容动效、p10有完整收束讨论的静态理由，当前一共56个内容效果。逐preset检查没有重复进场目标。全套为原生文字、线条、色块和表格，原生图表数量0，没有编造图表数据或第三方图片。

10页均有演讲备注。已逐页检查：可见claim id、备注里的claim id、官方来源URL和限制条件一致；source.md的显式锚点与source.json的页码映射完整。官方事实与P类原创建议分开；没有客户实测、ROI、认证或合同承诺。关键产品/服务内容为：数据后端与Grafana职责、查询到面板机制、Explore差异、告警链路和部署/权限条件。

实际渲染使用Noto Sans CJK SC与Noto Sans。doctor通过，pdffonts显示PDF使用NotoSansCJKsc-Regular/Bold及NotoSans-Regular/Bold，没有macOS专有字体。字体不随PPTX内嵌，重建和目标机器需准备字体。

## 静态视觉

最终10页全尺寸PNG均由制作Agent逐页查看，逐页观察和PNG哈希在 visual-review.json。另有队内独立Agent完整查看Grafana+Opta共20页和AWS10页；这是Agent静态审查，不是独立真人盲评。所提p8短尾行已修整复查。未见阻断级溢出、遮挡、缺字、背景跳变、压字或断裂箭头。

实际参考采用其留白、字阶与开放布局原则；本稿使用原创原生结构和事实表，没有参考摄影与模板资产，也不宣称像素等同或优于竞品。

## 动效触发与四层范围

p1、p3自动完成内容揭示；p2、p4–p8各需1次内容点击；p9需2次内容点击；p10静态停留。 p1–p9都有进入页面后的自动开场；上述点击次数只指内容揭示，不包含普通翻页。标题、来源、页码和适用条件保持可见。完整播放需要讲者执行点击节点，编辑预览或自动开场不代表全页动效完成。

| 层级 | 本次证据与结论 |
|---|---|
| 结构检查 | 已通过：包关系、原生timing/trigger、目标存在、逐页内容覆盖、无重复entrance、来源/备注映射。 |
| 静态渲染 | 已通过：LibreOffice转PDF、Poppler生成全部10页PNG，并逐页查看；精选preview提交，完整render为可重建中间物。 |
| 转换后播放 | 未执行；PDF/PNG只用于静态，不证明触发或播放时序。 |
| PowerPoint/WPS原生放映 | WPS Office macOS 代表性流程已通过：从“幻灯片放映 > 观看放映”进入，验证 p1→p2、p2 分两步内容动画、上一页回到 p1，以及 Escape 退出回编辑器。逐步证据见 [.verification/native-playback-grafana.json](../../../.verification/native-playback-grafana.json)。PowerPoint、转换后播放和其他公开套牌仍未执行。 |

当次整个PPTX哈希见revisions/execution.json；重建可能因ZIP时间或元数据而改变。根目录相邻.validation.json绑定最后一次实际构建文件。以上改稿隔离结论依据逐页XML、备注、几何、去颜色XML与PNG差异。
