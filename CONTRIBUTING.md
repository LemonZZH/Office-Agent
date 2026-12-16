# 贡献 / Contributing

欢迎小范围、可复现的改进。请先阅读 [README](README.md)、[架构说明](docs/architecture.md) 及 [验收范围](docs/validation.md)，再围绕具体需求提交源码、必要测试和同步文档。

```bash
npm ci
python3 -m pip install -r requirements.txt
# Ubuntu 的渲染依赖；macOS 安装方式见 README
sudo apt-get update
sudo apt-get install -y libreoffice poppler-utils fonts-noto-cjk
npm test
npm run verify:examples -- --render
python3 tools/office_agent.py pack --out dist/office-agent.zip
```

只修改相关层，不重建其他人的工作区。涉及样例时同步 `brief.md`、`outline.md`、主题、源码、动画配置及公开 PPTX/预览；数据用官方来源或清楚标为演示。静态 QA、Linux 渲染和目标 PowerPoint/WPS 放映的验证结论分别记录，不能互相替代。

不要提交 `decks/`、`memory/`、`.verification/`、真人身份、私有基线、密钥或模型服务凭据。导入图片、字体、模板或第三方代码前确认许可并保留通知，见 [第三方说明](THIRD_PARTY_NOTICES.md)。来源事实和产品名称不等于获得品牌授权。性能或质量改进只报告实际证据；正式偏好评测遵循 [盲评协议](docs/benchmark.md)，缺失的基线和真人评分保持 pending。

提交说明请包含：具体问题与改后行为、复现/验证命令及结果、未验证范围。CI 只构建和测试，不负责发布；正式发布及版本标记由维护者另行决定。安全问题请遵循 [SECURITY.md](SECURITY.md)。

## English

Keep changes focused and reproducible. Install Node/Python dependencies and LibreOffice, Poppler and Noto CJK; run `npm test`, rebuild/render all public examples, and check the portable skill package. Update source, examples and docs together. Report static checks and native slideshow acceptance separately.

Never commit private workspaces, memory, reviewer identities, imported baselines or credentials. Preserve third-party notices. Provide the problem, resulting behavior, commands and actual results, plus limits. CI does not publish. Quality claims require real evidence; missing baseline or human reviews remain pending.
