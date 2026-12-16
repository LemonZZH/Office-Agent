# 安全报告 / Security reporting

请勿在公开 Issue 或 Pull Request 中发布可利用细节、密钥、个人资料或客户文件。如果该仓库已启用 GitHub 私密漏洞报告，可使用 **Security → Report a vulnerability**；这里不承诺该功能已启用。若不可用，请通过维护者公开提供的私下联系渠道请求安全沟通方式；找不到渠道时，可以公开请求建立私密联系，但不要附漏洞细节。本文不设未经确认的邮箱，也不承诺固定响应时限。

报告可包含受影响版本/提交、最小复现、影响与环境，先去除真实凭据和私有数据。演示文稿、SVG、XML、压缩包、外链和第三方依赖应按不可信输入处理；QA 和匿名化工具不等于恶意文档扫描。不要在含秘密的环境打开未知成品或运行未知构建脚本。

CI 对 PR 使用只读仓库权限，不使用模型密钥，不运行发布步骤。公开发布包须采用白名单，排除 `decks/`、`memory/`、`.verification/`、基线导入、评审身份与秘密；不要把整个工作区上传为 artifact。当前分支与依赖版本是否仍受支持，由维护者在实际修复和发布时确认，本文不宣称所有历史版本均受支持。

## English

Do not disclose exploit details, credentials or customer data in public issues/PRs. Use GitHub's private vulnerability reporting **if enabled**. Otherwise request a private channel through a contact the maintainers actually publish; if none is available, ask publicly for a private channel without technical details. No unverified email address or response-time promise is provided here.

Provide an affected version/commit and a sanitized minimal reproduction. Treat imported documents, archives and scripts as untrusted; QA and anonymization are not malware scanners. PR CI is read-only and does not publish or use model credentials. Release only allowlisted files, never private workspaces, memory, benchmark imports, identities or secrets.
