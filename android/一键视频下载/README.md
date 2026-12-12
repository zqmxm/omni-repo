# 一键视频下载

装在安卓手机（含荣耀手机）上的「粘贴网址就出完整视频」小工具。把视频网页地址或 `.m3u8` 地址粘进来，点「添加」可一次加多条，最后点「全部下载」——App 会**同时下载多个视频**，各自抓取地址、下载全部分段、合并成完整视频，并**保存到你选的文件夹（默认手机的「下载」目录）**——**中间不需要任何操作**。

- 软件本名：**一键视频下载**
- 所在目录：`android/一键视频下载/`
- 安装包：**一键视频下载.apk**（由 GitHub Actions 自动打出，按仓库规矩不存进仓库）
- 当前版本：见同目录 `VERSION`

---

## 一、手机上怎么用（超简单）

1. 打开「一键视频下载」
2. **（可选）选保存位置**：点「选择保存文件夹」，在系统文件夹选择器里挑一个位置（比如手机里的 `Movies`、自建的 `剧集` 文件夹，或 SD 卡目录）；不选就用默认的手机「下载」目录。选完会一直记住，下次打开还是这个位置，想改回去点「恢复默认」
3. 在输入框**粘贴网址**后点「**添加**」，可反复添加多条；支持两种：
   - 视频网页地址（App 会自己从网页源码里找 m3u8 / mp4，含中转播放页）——最省事
   - 直接的 `.m3u8` 播放列表地址——成功率最高
   - 列表里每条右侧能看状态、点「删除」可移除；点「清空」全部删掉
4. 加完后点「**全部下载**」，然后把手机放一边。多个视频会**同时下载**（同时最多 2 个，每个内部又是 8 路分段并发），一个下完自动接着排队的下一条
5. 进度会显示在列表每一行和通知栏，即使切到微信/抖音也会在后台继续下载
6. 完成后到**你刚才选的文件夹**（没选就是手机「文件管理 → 下载 / Download」目录）找 `一键视频下载_日期_序号.ts`，用自带播放器或 VLC 等打开即可

> 中途不想下了就点「取消全部」。下载中不能增删链接，取消或全部完成后才能再编辑。
>
> 若所选文件夹的授权被系统收回（比如删了该文件夹），App 会自动改存到默认「下载」目录，不会让视频白下。

### 常见问题

- **提示「没能找到视频地址」**：有些网页的视频地址是登录后/加密下发的，网页源码里看不到。这种情况请在电脑浏览器里抓到真正的 `.m3u8` 地址，直接粘进 App。
- **下载的视频只有声音/画面卡住**：个别加密或特殊编码的流手机自带播放器支持不好，装个 VLC 打开即可。
- **为什么是 `.ts` 后缀**：m3u8 的原始分段就是 MPEG-TS 格式，按顺序无损拼接后就是完整视频，绝大多数播放器都支持。这是最稳、最快、不需要二次转码的做法。

---

## 二、功能特点

- **一键式**：粘贴网址 → 自动完成，全程零操作
- **多链接同时下载**：一次添加多条，多个视频并发下载（同时最多 2 个，避免把服务器压垮触发限流），每行独立显示进度与结果，全部完成自动汇总
- **自动抓取**：从网页源码里自动找 m3u8 / mp4 地址（含常见 JS 转义写法）；遇到「中转播放页」（如 `player_aaaa.url` 指向的 share 链接）会自动跟进解析，把里面相对路径的 m3u8 补全后下载——粘贴影视网页地址即可，一般不用自己去找 m3u8
- **自动选清晰度**：遇到多清晰度列表，自动选码率最高的一路
- **8 路并发下载**：分段同时下载（最多 8 路），写入仍严格按原顺序，速度比单线程快数倍；AES key 自动缓存不重复下载。实测本地慢速服务器 24 段约 6.8 倍加速
- **网络自动重试**：移动网络抖动、连接被重置（`Connection reset`）、超时或服务端 5xx 时，单个分段会自动重试最多 5 次（指数退避 + 随机抖动），不会因一次抖动整集失败。取消和 404 等永久错误不会白等
- **分段合并**：并发下载后按顺序拼成完整视频，不丢帧（字节顺序有校验测试保证）
- **标准加密支持**：支持 HLS 标准的 AES-128 加密分段（不破解私有 DRM）
- **后台下载**：前台服务 + 通知栏进度，切 App 也不断
- **可选保存位置**：点「选择保存文件夹」挑任意文件夹（含 SD 卡），系统授权长期记住；「恢复默认」可随时切回「下载」目录。全程用系统标准文件夹选择器，不需要存储权限
- **零第三方依赖**：只用 Android SDK / JDK 自带类，任何环境都能编过

---

## 三、怎么拿到 APK

1. 把本目录文件 push 到 `https://github.com/zqmxm/omni-repo`
2. 打开仓库 → **Actions** → 左边选 **一键视频下载** → 最近一次运行 → 页面底部 **Artifacts** → 下载 **一键视频下载**
3. 解压得到 `一键视频下载.apk`，传到手机安装（需允许「安装未知来源应用」）
4. `.github/workflows/auto-backup.yml` 读到 `build-manifest.json` 的配置后还会自动建一个独立 Release 备份，旧版本不会被覆盖，也可去 **Releases** 下载

这是 **debug APK**，自己装着自己用没问题；上架应用商店需要你自己的签名 keystore、图标和隐私政策，仓库里绝不放密钥。

---

## 四、本地自己打包

需要：JDK 17、Android SDK（platform 34 + build-tools 34）、Gradle 8.7。

```bash
cd android/一键视频下载
gradle assembleDebug --no-daemon --stacktrace
# 产物：app/build/outputs/apk/debug/一键视频下载.apk
```

本机没装 Android SDK 就交给 CI，不要假装本地验证过。

---

## 五、怎么测试（不用装 Android SDK）

核心解析/解密逻辑是纯 Java，装个 JDK 就能跑自检，CI 里也会自动跑：

```bash
rm -rf build/自检 && mkdir -p build/自检
javac -encoding UTF-8 -d build/自检 \
  app/src/main/java/com/zqmxm/videodl/Segment.java \
  app/src/main/java/com/zqmxm/videodl/UrlKit.java \
  app/src/main/java/com/zqmxm/videodl/M3u8Parser.java \
  app/src/main/java/com/zqmxm/videodl/Crypto.java \
  app/src/main/java/com/zqmxm/videodl/Http.java \
  app/src/main/java/com/zqmxm/videodl/VideoDownloader.java \
  自检/CoreSelfTest.java
java -cp build/自检 CoreSelfTest
```

自检覆盖：网址补全、网页抓地址、中转播放页两跳解析、相对 m3u8 补全、master 选清晰度、分段解析、加密信息解析、默认 IV、AES 加解密往返，共 21 项。

---

## 六、文件都是干什么的（给非程序员看）

| 文件 | 作用 |
| --- | --- |
| `app/src/main/java/com/zqmxm/videodl/MainActivity.java` | 界面：粘贴网址、选保存文件夹、点按钮、看进度 |
| `app/src/main/java/com/zqmxm/videodl/DownloadService.java` | 后台下载服务，完成后把视频存进所选文件夹（默认「下载」目录） |
| `app/src/main/java/com/zqmxm/videodl/VideoDownloader.java` | 核心流程：找地址 → 下载 → 合并 |
| `app/src/main/java/com/zqmxm/videodl/M3u8Parser.java` | 解析 m3u8 播放列表 |
| `app/src/main/java/com/zqmxm/videodl/UrlKit.java` | 从网页里找视频地址、补全网址 |
| `app/src/main/java/com/zqmxm/videodl/Crypto.java` | AES-128 标准解密 |
| `app/src/main/java/com/zqmxm/videodl/Http.java` | 极简联网下载 |
| `app/src/main/java/com/zqmxm/videodl/Segment.java` | 一个视频分段的数据结构 |
| `自检/CoreSelfTest.java` | 不用装安卓也能跑的自检程序 |
| `app/build.gradle` | 打包配置（应用身份、版本、JDK 17） |
| `VERSION` | 当前版本号，自动备份时会 +1 |

---

## 边界与合规

- ✅ 适合：公开可访问的 m3u8 / mp4 视频、自己的视频、有权限保存的学习资料离线缓存
- ⚠️ 只支持 HLS 标准的 AES-128 公开加密；**不破解任何私有 DRM、付费墙、会员限制**
- ⚠️ 需要登录/Cookie/防盗链 Referer 的站点，网页源码里找不到地址时请自行抓到真实 m3u8 再粘贴
- ⚠️ 合并输出为 `.ts`（MPEG-TS），这是分段原始容器的无损拼接；若要 `.mp4` 请自行用转封装工具处理
- ❌ 请勿用于下载、传播你无权保存的版权内容；使用者自行承担合规责任
