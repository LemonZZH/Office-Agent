# AWS Well-Architected Review 服务方案

[下载可编辑PPTX](AWS-Well-Architected-Review-服务方案.pptx) · [同资料任务](task.md) · [公开事实包](source.md) · [验证记录](validation.md)

10页，面向云平台负责人、架构师、业务系统Owner与技术管理层。工作负载定义、六支柱问题框架、WA Tool与咨询/整改区别、证据/风险条目/责任与复查。 原生图示为自行创作的方案示意，无厂商整图、未授权照片或客户私有材料。

![封面](preview/slide-01.png)

## 复做与持续修改

先读 [source.json](source.json)、[brief](brief.md)、[outline](outline.md) 和 [motion](motion.md)。事实与P类原创建议有明确边界；关键数字/结论用claim id、官方URL及条件映射到成品备注。源码入口是build.js，内容与主题分别在content.json/theme.js；动效目标在anim.json。

安装技能及依赖后，准备 Noto Sans CJK SC / Noto Sans（开放字体，未随本目录分发或内嵌）。可通过PPT_FONT_DIR指定额外字体目录。使用你的实际安装根：

```bash
python3 "$SKILL_ROOT/scripts/office_agent.py" doctor
python3 "$SKILL_ROOT/scripts/office_agent.py" build examples/customer-solutions/aws-well-architected-review --render
```

两轮真实改稿的请求、源码快照和差异在 [revisions/requests.json](revisions/requests.json) 与 [execution.json](revisions/execution.json)。第一轮局部补第8页条件，第二轮全局品牌换色；演示品牌色不是厂商标准色声明。重放命令见[总说明](../README.md#重放两轮自然语言改稿)。中间PPTX不重复提交；公开路径已占位处理，哈希与执行时间为真实记录。

## 讲解与验证

p1自动完成内容揭示；p2–p9各需1次内容点击；p10静态停留。 点击次数不含普通翻页。标题、来源和限制常驻；p10完整收束静态停留。

结构QA、资料/备注映射、全10页静态渲染和逐页自查已通过，队内独立Agent也做了静态审查。转换后播放、PowerPoint/WPS原生放映未验证。没有三名真人盲评、真实客户实施结果或竞品胜负结论。

每次重建的ZIP时间/元数据可能改变PPTX总哈希；revisions里的哈希标识当次改稿历史，相邻的.validation.json绑定最后一次实际构建。

## 官方资料

核实于2026-10-27。官网latest文档可能更新，使用前按source.json的版本与限制复核。

- [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html)：Introduction, publication date Nov 6 2024。
- [Pillars of the framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/the-pillars-of-the-framework.html)：Pillars。
- [The review process](https://docs.aws.amazon.com/wellarchitected/latest/framework/the-review-process.html)：Review approach / Lifecycle / Issue prioritization。
- [AWS WA Tool FAQs](https://aws.amazon.com/well-architected-tool/faqs/)：What can I do / Get started / Availability and pricing。
- [Defining a workload in AWS WA Tool](https://docs.aws.amazon.com/wellarchitected/latest/userguide/define-workload.html)：Workload definition / Review owner / Environment / Regions。

叙事、转述和原创原生图示随仓库MIT许可；产品名称与商标归各权利人。官方页面原有版权不因引用转移。
