# 经营分析 XLSX

用 `workbook.json` 生成可编辑 XLSX，包含多表、跨表公式、筛选、冻结窗格、条件格式和图表。

```bash
python3 ../../tools/office_agent.py build examples/office-analysis --type auto
python3 ../../tools/office_agent.py validate examples/office-analysis/office-analysis.xlsx --type auto
```

数据是公开演示数据，不代表真实经营结果。

本机原生检查：WPS Office macOS 已打开并确认三张工作表、跨表公式结果和退出流程；临时把收入 120 改为 121 后汇总 638→639，撤销后恢复原值。Microsoft Excel 原生检查与打印分页预览未执行。详见 [`docs/office-native-validation.md`](../../docs/office-native-validation.md) 与 `office-analysis.validation.json`。
