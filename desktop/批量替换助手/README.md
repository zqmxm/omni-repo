# 批量替换助手

一个纯本地运行的 Windows 桌面小工具：把一堆 Word / Excel 文档里的文字、文件名，按你写的规则批量替换掉。不用装 Office、不用装 WPS、不联网、不传文件到任何服务器。

## 这个软件能干什么

- 支持 `.docx` `.docm` `.xlsx` `.xlsm` `.doc` `.xls` 六种格式，含老版二进制 Word/Excel
- 文档正文、表格、批注、图表文字、文档属性都能替换；Excel 里 `1111` 这类**纯数字单元格**也能换
- 规则按顺序链式生效（`1111→2222→3333` 最终得到 `3333`），支持忽略英文大小写、忽略日期里的空格差异
- 两种模式：**原地替换**（直接改源文件）或 **另存**（源文件一个字节不动，结果写到新文件夹）
- 可以同时替换文件名；文件名会自动去掉 Windows 非法字符，重名自动加 `(1)(2)`
- 每一步都有**撤销记录**和原文件字节级备份，改错了能还原
- 可以直接把文件/文件夹拖进窗口（管理员身份运行也能拖）

## 文件都是干什么的

| 文件 | 大白话说明 |
| --- | --- |
| `src/` | 软件主要功能代码，全部是 Go 语言，只用 Go 自带的标准库 |
| `src/main.go` | 程序入口：双击开窗口，带参数就走命令行 |
| `src/cli.go` | 命令行参数解析、版本号 `3.3.1`、帮助文字 |
| `src/engine.go` | 总调度：扫描文件、并发处理、统计、撤销记录 |
| `src/types.go` | 规则数据结构，精确/宽松匹配、链式替换 |
| `src/ooxml.go` | 处理 docx/xlsx 这类「压缩包里的 XML」文字 |
| `src/xlsx_numbers.go` | 专门处理 Excel 数字单元格 |
| `src/docparse.go` | 处理老版 `.doc` 二进制格式 |
| `src/xls.go` | 处理老版 `.xls` 二进制格式 |
| `src/olewrite.go` | 把改好的内容写回老版 Office 容器 |
| `src/undo.go` | 撤销清单与备份文件 |
| `src/ui_win.go` | Windows 原生窗口界面（拖放、规则框、按钮） |
| `src/uipi.go` | 管理员身份运行时也能拖放文件的兼容处理 |
| `src/*_test.go` | 自检代码，共 97 个测试用例 |
| `src/v331_optimize_test.go` | 本轮新增的 11 个回归测试 |
| `internal/mscfb/`、`internal/msoleps/types/` | 读取老版 Office 文件格式的底层代码（Apache 2.0 许可） |
| `go.mod` | Go 工程定义，模块名 `piliangtihuanzhushou` |
| `VERSION` | 当前版本号：`3.3.1` |
| `优化改动清单.md` | 这一版改了什么、为什么改、验证到哪一步 |
| `v3.3.1-修复.patch` | 可直接应用的补丁文件（`patch -p1`） |
| `build.bat` / `build.sh` | 本地打包脚本，双击/运行即可得到 exe |

## 怎么运行（普通用户）

去本仓库 **Releases** 页下载 **`批量替换助手`**（exe 文件），双击就打开窗口。

- 左边填「原内容」、右边填「替换为」，一行一条
- 选好文件夹，勾上需要的选项，点「开始替换」
- 改错了点「撤销上一次替换」

带参数运行走命令行，例如：

```
批量替换助手.exe --dir "D:\合同" --rule "北京=上海" --rename --dry-run
批量替换助手.exe --help
批量替换助手.exe --undo
```

`--dry-run` 只预览不写入；`--save-as` 另存到别的目录；`--json` 输出机器可读结果。

## 依赖

**零第三方依赖**。运行时不需要 Go、不需要 Office/WPS、不需要 .NET，单文件 exe 即可。
只有从源码编译时才需要 Go 1.21 以上（本仓库 CI 用 1.21，本地实测 1.22.2 通过）。

## 怎么测试

在本目录执行（**必须在 Windows 上**，因为窗口界面代码只在 Windows 参与编译）：

```
go test ./src -v
```

共 97 个用例，覆盖 Word/Excel 替换、链式规则、数字单元格、撤销、拖放决策、老版 `.doc` 解析等。
Linux 上想编译检查用 `GOOS=windows GOARCH=amd64 go test -c -o /tmp/v331-tests.exe ./src`。

## 怎么出包

Windows 本地：

```
build.bat
```

Linux / macOS 交叉编译：

```
bash build.sh
```

也可以什么都不做：本仓库的 `.github/workflows/批量替换助手.yml` 会在源码改动时自动跑测试并打出 `批量替换助手.exe`；`auto-backup.yml` 读 `build-manifest.json` 自动新建独立 Release 备份成品。

成品 exe **不入库**（仓库放不下也不合规），只挂到 GitHub Release；源码随 commit 永久留在 `desktop/批量替换助手/`。

## 这一版修了什么

见 `优化改动清单.md`。简要说：补了损坏 `.doc` 的越界防护、撤销清单损坏时不再被静默覆盖、Excel 数值单元格的链式规则与单引号属性识别、转文字时首尾空格保留、撤销写入失败不再无声吞掉。上一版已有的修复（`ccpText` 偏移、`cbMac` 同步、`<c>` 标签合法性、覆盖前备份等）全部保留。
