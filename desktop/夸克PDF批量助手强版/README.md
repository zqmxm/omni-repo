# 夸克PDF批量助手强版 v1.0.0

Windows 桌面端 PDF / Office / 图片批量处理工具。仓库原先只保留成品 exe，本目录为根据成品功能说明补齐的可构建源码。

## 功能

界面共 16 种处理模式：

1. PDF 转 Word
2. Word 转 PDF
3. PDF 转 Excel
4. Excel 转 PDF
5. PDF 转 PPT
6. PPT 转 PDF
7. PDF 转图片
8. 图片转 PDF
9. PDF 合并
10. PDF 拆分
11. PDF 压缩
12. PDF 提取文字
13. PDF 去手写
14. PDF 去水印
15. PDF 智能消除
16. PDF 加密 / 解密

## 运行

```bat
python -m pip install -r requirements.txt
python src/main.py
```

OCR 功能还需要本机安装 Tesseract，并安装 `chi_sim` 中文语言包；未安装时，软件仍可使用 PDF 内置文本层，扫描件会给出明确提示。

## 打包 exe

```bat
build.bat
```

产物：`夸克PDF批量助手强版.exe`。

## 说明

- 非 PDF 转 PDF 功能使用本地库生成文件，不上传用户文件。
- 去手写、去水印、智能消除属于图像启发式处理：去水印优先按关键字定位文字水印；无关键字时改用浅灰像素修复。复杂背景、印章、半透明水印可能需要手动指定消除区域。
- PDF 加密默认 AES-256；解密时必须输入正确密码。
- PDF 拆分支持 `1-3,5,8-` 形式：留空的终点表示最后一页。
