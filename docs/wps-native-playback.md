# WPS 原生放映检查

验证环境：macOS WPS Office，入口为“幻灯片放映 → 观看放映”或放映功能区的“从头开始”。检查日期为 2026-10-27 至 2026-10-28。每份样例只做代表性流程检查：打开、首屏、向前翻页、观察已规划的内容动效、向后翻页和退出。它不代表 134 页全部动画逐页认证。

## 结果

| 样例 | 页数 | 文件 | 结果 | 现场观察 |
|---|---:|---|---|---|
| Grafana 客户观测方案 | 10 | `examples/customer-solutions/grafana-observability/Grafana-客户观测方案.pptx` | 通过 | p1→p2；p2 数据源卡片、连接器、Grafana 与运维卡片分步出现；上一页回到 p1；Escape 回到编辑器 |
| 动效能力演示 | 9 | `examples/effects-showcase/动效能力演示.pptx` | 通过（代表性） | p1→p2；p2 八张卡片按内容组进入；返回并退出放映成功 |
| 星尘 ST2 发布会 | 10 | `examples/premium-st2/星尘ST2-发布会.pptx` | 通过（代表性） | 封面自动进场；p1→p2；返回到封面；Escape 回到编辑器 |
| Q3 汇报默认主题 | 11 | `examples/quarterly-report/Q3经营汇报-智能喂食器业务.pptx` | 通过（代表性） | 封面进场；p1→p2；返回到封面；Escape 回到编辑器 |
| Q3 汇报深空蓝金 | 11 | `examples/quarterly-report/skins/dark/Q3经营汇报-深空蓝金.pptx` | 通过（代表性） | 封面进场；p1→p2；返回到封面；Escape 回到编辑器 |
| Q3 汇报曜石金 | 11 | `examples/quarterly-report/skins/gold/Q3经营汇报-曜石金.pptx` | 通过（代表性） | 封面进场；p1→p2；使用 WPS 放映界面切换查看；返回到封面；Escape 回到编辑器 |
| Q3 汇报原生浅底 | 11 | `examples/quarterly-report/skins/solid/Q3经营汇报-原生浅底.pptx` | 通过（代表性） | 封面进场；p1→p2；返回到封面；Escape 回到编辑器 |
| 深海季风参考风格 | 11 | `examples/style-from-image/Q3经营汇报-深海季风参考.pptx` | 部分通过 | 已确认 p1↔p2 和放映界面；本轮 Escape 回到 WPS 首页，未把编辑器回归作为通过证据 |
| 灵犀会议机路演 | 12 | `examples/pitch-lingxi/灵犀会议机-天使轮路演.pptx` | 部分通过 | 已确认进入、p1→p2、p2 内容动效和退出；向后翻页未形成可靠证据 |
| 亲和型产品介绍·暖米绿 | 6 | `examples/friendly-product/亲和型产品介绍-暖米绿模板.pptx` | 通过（代表性） | p1→p2；封面与第 2 页入场内容可见；返回 p1；Escape 回到编辑器 |
| 亲和型产品介绍·奶油杏橙 | 6 | `examples/friendly-product/skins/apricot/亲和型产品介绍-奶油杏橙模板.pptx` | 部分通过 | 已进入 WPS；现有证据停在封面入场帧，未形成可靠的 p1→p2、回退和退出闭环 |
| 亲和型产品介绍·柔和青绿 | 6 | `examples/friendly-product/skins/teal/亲和型产品介绍-柔和青绿模板.pptx` | 通过（代表性） | 等待封面入场完成后确认 p1→p2（页码 02）；返回 p1；Escape 回到编辑器 |
| Arduino Opta 工业控制方案 | 10 | `examples/customer-solutions/arduino-opta/Arduino-Opta-工业控制方案.pptx` | 部分通过 | 已打开编辑器并观察到封面元素入场；WPS 菜单状态不稳定，未形成可靠的 p1→p2、回退和退出闭环 |
| AWS Well-Architected Review 服务方案 | 10 | `examples/customer-solutions/aws-well-architected-review/AWS-Well-Architected-Review-服务方案.pptx` | 未执行 | — |

## 证据与复现

原始 WPS 截图和 AX 状态保存在被忽略的 `.verification/wps-native-2026-10-27/`。代表性证据按样例前缀保存，例如 `quarterly-dark-final-*`、`quarterly-gold-*`、`quarterly-solid-*`、`premium-st2-*-confirmed`、`effects-*`、`friendly-sage-*`、`friendly-teal-confirm-*` 和 `style-final-*`。公开报告同时记录当前工作树 SHA-256 与放映证据对应的 `observed_sha256`。2026-10-31 为接入背景一致性闸门重新运行了 `npm run verify:examples`，没有打开或放映 PPT；因此表内通过/部分通过结论仍对应放映时的精确二进制，当前哈希已更新但需要再次进入 WPS 才能把证据重新绑定到当前二进制。

复现步骤：在 WPS 打开对应 PPTX，选择“幻灯片放映 → 观看放映”，等待首屏进入完成后按 Right 观察内容分组，再按 Left 验证返回；按 Escape 退出并确认编辑器或 WPS 首页状态。右键或鼠标点击可能落在幻灯片画布上，推荐使用最新 AX 状态中的菜单/按钮索引或放映界面按钮。

## 边界

本记录覆盖 macOS WPS 的代表性流程。PowerPoint、Windows/Linux WPS、所有页面逐页播放、每种滤镜的逐帧效果以及 MP4 的真实播放仍需分别检查。GIF 页面只记录画面可见和静态布局；没有把静态预览或 XML 动画节点当作播放器证明。
