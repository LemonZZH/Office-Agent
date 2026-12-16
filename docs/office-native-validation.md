# Word / Excel 原生打开与验证记录

验证日期：2026-10-31（macOS）。本页记录公开 DOCX / XLSX 样例在本机桌面应用中的代表性流程。原生检查与 LibreOffice 静态渲染分别记录；通过静态渲染不等同于所有 Office 客户端兼容。

## DOCX：`examples/office-report/office-report.docx`

- 应用：Microsoft Word for macOS。
- 打开：修复目录和页码字段的 OOXML 包装后，文件正常打开；窗口显示“兼容性模式”。
- 分页：状态栏显示“第 1 页，共 2 页”；滚动到第二页后，方案摘要、图片、业务边界表和正文均可见，未发现明显溢出。
- 内容：标题、目录字段、图片、表格、来源区和修订内容均能在 Word 页面中显示。
- 退出：关闭文档后回到 Word 的“打开新的和最近使用的文件”界面。
- 边界：没有执行“更新目录”操作，因此目录字段仍显示“更新字段以查看内容”；本次仅验证字段可打开和分页，不宣称目录已在 Word 中更新。

## XLSX：`examples/office-analysis/office-analysis.xlsx`

- 应用：WPS Office for macOS。当前原生应用清单中没有可用的 Microsoft Excel，因此报告明确标注宿主应用。
- 打开与工作表：工作簿正常打开，`月度数据`、`指标汇总`、`来源与口径` 三个工作表可切换；月度数据页显示筛选表头、冻结后的首行区域和收入趋势图。
- 公式结果：`指标汇总` 页显示 B2=638、B3=349、B4=289、B5=0.452978056；选中 B2 时公式栏显示 `=SUM(月度数据!B2:B5)`。
- 原生重算：将 `月度数据!B2` 临时改为 121 后，汇总页 B2 从 638 变为 639，毛利从 289 变为 290，毛利率同步变为 0.453834116；撤销后恢复为 638、289、0.452978056。测试修改未保存。
- 退出：关闭工作簿并选择“不保存”，回到 WPS 首页。
- 边界：本次验证覆盖工作表切换和公式重算；没有进入 Excel/WPS 的打印分页预览，也没有把 WPS 结果扩展为 Microsoft Excel 或其他平台兼容声明。

## 产物与证据绑定

| 样例 | SHA-256 | 报告 |
|---|---|---|
| `office-report.docx` | `2a7b905d31daf997aba07e803e2a18aa52b2e202c90a425c9cf88c4f502bcc0b` | [`office-report.validation.json`](../examples/office-report/office-report.validation.json) |
| `office-analysis.xlsx` | `c93a11d3e15de2b280653ec1ecca7c11f1c22d91b4b0c5d74ba06993b28a85fc` | [`office-analysis.validation.json`](../examples/office-analysis/office-analysis.validation.json) |

本机原始截图和 AX 状态保存在 `.verification/wps-native-2026-10-27/`，包括 `office-report-word-open.*`、`office-report-word-page2.*`、`office-analysis-wps-summary-final.*`、`office-analysis-wps-recalc-mutated.*` 和 `office-analysis-wps-recalc-undo.*`。该目录是本机验证留档，不作为发布包内容。
