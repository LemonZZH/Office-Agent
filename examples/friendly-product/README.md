# 亲和型产品介绍模板

6 页原创、原生可编辑模板；三套浅色主题共用同一 build.js。每份文件内部保持同一背景色，局部面板只表达产品区域或信息归属。模板中的协同工作台和数字均为虚构演示，不包含客户材料。

| 暖米白与鼠尾草绿（本样例展示） | 奶油白与杏橙 | 珍珠白与柔和青绿 |
|---|---|---|
| ![暖米绿](preview/slide-01.png) | ![奶油杏橙](skins/apricot/slide-01.png) | ![柔和青绿](skins/teal/slide-01.png) |

版式覆盖价值主张封面、三方职责、单一数字、原生比较、连续流程与收束。字体、布局与数据可直接编辑，正式使用时替换演示内容并重新核对来源。

三套主题共用 `anim.json`：前五页分别按产品区域、职责组、数值与单位、比较行和流程阶段进场，统一慢速淡入切换；封底在 `static_slides` 声明为静态。构建器核对逐页内容动效，不能仅靠切换通过。静态预览不展示动画，原生放映需在目标播放器检查。

```bash
python3 .agents/skills/office-agent/scripts/build_deck.py examples/friendly-product \
  --out examples/friendly-product/亲和型产品介绍-暖米绿模板.pptx --render
python3 .agents/skills/office-agent/scripts/build_deck.py examples/friendly-product \
  --theme examples/friendly-product/theme-apricot.js \
  --out examples/friendly-product/skins/apricot/亲和型产品介绍-奶油杏橙模板.pptx --render
python3 .agents/skills/office-agent/scripts/build_deck.py examples/friendly-product \
  --theme examples/friendly-product/theme-teal.js \
  --out examples/friendly-product/skins/teal/亲和型产品介绍-柔和青绿模板.pptx --render
```

仓库根目录运行；渲染依赖见根 README。`npm run verify:examples -- --render` 会构建三套结果并更新预览。

参考拆解及适用边界见[亲和型产品设计](../../.agents/skills/office-agent/references/friendly-product-design.md)。只借鉴层级、留白与温暖中性色，不复制第三方模板、照片或装饰资产。目标环境缺少 Hiragino Sans GB 时，先替换 theme.js 的字体并重新渲染验证。
