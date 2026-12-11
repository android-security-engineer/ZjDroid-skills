---
title: 端到端脱壳实战走查
---

# 🛣️ 端到端脱壳实战走查

[脱壳全链路原理](../architecture/unpacking-pipeline) 讲了原理，[脱壳端到端实战时序](../architecture/unpacking-end-to-end) 讲了时序。本篇是一个**可照抄的实战走查**——假设拿到一个加固 App `com.example.protected`，从零开始，一步步把它脱成可读的 dex。

## 全流程一览

```mermaid
flowchart TD
    PREP["① 环境就绪<br/>Dalvik 设备 + Xposed + ZjDroid 已启用"] --> INJECT["② 启动 App，确认注入<br/>logcat 见 'has hook'"]
    INJECT --> DEXINFO["③ dump_dexinfo<br/>列出所有已加载 DEX+mCookie"]
    DEXINFO --> CLASS["④ dump_class<br/>逐个 DEX 看类名，定位业务 DEX"]
    CLASS --> DECIDE{"找到<br/>业务 DEX？"}
    DECIDE -->|"是"| BACK["⑤ backsmali 脱壳<br/>(或 dump_dexfile 快取)"]
    DECIDE -->|"否，全是壳"| WAIT["等 App 进入更深界面<br/>触发更多 DEX 加载"] --> DEXINFO
    BACK --> PULL["⑥ adb pull 取产物"]
    PULL --> JADX["⑦ jadx 看真实代码"]
```

## 步骤 1：环境自检

脱壳前必须确认环境，否则白忙：

```bash
# 确认是 Dalvik 不是 ART（关键！ART 下脱壳失效）
adb shell getprop persist.sys.dalvik.vm.lib.0
# 期望输出: libdvm.so  （若是 libart.so 则脱壳不可行，见局限说明）

# 确认 ZjDroid 模块已启用
adb shell logcat -d | grep "has hook"
# 重启目标 App 后应见: the package = com.example.protected has hook
```

::: warning ART 设备脱壳必失败
若 `getprop` 输出 `libart.so`，ZjDroid 的 mCookie/libdvmnative 链路完全不适用，所有脱壳指令都列不出 DEX。需换 Dalvik 设备（Android 4.4 及以下）。详见 [适用场景与局限](../intro/limitations)。
:::

## 步骤 2：启动 App 并确认注入

```bash
# 启动目标 App
adb shell monkey -p com.example.protected -c android.intent.category.LAUNCHER 1

# 等 2 秒让 onCreate 跑完
sleep 2

# 查 PID
adb shell pidof com.example.protected
# 输出: 12345

# 确认注入
adb shell logcat -d -s zjdroid-shell-com.example.protected | grep "has hook"
```

## 步骤 3：dump_dexinfo 列出 DEX

```bash
adb shell am broadcast -a com.zjdroid.invoke \
  --ei target 12345 \
  --es cmd '{"action":"dump_dexinfo"}'

# 看结果
adb shell logcat -d -s zjdroid-shell-com.example.protected | grep -A 20 "DexFile Infomation"
```

典型输出（加固 App 常有多个 DEX）：

```
the cmd = dump_dexinfo
The DexFile Infomation ->
filepath:/data/app/com.example.protected-1/base.apk mCookie:87654321
filepath:/data/data/com.example.protected/files/hidden1.dex mCookie:87654322
filepath:/data/data/com.example.protected/files/hidden2.dex mCookie:87654323
End DexFile Infomation
```

`base.apk` 是壳代码，`hidden*.dex` 才是壳解密出来的真实 DEX——这是脱壳目标。

## 步骤 4：dump_class 定位业务 DEX

三个 DEX 不知哪个是业务逻辑。用 `dump_class` 逐个看类名：

```bash
# 看第一个隐藏 DEX
adb shell am broadcast -a com.zjdroid.invoke \
  --ei target 12345 \
  --es cmd '{"action":"dump_class","dexpath":"/data/data/com.example.protected/files/hidden1.dex"}'

adb shell logcat -d -s zjdroid-shell-com.example.protected | tail -50
```

判断：

| 类名特征 | 判定 |
|---------|------|
| `Lcom/example/protected/LoginActivity;` 等业务类 | ✅ 业务 DEX，优先脱 |
| 大量 `La/a/b/c;` 混淆短名 | 可能是壳代码或混淆后的业务，需结合脱壳后看 |
| 壳 SDK 的包名（如 `Lcom/protect/...`） | ❌ 壳自身代码，跳过 |

## 步骤 5：backsmali 脱壳

定位到业务 DEX（假设 `hidden1.dex`）后脱壳：

```bash
adb shell am broadcast -a com.zjdroid.invoke \
  --ei target 12345 \
  --es cmd '{"action":"backsmali","dexpath":"/data/data/com.example.protected/files/hidden1.dex"}'

# 盯进度
adb shell logcat -s zjdroid-shell-com.example.protected
```

看到这行才算完成（详见 [日志格式规约](../reference/log-format)）：

```
the dexfile data save to = /data/data/com.example.protected/files/dexfile.dex
```

::: tip 大 DEX 易 OOM
若 backsmali 卡住或 App 崩，多半是 DEX 太大跑反汇编 OOM。改用 `dump_dexfile`（只 memcpy 不反汇编，更快更省内存），把 odex 拿回 PC 上再反编译。详见 [DEX 内存 Dump](./dex-dump)。
:::

## 步骤 6：取产物

```bash
# root 设备
adb shell su -c "cp /data/data/com.example.protected/files/dexfile.dex /sdcard/"
adb pull /sdcard/dexfile.dex ./hidden1.dex
```

::: warning 多 DEX 别覆盖
`backsmali` 每次覆盖同一个 `dexfile.dex`。脱多个 DEX 时**每脱一个立刻改名再脱下一个**，否则后一个冲掉前一个。
:::

## 步骤 7：jadx 看真实代码

```bash
jadx-gui hidden1.dex
```

此时看到的就是 App 加固保护下的真实业务代码——脱壳完成。

## 脱不动的常见情况

| 现象 | 原因 | 对策 |
|------|------|------|
| dump_dexinfo 列不出 DEX | ART 运行时 / App 刚启动 DEX 还没加载 | 换 Dalvik；等 App 进主界面后再 dump |
| backsmali 报 SIGSEGV | mCookie 对应内存已被 GC/卸载 | App 刚加载完 DEX 立刻脱，别等太久 |
| 多 DEX 只脱到一个 | 每次只脱一个 mCookie | 用 dump_class 的 index 逐个脱 |
| 脱出的 dex 在 jadx 里报错 | 壳在 dump 时机已加密内存 / odex 格式未 deodex | 多试时机；odex 用 baksmali -d 先 deodex |

更多排错见 [常见问题与排错](../guide/faq)。

## 与 API 监控并行

脱壳看"代码长什么样"，API 监控看"运行时做了什么"——两者并行能快速定位恶意行为：

```bash
# 终端 A：脱壳
adb shell logcat -s zjdroid-shell-com.example.protected

# 终端 B：同时看 API 监控
adb shell logcat -s zjdroid-apimonitor-com.example.protected
```

脱壳后在 jadx 里看到的可疑方法，配合 API 监控日志里的 `Invoke` 行，能快速确认"代码里的可疑调用运行时确实发生了"。详见 [API 监控实战画像](./api-monitor-case-study)。

## 📎 相关

- 脱壳原理 → [脱壳全链路原理](../architecture/unpacking-pipeline)
- 时序细节 → [脱壳端到端实战时序](../architecture/unpacking-end-to-end)
- 排错 → [常见问题与排错](../guide/faq)
- 日志行规约 → [日志格式规约](../reference/log-format)
- 堆中敏感数据残留 → [hprof 实操分析](./heap-dump-analysis)

## 小结

| 步骤 | 指令 | 产出 |
|------|------|------|
| 环境自检 | `getprop` + `has hook` | 确认可脱 |
| 列 DEX | `dump_dexinfo` | DEX 路径 + mCookie 清单 |
| 定位业务 DEX | `dump_class` | 类名清单 |
| 脱壳 | `backsmali` / `dump_dexfile` | dexfile.dex / odex |
| 取产物 | `adb pull` | PC 上的 dex |
| 看代码 | `jadx-gui` | 真实业务代码 |
