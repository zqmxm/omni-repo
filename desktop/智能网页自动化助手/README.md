# 智能网页自动化助手 v1.0.0

录制式网页自动化软件：你操作一遍，它记录“点哪里、输入什么、什么时候等”；之后可以重复执行，并在元素变化时自动尝试备用定位器自愈。默认无人值守自动修复来自可信源的补丁，全部带校验值、备份和失败回滚。

## 核心能力

- **教学录制**：启动独立浏览器，记录点击、输入、滚动、回车等动作。
- **多定位器**：每个元素同时保存 CSS、XPath、文本、id、name、placeholder 等定位方式。
- **重复执行**：可设置循环次数、循环起点、每步前后延迟与重试次数。
- **自动定位 / 自愈**：主定位器失败时自动尝试备用定位器；成功后回写流程并记日志。
- **错误规则库**：`rules/errors.json` 可配置“未找到元素/不可点击/超时”等恢复动作。
- **日志上报**：本地 JSONL 日志；可配置 Webhook 上报，也可配合 `tools/report_server.py` 自建接口。
- **双源自更新**：GitHub Releases + 自定义 HTTP 接口；下载后校验 SHA256，备份后应用，失败自动回滚。
- **安全边界**：无人值守只应用可信源且带校验值的补丁；修复范围限制在 `src/`、`rules/`、`config/`、`flows/`，exe 更新暂存到下次启动。

## 运行

```bat
python -m pip install -r requirements.txt
python src/main.py
```

首次使用请先在“设置”里确认浏览器路径。软件会自动查找 Edge / Chrome；也可以手动填写 `msedge.exe` 或 `chrome.exe` 的完整路径。

## 打包 exe

```bat
build.bat
```

产物：`智能网页自动化助手.exe`。

## 目录说明

| 路径 | 说明 |
| --- | --- |
| `src/automation/cdp.py` | Chrome DevTools Protocol 客户端、浏览器启动与 JS 注入 |
| `src/automation/recorder.py` | 录制事件转流程步骤 |
| `src/automation/runner.py` | 流程执行器、循环、重试 |
| `src/healing/` | 错误规则库与自愈引擎 |
| `src/updater/updater.py` | 双源补丁下载、校验、备份、回滚 |
| `src/logger.py` | 本地日志与 Webhook 上报 |
| `src/ui/` | PySide6 图形界面 |
| `rules/errors.json` | 可编辑的错误恢复规则 |
| `config/default.json` | 默认配置 |
| `tools/report_server.py` | 可选自建日志/补丁服务 |

## 自更新安全说明

无人值守自动修复已按你的选择开启，但采用受限模式：

1. 补丁必须来自配置中的 GitHub 仓库或自定义 HTTP 地址；
2. 补丁包必须提供 `manifest.json` 和 SHA256；
3. 只允许修改白名单目录内的文本配置与源码文件；
4. 应用前自动备份，校验失败或运行异常时自动回滚；
5. exe 本体不热替换，只暂存到下次启动。

这样能做到“自己发现、自己修、自己更新”，同时不会让程序执行来源不明的任意代码。
