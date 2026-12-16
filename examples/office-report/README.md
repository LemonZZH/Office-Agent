# 结构化业务方案 DOCX

用 `document.json` 生成可编辑 DOCX，包含目录字段、标题层级、表格、图片、来源区和修订记录。

```bash
python3 ../../tools/office_agent.py build examples/office-report --type auto
python3 ../../tools/office_agent.py validate examples/office-report/office-report.docx --type auto
```

内容是公开演示材料，不代表任何客户结论。

本机原生检查：Microsoft Word macOS 已打开并确认 2 页分页、图片/表格/来源内容和退出流程；目录字段未在本轮执行更新，且窗口显示“兼容性模式”。详见 [`docs/office-native-validation.md`](../../docs/office-native-validation.md) 与 `office-report.validation.json`。
