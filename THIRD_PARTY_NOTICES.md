# 第三方许可与素材 / Third-party notices

Office-Agent 自有源码及原生创建的图示、版式遵循根目录 [MIT License](LICENSE)，版权声明为 Office-Agent contributors。该许可不重新许可第三方软件、字体、商标、官方文档或用户导入素材，也不表示得到产品厂商背书。

## 独立安装的运行时

`package-lock.json` 锁定的 JavaScript 依赖保留各自许可。当前锁文件包含：

| 组件 | 许可标记 |
|---|---|
| PptxGenJS 4.0.1 | MIT |
| JSZip 3.10.2 | MIT OR GPL-3.0-or-later |
| pako 1.0.11 | MIT AND Zlib |
| https 1.0.0、inherits 2.0.4 | ISC |
| 其余当前锁定包：@types/node、core-util-is、image-size、immediate、isarray、lie、process-nextick-args、queue、readable-stream、safe-buffer、setimmediate、string_decoder、undici-types、util-deprecate | MIT |

`requirements.txt` 给出 Python 依赖范围，不是完整版本锁。当前检查环境中的包元数据为：python-pptx 1.0.2（MIT）、python-docx 1.2.0（MIT）、openpyxl 3.1.x（MIT）、Pillow 12.0.0（MIT-CMU）、defusedxml 0.7.1（PSFL）、lxml 6.1.3（BSD-3-Clause）。后续安装版本及 wheel 内 libxml2/libxslt 等子组件仍应以该发行包随附的 LICENSE/NOTICE 为准。这张表是依赖说明，不替代实际再分发时须保留的版权全文。

Node.js、Python、[LibreOffice](https://www.libreoffice.org/licenses/)、[Poppler](https://poppler.freedesktop.org/) 及字体另行安装，不包含在技能压缩包内。LibreOffice 主要适用 MPL 2.0，并含其他许可组件；Poppler 及其数据、运行时各自适用随发行版提供的许可。CI 安装的 [Noto CJK 字体](https://github.com/notofonts/noto-cjk/blob/main/Sans/LICENSE) 适用 SIL Open Font License 1.1；项目不分发 macOS/Windows 专有字体。

如另行捆绑任何运行时或依赖，打包者须先核对对应版本并随包保留所需通知、源码提供条款及其他义务；不能仅附本项目 MIT 文件便视为覆盖全部组件。可选的文档提取、素材下载与 AI 服务也适用各自软件许可和服务条款。

## 样例事实、名称与素材

客户方案的官方事实来源、访问日期和能力边界记录在各自 `source.md` / `source.json`。本项目自己绘制的原生架构/流程图不等同于厂商官方架构、产品截图或认证图标。Grafana、Arduino、AWS 等名称和商标归其权利人所有，引用名称不表示合作或授权；未经确认不复制品牌视觉资产、官网图片或第三方模板。

背景、辉光与默认 GIF 可由仓库脚本本地生成。外部图片、音视频、截图或字体必须在对应工作区保留实际来源和已确认的许可/授权信息；没有记录就不能宣称允许再分发。私有工作区素材与历史授权不自动扩展到公开样例。不要随公开包复制私有视频。

**PPT Master 仅为外部对照基线名称。** 本项目不包含或复制其技能代码，不推断其许可证，不重新分发用户导入的基线 PPTX。正式对照输入及独立真人评分目前为 pending；[盲评协议](https://github.com/LemonZZH/Office-Agent/blob/main/docs/benchmark.md) 随源码仓库发布，不包含在技能包内。

## English

The project license covers Office-Agent's own code and original native diagrams/layouts. Dependencies, fonts, trademarks, official source documents and user-imported assets retain their respective rights. The skill archive does not bundle Node, Python, npm/Python packages, LibreOffice, Poppler or proprietary fonts. Preserve each component's actual version-specific notices if redistributing it.

Official facts are cited in each customer example; original schematic diagrams are not official vendor assets or endorsements. External media require recorded permission. PPT Master is an external benchmark target only: no skill code is copied and no imported baseline is redistributed. The formal human comparison is pending.
