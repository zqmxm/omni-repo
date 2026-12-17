# 一键视频下载（Android）· v7.6

HLS / m3u8 / mp4 下载器，纯 Java 下载引擎 + Android 界面，零第三方依赖。

## 版本
- VERSION: 7.6（versionCode 70）
- 包名：com.zqmxm.videodl

## 能力
- 标准 `.m3u8`、无 `.m3u8` 后缀的 HLS API（`/hls/`、`variant=master`、`_play`）、mp4 直链
- 网页结构化数据挖址、页面诊断、猫抓扩展链接一键解析（自动填 Origin/Referer）
- HLS 分段并发自适应下载、AES-128 解密、断点续传、失败重试
- 串行单段补抓 + 少量缺段先合并交付（不写完成标记，可续传补齐）
- TS 直存，或 `FastMp4Muxer` 纯 Java 快速封装 MP4（PTS 差分时间轴 + edts 空编辑对齐音视频首帧）
- 错误日志复制 / 导出（ACTION_CREATE_DOCUMENT，无存储权限）

## 结构
- `app/src/main/java/com/zqmxm/videodl/`：核心引擎与界面
- `自检/CoreSelfTest.java`：零依赖核心自检（CI 中由 JDK 17 编译运行）
- `app/build.gradle` / `settings.gradle` / `build.gradle`：Gradle 8.7 + AGP 8.5.2

## 构建
`gradle assembleDebug --no-daemon`（JDK 17），产物 `app/build/outputs/apk/debug/一键视频下载.apk`。

## 使用提示
跨站 HLS 被 403 时，在主界面【来源站】填猫抓 `initiator` / `requestHeaders.origin` 的站点根地址；
带 10 位时间戳的签名地址过期后需重新抓取。
