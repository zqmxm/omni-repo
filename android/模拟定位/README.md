# 模拟定位 v1.6（收藏坐标版）

一个纯本地的 Android 模拟定位工具：把地图上看到的 GCJ-02 坐标反算成 WGS-84，
通过系统「模拟位置」接口注入固定定位，用于开发调试 / 共享位置等场景。

> 本项目由 `模拟定位_v1.5.apk` 反编译还原后**重写为可编译的干净源码**（Java 类型正确、逻辑等价），
> 并在 v1.6 新增「坐标收藏」功能。源码可直接用 Android Studio / Gradle 构建。

## 基本信息

| 项目 | 值 |
| --- | --- |
| 应用名 | 模拟定位 |
| 包名 | `com.example.mockloc` |
| versionName / versionCode | `1.6` / `6` |
| minSdk / targetSdk | 26 / 33 |
| 签名 | 自签名 `CN=MockLoc, O=MockLoc, C=CN` |
| 原始 v1.5 APK SHA-256 | `33594373e2927f294f24f289d8586a8fe23339e47b9908afe672e3fe51946048` |

## 功能

- **坐标收藏（v1.6 新增）**：主界面「收藏」按钮
  - ＋ 收藏当前坐标：给常用位置起名字保存（同名自动覆盖）
  - 点列表项：一键切换到该坐标，无需每次手填
  - ✎ 管理收藏：点哪一项删哪一项
  - 收藏用 `SharedPreferences` 本地持久化，重启仍在；上次选用的收藏名显示在目标卡片右上角
- **坐标互转**：WGS-84 ⇄ GCJ-02（高德/腾讯/微信地图坐标）⇄ BD-09（百度坐标），
  内置完整 `Coordinates` 转换算法（含 `outOfChina` 判定与迭代反算，往返误差 < 1e-5 度）。
- **模拟定位注入**：`MockService` 前台服务用 `LocationManager.addTestProvider` +
  `setTestProviderLocation` 持续注入目标坐标，带回读校验与 provider 接管诊断。
- **防杀后台**：前台服务常驻通知 + WakeLock + 电池优化白名单，针对荣耀等机型适配。
- **内置预设点**：`28.011661, 120.685782`（GCJ-02），可改坐标、恢复预设、读剪贴板粘贴。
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
│   ├── MainActivity.java       主界面、权限引导、坐标编辑、收藏管理
│   ├── MockService.java        前台服务、定位注入、防杀后台
│   └── Coordinates.java        GCJ-02 / BD-09 坐标转换算法
├── app/src/main/AndroidManifest.xml
├── app/src/main/res/mipmap-*/  启动图标
├── app/build.gradle / build.gradle / settings.gradle
└── VERSION                     1.6.0
```

零第三方依赖，只用 Android SDK 自带类。UI 全部由 Java 代码构建（无 XML 布局）。

## 构建

方式一 Gradle（需 Android SDK + JDK 17）：

```bash
./gradlew assembleRelease     # 产物：app/build/outputs/apk/release/模拟定位.apk
```

方式二 手动编译（本仓库 Release 的 APK 即用此方式产出：aapt2 → javac → d8 → zipalign → apksigner）。

Release 签名需自己的 keystore，通过 `local.properties` 提供，不入库。
打出的 APK 与原版签名不同（原签名私钥不随 APK 分发），安装前需先卸载旧版。

## 版本历史

- **v1.6.0**：新增坐标收藏（命名保存 / 一键选用 / 删除）；源码重写为可编译版本；修复 GCJ-02 常量精度与 `addTestProvider` 参数类型
- **v1.5.0**：首个备份版本（反编译还原源码 + 原始 APK）
