---
title: 日志格式规约
---

# 📜 日志格式规约

ZjDroid 所有输出走 logcat，分两个 Tag、若干标志行。本页是全站日志行的**格式速查与规约**——掌握这些行规约，就能在刷屏的 logcat 里快速定位关键信息。

## 两个 Tag

| Tag | 来源常量 | 内容 |
|-----|---------|------|
| `zjdroid-shell-<包名>` | `Logger.LOGTAG_COMMAN` | 指令执行结果（dump 路径、状态、进度） |
| `zjdroid-apimonitor-<包名>` | `Logger.LOGTAG_WORKFLOW` | 敏感 API 监控输出 |

tag 由 [`Logger`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/com/android/reverse/util/Logger.java) 在注入时记录的 `PACKAGENAME` 拼接：

```java
public static String LOGTAG_COMMAN   = "zjdroid-shell-";
public static String LOGTAG_WORKFLOW = "zjdroid-apimonitor-";

public static void log(String message)          { Log.d(LOGTAG_COMMAN + PACKAGENAME, message); }
public static void log_behavior(String message) { Log.d(LOGTAG_WORKFLOW + PACKAGENAME, message); }
```

## shell Tag 的标志行

### 指令回显

每次指令命中后第一行：

```
the cmd = <action>
```

如 `the cmd = dump_dexinfo`、`the cmd = backsmali`。

### DEX 信息（dump_dexinfo）

```
The DexFile Infomation ->
filepath:<DEX路径> mCookie:<十进制 mCookie>
End DexFile Infomation
```

每个已加载 DEX 一行 `filepath:... mCookie:...`，包裹在 `The DexFile Infomation ->` / `End DexFile Infomation` 之间。

### 类名清单（dump_class）

逐行输出 Dalvik 内部描述符形式的类名：

```
Lcom/example/target/LoginActivity;
Lcom/example/target/MainActivity;
```

### backsmali 分阶段进度

```
start disassemble the mCookie <mCookie>
end disassemble the mCookie: cost time = <秒>s
start build the smali files to dex
end build the smali files to dex: cost time = <秒>s
the dexfile data save to = <产物路径>
```

**只有看到最后一行 `save to` 产物才算就绪**。

### dump_mem / dump_heap 简短输出

```
the mem data save to = /data/data/<包名>/files/<起始地址>
the heap data save to = /data/data/<包名>/files/<PID>.hprof
```

## apimonitor Tag 的行规约

每次敏感 API 命中，先打**方法签名行**（固定格式），再打**参数细节行**（各 Hook 自定义）：

```
Invoke <类名>-><方法名>
<标志行>
<字段>:<值>
```

### 方法签名行（所有 Hook 都有）

```
Invoke android.telephony.SmsManager->sendTextMessage
```

格式恒为 `Invoke <全限定类名>-><方法名>`，来自 `AbstractBahaviorHookCallBack.beforeHookedMethod`。

### 17 类 Hook 的标志行速查

| Hook | 标志行 | 关键字段 |
|------|--------|---------|
| SmsManagerHook | `Send SMS ->` | `SMS DestNumber`、`SMS Content` |
| TelephonyManagerHook | `Read PhoneNumber ->` / `Listen Telephone State Change ->` | `PhoneStateListener ClassName`、`Listen Enent` |
| NetWorkHook | `Connect to URL ->` | `The URL =`、`HTTP Method`、`HTTP POST Content`、`Status Code` |
| ContentResolverHook | `Read/Insert/Update/Delete ContentProvider ->` | `Uri =`、`Query SQL =` |
| CameraHook | `Camera take a picture->` / `Camera setPreview ->` | — |
| RuntimeHook / ProcessBuilderHook | `Create New Process ->` | `Command0 =` / `Command` |
| PackageManagerHook | `Slient Install/UnInstall APK ->` / `Set ComponentEnabled ->` | `The APK URL =`、`The Component ClassName:` |

完整 17 类标志行见 [API 监控清单](./api-hooks) 与 [API 监控实战画像](../features/api-monitor-case-study)。

## 阅读策略

```mermaid
flowchart LR
    LOG["logcat 刷屏"] --> S1["先扫标志行<br/>(Send SMS/Connect to URL/Create New Process)"]
    S1 --> S2["命中高危标志行<br/>→ 回看上方方法签名行"]
    S2 --> S3["再看下方字段细节<br/>(号码/URL/命令)"]
    S3 --> PIC["归并成行为画像"]
```

::: tip 标志行优先扫
logcat 刷得很快时，先只扫标志行（`Send SMS ->`、`Connect to URL ->`、`Create New Process ->`、`Slient Install APK ->`），快速定位高危行为，再回头细看上下文字段细节。
:::

## 抓取命令

```bash
# 只看指令结果
adb shell logcat -s zjdroid-shell-<包名>
# 只看 API 监控
adb shell logcat -s zjdroid-apimonitor-<包名>
# 两个都看
adb shell logcat -s zjdroid-shell-<包名>:D zjdroid-apimonitor-<包名>:D
```

## 📎 相关

- Logger 实现 → [Logger 源码精讲](../source/util/Logger)
- API 监控标志行实战 → [API 监控实战画像](../features/api-monitor-case-study)
- 完整 17 类清单 → [API 监控清单](./api-hooks)
