# 风格参考图 → theme（"照这个风格做"）

输入 `reference-poster.jpg`（深青底 + 珊瑚强调的虚构品牌海报）：

```bash
python3 ../../.agents/skills/office-agent/scripts/theme_from_image.py reference-poster.jpg --out theme-from-ref.js
python3 ../../.agents/skills/office-agent/scripts/build_deck.py ../quarterly-report \
  --theme theme-from-ref.js --out Q3经营汇报-深海季风参考.pptx --render
```

产出（slide-01 / slide-04 为渲染预览）：同一份汇报构建脚本零改动，自动换上参考图的
深海青背景 0A2D33 + 珊瑚主色 E85F4C + 米白正文——提取的色值见 theme-from-ref.js。

以上命令在本目录执行。主题路径相对调用目录，素材由当前主题重新生成在汇报工作区；动画与 QA 由统一入口完成。仓库根目录的 `npm run verify:examples -- --render` 会重新提取这张参考图的配色并更新本例产物和预览。
