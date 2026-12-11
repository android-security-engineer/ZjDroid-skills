---
title: 查看执行结果
order: 3
---

# 📊 查看执行结果

ZjDroid 的输出分两部分：**logcat 日志**（进度、状态、路径）和**导出的文件**（DEX、内存、堆快照）。本章讲怎么抓、怎么取、怎么分析。

## 🔄 结果查看流程

```mermaid
flowchart TD
    R["🎯 目标进程产出结果"] --> L["📝 logcat 日志"]
    R --> F["📁 导出文件 /data/data/{包名}/files/"]

    L --> L1["zjdroid-shell-{包名}<br/>指令执行结果/进度"]
    L --> L2["zjdroid-apimonitor-{包名}<br/>敏感 API 调用"]

    F --> F1["backsmali → dexfile.dex"]
    F --> F2["dump_dexfile → dexdump.odex"]
    F --> F3["dump_mem → <起始地址>"]
    F --> F4["dump_heap → <PID>.hprof"]

    L1 --> G["adb logcat -s zjdroid-shell-*"]
    F1 --> P["adb pull → PC"]
    P --> J["jadx / baksmali / hex / MAT 分析"]
```

## 1️⃣ 查看日志

ZjDroid 用两个 logcat tag 区分指令结果和 API 监控：

```bash
# 指令执行结果（dump 文件路径、状态等）
adb shell logcat -s zjdroid-shell-<目标包名>

# 敏感 API 监控输出
adb shell logcat -s zjdroid-apimonitor-<目标包名>
```

例如目标包名是 `com.example.target`：

```bash
adb shell logcat -s zjdroid-shell-com.example.target
```

::: tip 🏷️ tag 的构成
tag 是在代码里拼出来的，[`Logger`](/source/util/Logger) 用注入时记录的 `PACKAGENAME` 拼接：

```java
public static String LOGTAG_COMMAN   = "zjdroid-shell-";
public static String LOGTAG_WORKFLOW = "zjdroid-apimonitor-";

public static void log(String message)          { Log.d(LOGTAG_COMMAN + PACKAGENAME, message); }
public static void log_behavior(String message) { Log.d(LOGTAG_WORKFLOW + PACKAGENAME, message); }
```
:::

### 各指令的典型日志

以 `dump_dexinfo` 为例：

```
the cmd = dump_dexinfo
The DexFile Infomation ->
filepath:/data/app/.../base.apk mCookie:12345678
End DexFile Infomation
```

执行 `backsmali` 时会看到分阶段进度日志（**只有看到最后一行 `save to` 产物才算就绪**）：

```
the cmd = backsmali
start disassemble the mCookie 12345678
end disassemble the mCookie: cost time = 12s
start build the smali files to dex
end build the smali files to dex: cost time = 5s
the dexfile data save to = /data/data/com.example.target/files/dexfile.dex
```

`dump_mem` / `dump_heap` 的日志较简短：

```
the mem data save to = /data/data/com.example.target/files/87654321
the heap data save to = /data/data/com.example.target/files/12345.hprof
```

## 2️⃣ 取出导出的文件

所有 dump 出来的文件都存在目标 App 的私有目录：

```
/data/data/<目标包名>/files/
```

### 产物文件名对照（以源码为准）

| 指令 | 输出文件名 | 格式 | 决定逻辑 |
|------|-----------|------|---------|
| `backsmali` | `dexfile.dex` | 标准 DEX（已 deodex） | `BackSmaliCommandHandler` 硬编码 |
| `dump_dexfile` | `dexdump.odex` | odex | `DumpDexFileCommandHandler` 硬编码 |
| `dump_mem` | `<起始地址>`（无扩展名） | 原始字节 | `DumpMemCommandHandler` 用 `String.valueOf(start)` |
| `dump_heap` | `<PID>.hprof` | hprof | `DumpHeapCommandHandler` 用 `Process.myPid()` |

::: warning ⚠️ 同名产物会被覆盖
`backsmali` 每次都覆盖同一个 `dexfile.dex`，`dump_dexfile` 每次都覆盖 `dexdump.odex`。**多次脱壳不同 DEX 时，每次 pull 完记得改名**，否则后一次会冲掉前一次的产物。
:::

### 取出方式

由于是 App 私有目录，需要 root（或 debuggable App 的 `run-as`）：

```bash
# 方式 A：root 设备，先拷到 /sdcard 再 pull
adb shell su -c "cp /data/data/com.example.target/files/dexfile.dex /sdcard/"
adb pull /sdcard/dexfile.dex .

# 方式 B：debuggable App 用 run-as（无需 root）
adb shell run-as com.example.target cat files/dexfile.dex > dexfile.dex

# 方式 C：直接用 root pull（部分 ROM 支持）
adb shell su -c "cat /data/data/com.example.target/files/dexfile.dex" > dexfile.dex
```

不知道该用哪种？按设备状态决策：

```mermaid
flowchart TD
    START["要取出 /data/data/{包名}/files/ 下的产物"]
    Q1{"设备已 root？"}
    Q1 -->|"是"| A["方式 A：su -c cp 到 /sdcard → adb pull"]
    Q1 -->|"否"| Q2{"App 可 debuggable？<br/>(adb shell run-as {包名} 不报错)"}
    Q2 -->|"是"| B["方式 B：run-as cat files/<文件>"]
    Q2 -->|"否"| C["方式 C 不可行<br/>需临时改 App 为 debuggable<br/>或换已 root 设备"]
    A --> PC["PC 上拿到产物文件"]
    B --> PC
    C --> PC
```

::: tip run-as 的限制
`run-as` 只对 `android:debuggable="true"` 的 App 有效。加固 App 通常不 debuggable，所以实操中**几乎都得用 root 方式 A**。
:::

## 3️⃣ 分析导出的文件

| 产物 | 工具 | 看什么 |
|------|------|--------|
| `dexfile.dex` | [jadx](https://github.com/skylot/jadx)、baksmali | 真实业务代码（脱壳成果） |
| `dexdump.odex` | baksmali（带 `deodex`） | odex 需先 deodex 再读 |
| `<起始地址>` | hexdump、010 Editor、`strings` | 原始内存字节、明文字符串 |
| `<PID>.hprof` | [MAT](https://eclipse.org/mat/)、Android Studio Profiler | Java 对象图、引用关系、内存泄漏 |

### dex 文件分析

```bash
# jadx GUI 直接打开 dexfile.dex，看 Java 代码
jadx-gui dexfile.dex

# 或命令行反编译
jadx -d out/ dexfile.dex

# baksmali 反汇编成 smali（看字节码细节）
baksmali d dexfile.dex -o smali_out/
```

### 内存 dump 分析

```bash
# 快速看 hex
hexdump -C 87654321 | head

# 抓可读字符串（找密钥、URL 等明文）
strings -a 87654321 | grep -iE 'http|key|token|password'
```

### hprof 分析

把 `<PID>.hprof` 拉到 PC 后，用 MAT 打开（需先 `hprof-conv` 转成标准格式）：

```bash
# Android hprof 转成 MAT 可读的标准 hprof
hprof-conv 12345.hprof standard.hprof
# 然后用 MAT 打开 standard.hprof
```

::: tip 内存 dump 与堆 dump 的区别
- `dump_mem`：**Native 内存**原始字节，按地址读，不懂任何结构；
- `dump_heap`：**Java 堆**对象快照，按对象/引用读，懂 Java 对象模型。
两者互补，详见 [内存 Dump 进阶](../features/mem-dump-advanced)。
:::

## 4️⃣ 一个完整的脱壳收尾流程

```bash
PKG=com.example.target
PID=$(adb shell pidof $PKG)

# 1. 看 shell 日志，拿到产物路径
adb shell logcat -s zjdroid-shell-$PKG -d | grep "save to"

# 2. 假设产物是 dexfile.dex，拉到 PC
adb shell su -c "cp /data/data/$PKG/files/dexfile.dex /sdcard/"
adb pull /sdcard/dexfile.dex ./

# 3. 用 jadx 打开
jadx-gui dexfile.dex
```

---

至此你已掌握 ZjDroid 的完整使用闭环：**发指令 → 看日志 → 取产物 → 分析**。接下来可以看 [工作流程总览](./workflow) 理清全局，或直接进入 [功能实现原理](../features/dex-dump) 深入细节。
