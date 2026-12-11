# ZjDroid

> 基于 Xposed 的 Android 动态逆向分析模块：在目标 App 运行时获取已加载的 DEX、监控敏感 API，并通过 `adb` 驱动脱壳与内存分析。

[![文档站](https://img.shields.io/badge/docs-GitHub%20Pages-3c8772)](https://android-security-engineer.github.io/ZjDroid-skills/)

## 先用一句话理解它

ZjDroid 不是一个在电脑上直接打开 APK 的反编译器，也不是一个独立的普通 Android App。它是一个 **Xposed 模块**：安装到已经 root 且装有 Xposed/LSPosed 的 Android 设备后，在目标 App 进程启动时注入代码，读取 App 运行时已经加载的内容。

因此它主要解决的是这个问题：

> APK 文件里的 DEX 被加固、加密或只是一个壳时，如何在 App 已经运行、真实代码已经进入内存后进行观察和导出？

电脑端通过 `adb` 发送广播指令，ZjDroid 在目标进程内执行操作，再通过 `logcat` 返回结果或产物路径。完整链路是：

```text
电脑/Agent --adb 广播--> Android 系统 --Xposed 注入--> 目标 App 进程
电脑/Agent <--logcat / adb pull-- ZjDroid 执行结果与文件
```

## 这个仓库包含什么

本仓库把原始 ZjDroid 工程、可重复安装流程和 Agent 调用接口放在一起：

| 内容 | 位置 | 用途 |
| --- | --- | --- |
| Xposed 模块源码 | `src/`、`res/`、`AndroidManifest.xml` | 在目标进程中 hook Dalvik、处理命令 |
| Native 运行库 | `libs/armeabi/` | 读取 Dalvik 内部结构、辅助 Lua |
| 一键安装脚本 | `install.sh`、`scripts/` | 自检、下载/构建 APK、安装、启用和验证 |
| Python SDK | `sdk/` | 让脚本或 AI Agent 用 Python 发送指令、读取日志 |
| 原理与使用文档 | [`website/`](https://android-security-engineer.github.io/ZjDroid-skills/) | 从入门、命令到源码和架构的完整说明 |

默认安装路径使用 GitHub Release 中的预编译 `zjdroid.apk`，不需要用户本地构建。Release 暂无产物时，脚本会尝试触发 GitHub Actions 并等待；也可以显式选择本地构建。

## 能做什么

| 能力 | 说明 | 常见结果 |
| --- | --- | --- |
| DEX 信息收集 | 列出目标进程当前加载的 DEX 路径和 Dalvik `mCookie` | `logcat` |
| DEX 内存 Dump | 从运行时内存导出 DEX 数据 | `dexdump.odex` |
| BackSmali 脱壳 | 从 Dalvik 内存结构反汇编并重组出可分析的 DEX | `dexfile.dex` |
| 类信息枚举 | 列出指定 DEX 可加载的类 | `logcat` |
| 内存区域 Dump | 导出指定起始地址和长度的内存 | 内存 dump 文件 |
| Dalvik 堆 Dump | 导出 Java heap 快照 | `.hprof` |
| 敏感 API 监控 | 运行时观察网络、短信、通讯录、摄像头、录音等调用 | `logcat` |
| Lua 注入 | 在目标进程内运行 Lua，动态调用 Java 逻辑 | `logcat` / 目标进程行为 |

所有命令都使用同一个广播入口 `com.zjdroid.invoke`，通过 PID 把指令路由到指定进程。结果日志使用以下 tag：

```text
zjdroid-shell-<目标包名>       # 指令执行结果
zjdroid-apimonitor-<目标包名>  # 敏感 API 监控
```

## 重要限制：安装成功不等于模块生效

ZjDroid 的核心脱壳实现依赖 **Dalvik** 的私有内存结构（包括 `DexFile`、`mCookie` 和 `libdvmnative.so`），不是面向现代 ART 的通用脱壳工具。

- 核心 DEX Dump / BackSmali 能力主要面向 Android 2.2～4.4 的 Dalvik 运行时；Android 4.4 需要确认设备选择的是 Dalvik 而不是 ART。
- Android 5.0 及以上通常使用 ART，核心脱壳能力基本不可用；API 监控等功能也会受 Xposed 兼容性影响，不能保证可用。
- 设备必须 root，并已安装且激活兼容的 Xposed、LSPosed 或 EdXposed 框架。
- 自带 native 库是 `armeabi`，32 位 ARM 设备最稳妥；x86 模拟器需要可用的 ARM 翻译层。
- BackSmali 会在目标进程内执行，较大的 DEX 可能耗时较长。

请只在自己拥有或明确获授权的 App、设备和测试环境中使用本项目。不要用于破解未授权软件、窃取数据或侵犯隐私。

## 给人类用户：一键安装

### 安装前准备

路径 A（推荐，下载 Release APK）需要：

- Linux/macOS/WSL 等 Bash 环境；
- Python 3.10+；
- Android Platform Tools 中的 `adb`；
- 已认证的 GitHub CLI：`gh auth login`；
- 一台已 root、已连接并开启 USB 调试的 Android 设备；
- 设备上已安装并激活 Xposed/LSPosed/EdXposed。

确认设备在线：

```bash
adb devices
```

输出中的设备状态应为 `device`。如果只有 `unauthorized`、`offline` 或没有设备，先处理 ADB 连接。

### 运行一键安装

在仓库根目录执行：

```bash
./install.sh
```

它会依次完成：环境自检 → 下载并校验 Release APK → 安装 `com.android.reverse` → 尝试注册 Xposed 模块 → 重启 Zygote → 输出验证结果。

如果脚本提示没有检测到 Xposed，APK 仍可能已经安装，但不会注入目标进程；请在 Xposed Manager 中手动勾选 `ZjDroid`，然后重启生效。

### Release 不可用时本地构建

只有在需要修改源码，或不想等待 Release 构建时才使用此路径。额外需要 JDK 17 和 Android SDK API 18：

```bash
./install.sh --build
```

也可以只构建并检查 APK：

```bash
./gradlew :app:assembleRelease -x lint
bash scripts/check-apk.sh app/build/outputs/apk/release/zjdroid-release.apk
```

### 分步排查

```bash
bash scripts/preflight.sh       # 安装前检查
bash scripts/verify-install.sh  # 安装后检查
bash scripts/e2e-test.sh        # 下载、安装、确认后自动卸载的闭环测试
```

`e2e-test.sh` 会在验证成功后卸载模块，适合测试设备，不适合当作日常安装命令。脚本退出码和详细排障见 [`AGENTS.md`](./AGENTS.md)。

## 直接复制给 Agent 的安装提示词

如果用户不会自己敲命令，可以把下面整段复制给能够操作当前工作区和终端的 Agent。它会让 Agent 自己检查环境、执行安装，并在无法继续时明确指出需要用户做什么。

```text
请在当前工作区安装并验证 ZjDroid。目标是把仓库里的 ZjDroid Xposed 模块安装到当前已连接的 Android 设备上，让它能够注入目标 App；请直接执行命令，不要只给我操作建议。

请按以下要求工作：
1. 先确认当前目录是 ZjDroid-skills 仓库，并阅读仓库根目录的 AGENTS.md；以其中的安装说明和脚本为准。
2. 先运行 `bash scripts/preflight.sh` 检查 Python、gh、adb、设备、root 和 Xposed。可以安装缺失的常规宿主工具，但不要猜测或索要我的密码/token，也不要关闭安全检查。
3. 前置条件满足后，优先执行 `./install.sh`。它默认下载 GitHub Release 的预编译 APK；不要无故走源码编译。只有 Release 不可用且本地具备 JDK 17、Android SDK platform 18，或我明确要求时，才使用 `./install.sh --build`。
4. 安装过程中允许执行安装 APK、注册 Xposed 模块和重启 Zygote，这是本次任务的必要操作；不要修改目标 App，不要卸载目标 App，不要执行会清空设备数据的命令。
5. 安装结束后运行或确认 `bash scripts/verify-install.sh` 的结果。区分“APK 已安装”和“Xposed 已启用/目标进程已注入”：如果目标 App 尚未运行，logcat 没有 zjdroid 日志是正常的，不要把它误报成已注入。
6. 如果缺少在线设备、root、Xposed 框架或 `gh auth`，不要编造成功；完成能完成的步骤后，告诉我具体阻塞项、检测证据和我需要执行的最小操作，再说明应如何重新运行安装。
7. 最后用简短报告说明：使用的安装路径、目标设备、APK 是否安装、Xposed 是否检测到/启用、验证中哪些项目通过或需要手动确认，以及下一步查看日志的命令。只在授权的测试设备和 App 上操作。
```

这段提示词只负责安装模块。安装完成后，如果要分析包名为 `com.example.target` 的目标 App，还需要先启动它，并确认模块已对该 App 生效。

## 给脚本或 Agent：Python SDK

SDK 把“取 PID → 发送广播 → 监听对应 logcat”封装成 Python 接口。它不替代 root/Xposed，目标 App 仍必须正在运行且已经被模块注入。

安装本地 SDK：

```bash
python3 -m pip install -e ./sdk
```

基础调用示例：

```python
from zjdroid_agent import ZjDroidClient, DumpDexInfo, BackSmali

client = ZjDroidClient(package="com.example.target")
try:
    print(client.invoke(DumpDexInfo(), timeout=60))
    print(client.invoke(
        BackSmali(dexpath="/data/app/.../base.apk"),
        timeout=120,
    ))
finally:
    client.close()
```

可用命令对象包括 `DumpDexInfo`、`DumpClass`、`BackSmali`、`DumpDex`、`DumpMem`、`DumpHeap` 和 `InvokeLua`。完整的自动化脱壳示例见 [`sdk/examples/demo_unpack.py`](./sdk/examples/demo_unpack.py)，单元测试见 [`sdk/tests/`](./sdk/tests/)。

手动发送第一条命令时，目标 App 必须已运行并拿到当前 PID：

```bash
PID=$(adb shell pidof com.example.target)
adb shell am broadcast \
  -a com.zjdroid.invoke \
  --ei target "$PID" \
  --es cmd '{"action":"dump_dexinfo"}'

adb logcat -s zjdroid-shell-com.example.target
```

`dump_mem` 的起始地址参数名是 `startaddr`，不是 `start`。所有命令、输出文件和常见故障的说明，请查阅[命令参考](https://android-security-engineer.github.io/ZjDroid-skills/reference/commands)和[快速开始](https://android-security-engineer.github.io/ZjDroid-skills/guide/getting-started)。

## 开发与验证

运行 SDK 测试：

```bash
python3 -m pip install -e 'sdk[dev]'
cd sdk && pytest -q
```

构建并校验 APK：

```bash
./gradlew :app:assembleRelease -x lint
bash scripts/check-apk.sh app/build/outputs/apk/release/zjdroid-release.apk
```

完整的原理、源码导读和功能说明见[文档站](https://android-security-engineer.github.io/ZjDroid-skills/)。

## License

见 [`LICENSE`](./LICENSE)。
