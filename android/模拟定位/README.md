# 模拟定位 v1.5（反编译还原源码）

一个纯本地的 Android 模拟定位工具：把地图上看到的 GCJ-02 坐标反算成 WGS-84，
通过系统「模拟位置」接口注入固定定位，用于开发调试 / 共享位置等场景。

> ⚠️ **本目录源码由 APK 反编译还原，不是作者原始工程**。
> 从 `模拟定位_v1.5.apk` 反编译得到，逻辑完整但变量名、控制流与原始源码不同，
> 重新构建前建议人工校对（详见文末「反编译说明」）。

## 基本信息

| 项目 | 值 |
| --- | --- |
| 应用名 | 模拟定位 |
| 包名 | `com.example.mockloc` |
| versionName / versionCode | `1.5` / `6` |
| minSdk / targetSdk | 26 / 33 |
| 签名 | 自签名 `CN=MockLoc, O=MockLoc, C=CN` |
| 原 APK SHA-256 | `33594373e2927f294f24f289d8586a8fe23339e47b9908afe672e3fe51946048` |

## 功能

- **坐标互转**：WGS-84 ⇄ GCJ-02（高德/腾讯/微信地图坐标）⇄ BD-09（百度坐标），
  内置完整 `Coordinates` 转换算法（含 `outOfChina` 判定与迭代反算）。
- **模拟定位注入**：`MockService` 作为前台服务，用 `LocationManager.addTestProvider` +
  `setTestProviderLocation` 持续注入目标坐标，带回读校验（`verifyInjection`）。
- **防杀后台**：前台服务常驻通知 + WakeLock + 申请电池优化白名单，
  并针对荣耀等激进杀后台的机型做了提示。
- **内置预设点**：默认目标 `28.011661, 120.685782`（GCJ-02），可改成任意坐标或读剪贴板。
- **自检引导**：检测定位权限、模拟位置应用选择状态，给出逐步设置指引。
- 纯本地运行，**无 INTERNET 权限，不联网、不上传数据**。

## 权限说明

`ACCESS_FINE_LOCATION`、`ACCESS_COARSE_LOCATION`、`ACCESS_MOCK_LOCATION`（模拟位置核心）、
`FOREGROUND_SERVICE`、`FOREGROUND_SERVICE_LOCATION`（前台服务）、`POST_NOTIFICATIONS`（通知）、
`WAKE_LOCK`（防杀后台）、`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`（电池白名单）。
无短信 / 通讯录 / 文件读写等敏感权限。

## 工程结构

```
android/模拟定位/
├── app/src/main/java/com/example/mockloc/
│   ├── MainActivity.java (+ 匿名内部类 $1~$8)   主界面、权限引导、坐标编辑
│   ├── MockService.java (+ $1~$2)              前台服务、定位注入、防杀后台
│   └── Coordinates.java                        GCJ-02 / BD-09 坐标转换算法
├── app/src/main/AndroidManifest.xml
├── app/src/main/res/mipmap-*/                   启动图标
├── app/build.gradle / build.gradle / settings.gradle
└── VERSION                                      1.5.0
```

零第三方依赖，只用 Android SDK 自带类。应用 UI 全部由 Java 代码构建（无 XML 布局）。

## 构建

```bash
./gradlew assembleRelease     # 产物：app/build/outputs/apk/release/模拟定位.apk
```

Release 签名需自己的 keystore，通过 `local.properties` 提供，不入库。
打包出的 APK 与原版签名不同（原签名私钥不随 APK 分发），安装前需卸载旧版。

## 反编译说明

- 工具：`androguard 4.1.4`（DAD 反编译器），源码从 `classes.dex` 还原。
- 已修正：DAD 把 `double` 常量的 IEEE-754 位模式显示为长整数的问题（共还原 100+ 处，
  如预设坐标 `28.011661/120.685782`、每度米数 `111320.0`、GCJ-02 常量 `6378245.0` 等）；
  并修正了若干被误判为 `int` 的 double 局部变量。
- 已知限制：局部变量名被混淆为 `p2`/`p8`/`v0_1` 等形式；控制流为反编译器重建，
  等价于原逻辑但写法可能与原作者不同。功能语义与原 APK 一致。
- 原 APK 成品见本软件 Release 资产 `模拟定位.apk`。
