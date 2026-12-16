# Arduino Opta 工业控制方案 · 公开资料包

核实日期：2026-10-27。用途：可复做客户方案的事实材料。所有事实均由官方来源转述，下面的 P 类内容是本方案原创建议，不是厂商承诺。未复制官网整图、产品照片、logo或模板，也不包含私有客户资料。

受众假设：设备制造商、自动化工程师与工厂技术负责人。

## 事实与建议锚点

<a id="AO-C01"></a>
### AO-C01 · official_fact
Opta是Arduino与Finder合作设计的micro PLC，面向工业物联网、楼宇及工业自动化等场景。

适用页：1, 2。限制：应用定位不等于在某一产线或安全功能中已经验收。

来源 [AO-S01 · Arduino Opta hardware](https://docs.arduino.cc/hardware/opta/)，定位：Features / Variants / Programming languages。

<a id="AO-C02"></a>
### AO-C02 · official_fact
基础Opta提供8路模拟/数字输入与4路常开继电器输出。

适用页：1, 2, 3, 8, 10。限制：本稿不把最大电流标称当作任意负载可用；端子、额定值和保护按最新版数据表核对。

来源 [AO-S02 · Arduino Opta collective datasheet](https://docs.arduino.cc/resources/datasheets/AFX00001-AFX00002-AFX00003-datasheet.pdf)，定位：Modified 21/10/2026; pp.4–8; sections 1, 3, 4。

<a id="AO-C03"></a>
### AO-C03 · official_fact
Lite带Ethernet与USB-C；RS485型号增加RS-485；WiFi型号在此基础上增加Wi-Fi和Bluetooth Low Energy。

适用页：4, 6, 10。限制：型号是硬件连接差异，不预设现场协议、无线覆盖、适用认证与网络准入。

来源 [AO-S01 · Arduino Opta hardware](https://docs.arduino.cc/hardware/opta/)，定位：Features / Variants / Programming languages。
来源 [AO-S02 · Arduino Opta collective datasheet](https://docs.arduino.cc/resources/datasheets/AFX00001-AFX00002-AFX00003-datasheet.pdf)，定位：Modified 21/10/2026; pp.4–8; sections 1, 3, 4。

<a id="AO-C04"></a>
### AO-C04 · official_fact
Opta支持Arduino sketch及PLC IDE的IEC 61131-3语言，包括LD、SFC、FBD、ST和IL。

适用页：5。限制：开发工具、设备许可激活和目标版本兼容性要按官方流程确认。

来源 [AO-S01 · Arduino Opta hardware](https://docs.arduino.cc/hardware/opta/)，定位：Features / Variants / Programming languages。
来源 [AO-S03 · Arduino PLC IDE documentation](https://docs.arduino.cc/software/plc-ide/)，定位：Programming / Setup and Device License Activation。

<a id="AO-C05"></a>
### AO-C05 · official_fact
数据表列出12–24 VDC供电、−20至50°C工作温度和IP20防护等级。

适用页：7。限制：为设备标称范围，不代表整柜或整线认证；安装环境、散热与电气设计需工程验证。

来源 [AO-S02 · Arduino Opta collective datasheet](https://docs.arduino.cc/resources/datasheets/AFX00001-AFX00002-AFX00003-datasheet.pdf)，定位：Modified 21/10/2026; pp.4–8; sections 1, 3, 4。

<a id="AO-C06"></a>
### AO-C06 · official_fact
继电器输出没有内置短路保护，数据表要求外接熔断器。

适用页：资料包备用（改稿前未入片）。限制：依据数据表3.6 Outputs；不构成具体接线或熔断器选型设计。

来源 [AO-S02 · Arduino Opta collective datasheet](https://docs.arduino.cc/resources/datasheets/AFX00001-AFX00002-AFX00003-datasheet.pdf)，定位：Modified 21/10/2026; pp.4–8; sections 1, 3, 4。

<a id="AO-P01"></a>
### AO-P01 · original_proposal
建议先用台架验证I/O映射、断网行为和异常回退，再按现场安全与负载要求决定试产范围。

适用页：6, 8, 9, 10。限制：原创验证方案，不是已执行硬件测试、不保证免改造或停机收益。


## 原创与许可

本材料包的叙事、事实转述与原生示意图由 Office-Agent 原创，随仓库 MIT 许可。产品名称和商标归各权利人。官方网页和PDF只保留链接、定位与必要事实，没有整篇转载；外部页面原有版权不因引用而转移。未使用第三方图片或付费字体。

## 同资料复做约束

依照本资料包事实与限制条件，面向上述受众制作10页可编辑方案。不得添加未给定的真实客户、独立实测、ROI、节省比例、交付期限或认证结果。每页标明claim id，原创示意图标识为示意；官方事实与建议的实施范围明确区分。
