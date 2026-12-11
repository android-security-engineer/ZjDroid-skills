---
title: 环境准备
order: 0
---

# 🛠️ 环境准备

使用 ZjDroid 前，你需要把"设备 + 电脑 + 模块"三端都准备好。本章把每一项都讲透，并附新手最容易卡住的排查清单。

## 🗺️ 上手 5 步流程

```mermaid
flowchart LR
    S1["1️⃣ 装 Xposed<br/>Framework"] --> S2["2️⃣ 启用 ZjDroid 模块<br/>Xposed Installer 勾选"]
    S2 --> S3["3️⃣ 重启目标 App<br/>（软重启设备）"]
    S3 --> S4["4️⃣ adb 发广播<br/>am broadcast -a com.zjdroid.invoke"]
    S4 --> S5["5️⃣ logcat 看结果<br/>zjdroid-shell-* / zjdroid-apimonitor-*"]
```

整条路径里，**第 1 步（装 Xposed）是最容易出问题的**，因为它强依赖 Android 版本和运行时。后面几步都是发指令、看日志，相对简单。

## 📱 设备侧

::: warning ⚠️ 时代要求（最重要的一条）
ZjDroid 是 **Dalvik 时代**工具。要发挥其脱壳能力，你需要一台运行 **Android 4.4 或更低版本**（且使用 Dalvik 运行时）的设备或模拟器。在 ART 设备（Android 5.0+ 默认 ART，部分 4.4 也切到 ART）上，核心脱壳功能**不可用**——因为 `libdvmnative.so` 直读的是 Dalvik 私有结构，ART 里这套结构不存在。

详见 [适用场景与局限](../intro/limitations)。
:::

### 设备选型建议

| 选项 | 推荐度 | 说明 |
|------|--------|------|
| 真机（Android 4.x，已 root） | ⭐⭐⭐⭐ | 最贴近真实分析场景，但找一台 4.x 真机越来越难 |
| 模拟器（Genymotion / Android Studio AVD，4.x 镜像） | ⭐⭐⭐⭐⭐ | **最推荐**，可控、可快照、不怕搞坏 |
| Android 5.0+ 真机/模拟器（ART） | ⭐ | 脱壳不可用，只能用 API 监控等不依赖 Dalvik 结构的功能 |

::: tip 4.4 设备要确认是 Dalvik 还是 ART
Android 4.4 是过渡版本，部分设备默认 ART。在设备上 `设置 → 开发者选项 → 选择运行时`，确认选的是 **Dalvik**，否则脱壳会失败但不会有任何报错提示。
:::

### 设备需要具备

- ✅ 已 **root**（Xposed 安装和 hook 都需要 root 权限）；
- ✅ 安装 [Xposed Framework](https://github.com/rovo89/Xposed)（通过 Xposed Installer 刷入；版本要与 Android 版本匹配）；
- ✅ 安装 ZjDroid 模块 APK（编译本仓库源码得到）。

## 💻 电脑侧

| 工具 | 用途 | 安装方式 |
|------|------|---------|
| **ADB**（Android Debug Bridge） | 与设备通信、发广播、看 logcat、pull 产物 | Android Platform Tools |
| **jadx** | 阅读 dump 出来的 DEX / Java 反编译 | [github.com/skylot/jadx](https://github.com/skylot/jadx) |
| **baksmali / smali** | 处理 odex 产物、smali 阅读 | [github.com/JesusFreke/smali](https://github.com/JesusFreke/smali) |
| **010 Editor / hexdump** | 分析 `dump_mem` 的原始字节产物 | 任意 hex 工具 |
| **MAT**（可选） | 分析 `dump_heap` 的 hprof | [eclipse.org/mat](https://eclipse.org/mat/) |

### 配置 ADB

1. 下载 [Android Platform Tools](https://developer.android.com/studio/releases/platform-tools)，解压；
2. 把目录加入系统 `PATH`；
3. 在设备上开启 `设置 → 开发者选项 → USB 调试`（模拟器一般默认开启）；
4. 用 USB 连接真机时，设备会弹出授权对话框，点"允许"。

### 验证 ADB

```bash
adb devices
```

能列出你的设备即可：

```
List of devices attached
xxxxxxxx    device
```

::: danger 排查：设备显示 unauthorized
如果显示 `unauthorized`，拔插 USB、重新点授权；或 `adb kill-server && adb start-server` 后重试。模拟器一般直接 `device`。
:::

::: danger 排查：设备显示 offline 或为空
- 真机：换数据线、换 USB 口、确认 USB 调试已开；
- 模拟器：`adb connect 127.0.0.1:<端口>`（Genymotion 默认 5555，夜神 62001 等）。
:::

## 🔨 编译 ZjDroid APK

本仓库是 **Eclipse 时代的 Android 工程**（含 `.project`、`.classpath`、`project.properties`），不是 Gradle 工程。编译方式：

1. **用 Eclipse + ADT 直接导入并编译**（最省事，但需装老版 ADT）；
2. 或参考 `.classpath` 与 `libs/`、`lib/` 目录，**自行迁移到 Gradle 工程编译**（Android Studio 里新建空工程，把 `src/`、`res/`、`AndroidManifest.xml`、`libs/` 搬过去）。

编译产物为 ZjDroid 的 APK（包名 `com.android.reverse`）。

### 需要的依赖

| 依赖 | 位置 | 用途 |
|------|------|------|
| `XposedBridgeApi-54.jar` | 仓库根目录 | Xposed 模块 API |
| `guava-17.0.jar` | `libs/` | dexlib2 依赖 |
| `android-support-v4.jar` | `libs/` | 兼容库 |
| `antlr-3.5.2-complete.jar` | `libs/` | smali 语法解析 |
| `commons-cli-1.2.jar` | `libs/` | 命令行参数 |
| `full_framework_15.jar` | `lib/` | 完整 framework，用于编译 |
| `libdvmnative.so` / `libluajava.so` | `libs/armeabi/` | native 库（已附带，armeabi 架构） |

::: warning native 库只有 armeabi
仓库自带的 so 是 `armeabi`（32 位 ARM）。所以目标设备/模拟器必须是 **ARM 或支持 ARM 翻译的 x86**。Genymotion 等 x86 模拟器需要装 ARM 翻译包（libhoudini/ARM Translation）才能加载这些 so。
:::

## ✅ 环境自检清单

动手前逐项确认，能避免 90% 的"为什么没反应"：

- [ ] 设备/模拟器是 Android 4.x 且运行时为 **Dalvik**（非 ART）
- [ ] 设备已 **root**
- [ ] **Xposed Framework** 已正确刷入（Xposed Installer 显示"已激活"）
- [ ] ZjDroid APK 已安装，并在 Xposed 模块页**勾选启用**
- [ ] 设备已**软重启**（让模块生效）
- [ ] `adb devices` 能看到设备且为 `device` 状态
- [ ] 模拟器若为 x86，已装 ARM 翻译包

全勾上后，进入 [安装与启用模块](./install)。

---

::: tip 📚 接下来
环境就绪后，[安装与启用模块](./install) 讲怎么把模块跑起来，[发送第一条指令](./first-command) 讲怎么发出第一个脱壳命令。
:::
