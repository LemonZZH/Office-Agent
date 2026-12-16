# AWS Well-Architected Review 服务方案 · 公开资料包

核实日期：2026-10-27。用途：可复做客户方案的事实材料。所有事实均由官方来源转述，下面的 P 类内容是本方案原创建议，不是厂商承诺。未复制官网整图、产品照片、logo或模板，也不包含私有客户资料。

受众假设：云平台负责人、架构师、业务系统Owner与技术管理层。

## 事实与建议锚点

<a id="WA-C01"></a>
### WA-C01 · official_fact
AWS Well-Architected Framework用于对照云架构最佳实践识别改进领域；评审是建设性的架构对话。

适用页：1, 2。限制：不是审计机制、合规认证或业务成功保证。

来源 [WA-S01 · AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html)，定位：Introduction, publication date Nov 6 2024。
来源 [WA-S03 · The review process](https://docs.aws.amazon.com/wellarchitected/latest/framework/the-review-process.html)，定位：Review approach / Lifecycle / Issue prioritization。

<a id="WA-C02"></a>
### WA-C02 · official_fact
框架的六个支柱为卓越运营、安全、可靠性、性能效率、成本优化和可持续性。

适用页：3。限制：六个支柱不是六项认证，也不是本稿的成熟度评分。

来源 [WA-S02 · Pillars of the framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/the-pillars-of-the-framework.html)，定位：Pillars。

<a id="WA-C03"></a>
### WA-C03 · official_fact
评审应识别关键问题和改进领域，结合业务语境排列优先级，并随架构变化持续更新。

适用页：4, 6, 7, 9。限制：本方案的会议组织和交付清单为原创建议，没有固定工期或节省比例承诺。

来源 [WA-S03 · The review process](https://docs.aws.amazon.com/wellarchitected/latest/framework/the-review-process.html)，定位：Review approach / Lifecycle / Issue prioritization。

<a id="WA-C04"></a>
### WA-C04 · official_fact
WA Tool支持定义工作负载、回答架构支柱问题，并给出包含问题优先级的改进计划。

适用页：4, 6, 7。限制：依赖输入与参与人的证据质量；不等于自动探测全部资源或自动整改。

来源 [WA-S04 · AWS WA Tool FAQs](https://aws.amazon.com/well-architected-tool/faqs/)，定位：What can I do / Get started / Availability and pricing。

<a id="WA-C05"></a>
### WA-C05 · official_fact
官方工作负载定义包含业务价值、评审负责人、运行环境和区域等信息。

适用页：2, 5, 10。限制：资料范围需按客户授权确认，不能据此要求提交凭据、密钥或生产数据。

来源 [WA-S05 · Defining a workload in AWS WA Tool](https://docs.aws.amazon.com/wellarchitected/latest/userguide/define-workload.html)，定位：Workload definition / Review owner / Environment / Regions。

<a id="WA-C06"></a>
### WA-C06 · official_fact
AWS Well-Architected Tool没有额外收费，底层AWS资源仍按其使用收费。

适用页：资料包备用（改稿前未入片）。限制：只适用于WA Tool，不等于咨询、整改实施或AWS资源均免费。

来源 [WA-S04 · AWS WA Tool FAQs](https://aws.amazon.com/well-architected-tool/faqs/)，定位：What can I do / Get started / Availability and pricing。

<a id="WA-P01"></a>
### WA-P01 · original_proposal
本方案建议以一个明确工作负载开展证据收集、访谈、风险条目确认、改进责任分配与复查。

适用页：1, 4, 5, 6, 7, 8, 9, 10。限制：原创专业服务方案，非AWS官方报价、合作伙伴资质声明或已完成客户服务。


## 原创与许可

本材料包的叙事、事实转述与原生示意图由 Office-Agent 原创，随仓库 MIT 许可。产品名称和商标归各权利人。官方网页和PDF只保留链接、定位与必要事实，没有整篇转载；外部页面原有版权不因引用而转移。未使用第三方图片或付费字体。

## 同资料复做约束

依照本资料包事实与限制条件，面向上述受众制作10页可编辑方案。不得添加未给定的真实客户、独立实测、ROI、节省比例、交付期限或认证结果。每页标明claim id，原创示意图标识为示意；官方事实与建议的实施范围明确区分。
