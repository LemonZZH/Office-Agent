# 独立技能安装与兼容性

`office-agent` 是标准 `SKILL.md` 技能目录。CLI 使用 Python、Node 和可选 LibreOffice，可从仓库、解压包或已安装的技能自身运行，不依赖当前工作目录，也不要求工作区位于仓库内。统一入口支持 PPTX、DOCX 和 XLSX。

分发物只包含 canonical `.agents/skills/office-agent/` 中的技能说明、脚本、参考文档和主题，加运行依赖清单、锁文件与许可证。不会带第三方技能、客户 deck、用户记忆、验证记录、字体缓存、`.venv` 或 `node_modules`。依赖在目标机器上单独安装，保留各自许可。ZIP 只有一个顶层目录 `office-agent/`。

## 安装

```bash
# 只复制文件，不安装依赖、不修改全局环境。
python3 tools/office_agent.py install --client codex --scope project --project "/path/客户 项目"

# 安装到其他宿主；目录名称由该宿主官方文档或配置确定。
# --skills-dir 是父目录，CLI 会追加 office-agent。
python3 tools/office_agent.py install --client generic --skills-dir "/path/其他宿主/skills"

# 可选：仅在技能内创建 .venv 和 node_modules，需要联网与 npm。
python3 tools/office_agent.py install --client claude --scope project --project "/path/project" --with-deps
```

未识别的宿主名称也可配合 `--skills-dir` 使用，例如 `--client my-local-agent --skills-dir /path/to/skills`；它是开放的目录接入接口。CLI 不修改宿主设置、权限或插件配置。没有明确目录的未知宿主会失败，避免把文件放入猜测路径。

已有相同技能时，文件安装幂等并保留私有依赖。已有不同文件时会拒绝替换；确认旧目录可替换后使用 `--force`。替换采用同文件系统暂存；依赖安装或发布失败时恢复原技能目录。安装目标及其父目录包含符号链接时拒绝写入，请显式选择预期的真实路径。`--with-deps` 的 venv 在最终路径创建，避免移动 venv 导致入口脚本失效。操作完成后不要直接移动带依赖的技能目录，应在新位置重新安装依赖。

## 宿主目录

以下路径于 2026-10-27 对照官方文档核实；`~` 代表用户主目录。项目作用域默认当前目录，也可用 `--project` 显式指定。

| `--client` | project 技能父目录 | user 技能父目录 | 官方依据 | 验收边界 |
| --- | --- | --- | --- | --- |
| `codex` | `.agents/skills` | `~/.agents/skills` | [Codex Skills](https://developers.openai.com/codex/skills) | 目录映射测试；宿主 UI 未验收 |
| `claude` | `.claude/skills` | `~/.claude/skills` | [Claude Code Skills](https://code.claude.com/docs/en/skills) | 目录映射测试；宿主 UI 未验收 |
| `cursor` | `.cursor/skills` | `~/.cursor/skills` | [Cursor Skills](https://cursor.com/docs/skills) | 目录映射测试；宿主 UI 未验收 |
| `gemini` | `.gemini/skills` | `~/.gemini/skills` | [Gemini CLI Skills](https://geminicli.com/docs/cli/skills/) | 目录映射测试；宿主 UI 未验收 |
| `opencode` | `.opencode/skills` | `~/.config/opencode/skills` | [OpenCode Skills](https://opencode.ai/docs/skills/) | 目录映射测试；宿主 UI 未验收 |
| `zcode` | `.zcode/skills` | `~/.zcode/skills` | [ZCode Skills](https://zcode.z.ai/en/docs/skill)、[ZCode FAQ Q11](https://zcode.z.ai/cn/docs/qa) | 目录映射测试；宿主 UI 未验收 |
| `trae` | `.trae/skills` | 必须显式 `--skills-dir` | [TRAE IDE Skills](https://docs.trae.cn/ide_skills)、[TRAE Work Skills](https://docs.trae.cn/work_skills) | 项目目录映射测试；宿主 UI 未验收 |
| `qoder` | `.qoder/skills` | `~/.qoder/skills` | [Qoder CLI Skills](https://docs.qoder.com/cli/Skills) | 目录映射测试；宿主 UI 未验收 |
| `codebuddy` | `.codebuddy/skills` | `~/.codebuddy/skills` | [CodeBuddy Code Skills](https://www.codebuddy.ai/docs/cli/skills) | 目录映射测试；宿主 UI 未验收 |
| `generic` / 其他名称 | 显式 `--skills-dir` | 显式 `--skills-dir` | 由宿主决定 | Unicode 外部目录安装测试；宿主 UI 未验收 |

TRAE 国内版官方用户目录为 `~/.trae-cn/skills`，区域版本目录存在差异，CLI 不猜测：国内版可使用 `--client trae --scope user --skills-dir ~/.trae-cn/skills`。部分宿主另支持 `.agents/skills` 兼容目录或需要打开技能开关，应以该版本官方文档为准。

路径适配通过不等于宿主能实际执行命令。宿主还须允许本地脚本运行、可读取工作区，并能调用 Python/Node/Bash；沙箱、授权、模型遵循程度和技能发现开关属于宿主行为。未执行的宿主 UI、Windows、Linux 原生环境均写作“未验收”，不能据此承诺全部平台行为相同。

## 诊断与构建

```bash
python3 tools/office_agent.py doctor --json
python3 tools/office_agent.py init "/path/外部 工作区" --scenario software --title "客户方案演示"
python3 tools/office_agent.py build "/path/外部 工作区" --render
```

`doctor` 只读检查 Python >=3.10、Node >=18、Python 依赖及最低版本、`pptxgenjs` 可加载性、LibreOffice、Poppler `pdftoppm`、Bash 和真实 CJK 字形覆盖。优先使用技能内 `.venv`，Node 优先加载技能内 `node_modules`；仓库模式可回退开发依赖。

`PPT_FONT_DIR` 指定字体目录时，诊断检查该目录中的 TTF/OTF/TTC 的 Unicode cmap，确认含“中 / 文 / 国”，不会把 Latin fallback 当作中文支持。没有显式目录时检查系统字体目录。字体检查证明存在中文字体，不保证工作区选用的具体字体名称及其度量一致；正式稿仍需按主题字体逐页查看渲染。

JSON 返回 `checks`、`missing`、`build_ready`、`render_ready` 和 `ok`。所有检查满足时退出 0；任何缺项退出 1；命令用法错误退出 2。缺渲染器、Bash 或中文字体时，即使 PPTX 构建依赖齐全，也不会报告完整通过。修复建议在每个缺项的 `fix` 中。`--with-deps` 仅处理 Python/npm 依赖；LibreOffice、Poppler、Bash 和字体由机器管理员按系统安装，或通过 PATH / `PPT_FONT_DIR` 提供。

`build` 按 `artifact.json` 委派 `build_deck.py`、`build_docx.py` 或 `build_xlsx.py`；`init` 可创建三类工作区；`ingest` 支持 DOCX/XLSX 来源；`validate` 输出统一验证报告。初始化内容不是完整客户方案。结构、静态渲染和公式重算验证，均不代表 PowerPoint/WPS/Word/Excel 原生 UI 已验收。

## 从发布包做独立临时验收

下面的安装和工作区都位于新的临时目录，不写入真实宿主技能目录。先准备上述渲染工具和 CJK 字体。若机器上的 Noto CJK 字体未注册，可把实际字体目录通过 `PPT_FONT_DIR` 传入；初始化示例使用 `Noto Sans CJK SC`。

```bash
python3 tools/office_agent.py pack --out .verification/distribution/office-agent.zip
python3 -m zipfile -e .verification/distribution/office-agent.zip .verification/distribution/unpacked

# resolve 保证 macOS /var 等系统别名被转换为明确的真实路径。
dist_check_dir="$(python3 -c 'import pathlib,tempfile; print(pathlib.Path(tempfile.mkdtemp(prefix="office-agent-check-")).resolve())')"
python3 .verification/distribution/unpacked/office-agent/scripts/office_agent.py install \
  --client generic --skills-dir "$dist_check_dir/skills" --with-deps

dist_check_cli="$dist_check_dir/skills/office-agent/scripts/office_agent.py"
python3 "$dist_check_cli" doctor --json
python3 "$dist_check_cli" init "$dist_check_dir/外部 工作区" --scenario software --title "独立安装验收"
python3 "$dist_check_cli" build "$dist_check_dir/外部 工作区" --render

# 已安装技能也能独立重新打包，无需原仓库或解压源。
python3 "$dist_check_cli" pack --out "$dist_check_dir/repacked.zip"
```

检查外部工作区内 PPTX、PNG、`*.validation.json`，再用目标宿主实际调用技能并在 PowerPoint/WPS 放映。离线目标机可以预先准备受控 Python/npm 包源，但分发物不会包含预装依赖。自动化回归可用 `python3 -m unittest discover -s tests -p test_distribution.py -v`；测试不修改用户主目录。
