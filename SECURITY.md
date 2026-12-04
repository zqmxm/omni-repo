# 安全策略

## 报告漏洞

请勿在公开 Issue 里贴密钥、token 或可复现的攻击细节。
优先使用 GitHub 的 **Private vulnerability reporting**（Security → Report a vulnerability），
或发邮件给仓库维护者。

## 本仓库的硬性规则

- **PAT / keystore / 签名证书绝不入库**；CI 只用 `GITHUB_TOKEN` 或 OIDC 短期凭证
- 任何 `ghp_` / `github_pat_` / 私钥一旦出现在对话或提交里，视为已泄露，**立即撤销重发**
- exe / apk 只放 Release，源码只放目录；`repo-doctor.yml` 每次 push 都会扫这两条
- 依赖更新由 Dependabot 提 PR，合入前 CI 必须全绿

## 支持范围

| 内容 | 支持 |
| --- | --- |
| 最新 `main` 上的源码与流水线 | ✅ |
| 历史 Release 里的成品 | ⚠️ 仅保留，不回溯修 |
| 第三方依赖自身漏洞 | 上游修复后由 Dependabot 跟进 |

## 成品完整性

每个 Release 资产可用浏览器下载；本地校验建议：

```bash
certutil -hashfile 下载的文件.exe SHA256   # Windows
sha256sum 下载的文件.apk                  # Linux / macOS
```
