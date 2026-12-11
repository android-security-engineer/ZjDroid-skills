---
title: 内存 Dump 进阶：地址来源、联动取证与边界
---

# 内存 Dump 进阶：地址来源、联动取证与边界

[内存区域 Dump](./mem-dump) 讲了 `dump_mem` 的基本用法与实现。但当真正上手分析一个加固 App 时，新手几乎都会卡在同一个问题上：**"我知道要 dump 一段内存，可这个起始地址到底从哪来？"** 本篇专门回答这个问题，并讲透 `dump_mem` 与脱壳、堆 dump 之间的联动取证、32 位寻址的硬边界、同进程无 ptrace 读取的原理，以及踩坑。

## 先厘清一个事实：dump_dexinfo 不直接给地址

很多文档会暗示"从 `dump_dexinfo` 的输出里能看到 DEX 的内存基地址"。**这是不准确的**。看源码：

```java
// DexFileInfo.java —— DexFileInfo 只存三样东西
public class DexFileInfo {
    private String dexPath;
    private int mCookie;
    private ClassLoader defineClassLoader;
    // 没有 baseAddr 字段
}

// DumpDexInfoCommandHandler.doAction —— 日志只输出 filepath 和 mCookie
Logger.log("filepath:"+ info.getDexPath()+" mCookie:"+info.getmCookie());
```

`dump_dexinfo` 的日志里**只有路径和 mCookie，没有 baseAddr**。DEX 的内存基地址是 `backsmali` / `dump_dexfile` 内部调用 `NativeFunction.queryDexFileItemPointer(mCookie)` → `getHeaderItemPtr` 时才解码出来的，且这个值**不写入日志**。

所以"从 `dump_dexinfo` 日志拿地址去 `dump_mem`"这条路走不通。那地址到底从哪来？见下节。

## 地址的四个真实来源

### 来源 1：mCookie 本身（最直接、最常用）

`mCookie` 本质是 Dalvik 内部 `DexFile` C++ 结构体的**指针值**（强转为 `int`）。这意味着 `mCookie` 这个整数本身就是**一个合法的内存地址**——它指向 Native 堆上的那个 `DexFile` 结构体。

```bash
# 假设 dump_dexinfo 给出 mCookie:87654321（十进制）
# 换算成十六进制：0x53A4F31
# 直接拿这个值当 startaddr，dump 这个结构体本身
adb shell am broadcast -a com.zjdroid.invoke \
  --ei target 12345 \
  --es cmd '{"action":"dump_mem","startaddr":87654321,"length":256}'
```

dump 出来的 256 字节就是 Dalvik `DexFile` 结构体的开头，里面能看到 `pDexData`、`dexSize`、各 section 指针等字段（具体偏移因 Android 版本而异，这正是 `libdvmnative.so` 要按 `version` 适配的原因）。

::: tip mCookie 既是句柄又是地址
这是理解整条脱壳链路的钥匙：`mCookie` 在 Java 层看是个整数句柄，在 Native 层看就是个指针。`libdvmnative.so` 做的就是 `(DexFile*)(intptr_t)cookie` 把它当指针用。你用 `dump_mem` 拿这个整数当地址去读，读到的就是那个 C++ 结构体本身。
:::

### 来源 2：dump_heap 的 hprof 里的对象地址

`dump_heap` 导出的 `.hprof` 文件里，每个 Java 对象都记录了它的内存地址。用 MAT 或 Android Studio Profiler 打开 hprof，能在对象实例详情里看到地址值。拿到地址后：

```bash
# 把 hprof 里看到的对象地址（十六进制转十进制）作为 startaddr
adb shell am broadcast -a com.zjdroid.invoke \
  --ei target 12345 \
  --es cmd '{"action":"dump_mem","startaddr":<十进制地址>,"length":512}'
```

这招用于：在 hprof 里看到一个可疑对象（比如解密后的明文 key），想直接看它在 Native 内存里周围的原始字节。

### 来源 3：IDA / GDB 分析 so 得到的地址

如果分析目标 App 的 native 层（`.so`），在 IDA 里看到一个全局 buffer 的地址，或用 GDB 调试时打印出某个指针值，可以直接把这个地址喂给 `dump_mem`，在 App 运行时把那段内存抓出来看明文。

### 来源 4：自己扩展 hook 拿到的指针

ZjDroid 的 hook 框架是开放的（见 [Hook 框架抽象设计](../architecture/hook-framework)）。你可以写一个 Xposed hook，拦截某个 native 方法、拿到它参数里的指针，再调用 `NativeFunction.dumpMemory(addr, len)` dump 出来。这是最灵活但需要写代码的方式。

## 三大 dump 能力的联动取证

`dump_mem`、`dump_dexfile`/`backsmali`、`dump_heap` 不是三个孤立的工具，它们共享同一条**"同进程直读内存"**通道，可以组合出强大的取证链：

```mermaid
flowchart LR
    DEXINFO["dump_dexinfo<br/>拿到 mCookie"] -->|mCookie 当地址| MEM1["dump_mem(mCookie, N)<br/>读 Dalvik DexFile 结构体"]
    MEM1 -->|结构体里有 pDexData 指针| MEM2["dump_mem(pDexData, dexSize)<br/>手动 dump 整个 DEX 明文"]
    DEXINFO --> DUMP["dump_dexfile / backsmali<br/>走 libdvmnative 标准路径"]
    HEAP["dump_heap<br/>hprof 里有对象地址"] --> MEM3["dump_mem(对象地址, N)<br/>看对象在 Native 内存的周边"]
    MEM1 -.互证.-> DUMP
    MEM2 -.互证.-> DUMP
```

### 联动 1：用 dump_mem 手动复现 dump_dexfile（验证/教学）

`dump_dexfile` 内部就是 `dumpDexFileByCookie(mCookie)` 一步到位。但你可以用 `dump_mem` 手动复现这个过程，理解它到底干了什么：

1. `dump_mem(mCookie, 256)` → 读 `DexFile` 结构体，从中读出 `pDexData`（DEX 数据起始地址）和 `dexSize`（DEX 长度）；
2. `dump_mem(pDexData, dexSize)` → 直接把整个 DEX 明文 dump 出来。

第二步的产物，本质上和 `dump_dexfile` 的产物是同一段内存。区别是 `dump_dexfile` 由 `libdvmnative.so` 在 native 层一次完成，而手动方式要你在 PC 上解析结构体偏移——教学价值大于实用价值，但能帮你真正理解 `mCookie` 的含义。

### 联动 2：dump_mem 与 dump_heap 互证

`dump_heap` 给你的是 **Java 堆**快照（Java 对象视角），`dump_mem` 给你的是 **Native 内存**原始字节（字节视角）。两者结合能回答单一工具答不了的问题：

- hprof 里看到一个 `byte[]` 持有解密明文，但你想知道这段明文在 Native 层是不是还有副本 → 用对象地址 `dump_mem` 周边区域；
- `dump_mem` 抓到一段疑似密钥的字符串，但不知道它是哪个 Java 对象的字段 → 对照 hprof 找引用关系。

## 32 位寻址的硬边界

`dump_mem` 的参数在源码里用 `getInt` 解析，是 **32 位有符号整数**：

```java
// CommandHandlerParser.java
int start = jsoncmd.getInt(PARAM_START_DUMP_MEMERY);   // "startaddr"
int length = jsoncmd.getInt(PARAM_LENGTH_DUMP_MEMERY); // "length"
// NativeFunction.java
public static native ByteBuffer dumpMemory(int start, int length);
```

这带来三个硬边界：

1. **只能寻址 32 位地址空间**：`startaddr` 最大约 2GB（有符号 `int` 上限 2147483647，约 0x7FFFFFFF）。Dalvik 设备本来就是 32 位，进程地址空间都在这个范围内，所以实际不构成限制——但要知道这个上限存在。

2. **单次 length 受 `Integer.MAX_VALUE` 限制**：`length` 同样是 `int`，单次最多约 2GB。dump 大段内存时要分段。

3. **地址是有符号的**：理论上大于 0x7FFFFFFF 的地址（高位为 1）会被 `getInt` 解析成负数。实践中 Dalvik 进程的高地址段（如栈）很少需要 dump，但若遇到，要注意 JSON 里传负数时部分 shell 的转义问题。

::: warning 输出文件名就是起始地址
`DumpMemCommandHandler` 用 `String.valueOf(start)` 当文件名：
```java
this.dumpFileName = String.valueOf(start);  // 例如 "87654321"
```
所以产物是 `/data/data/<包名>/files/87654321`（无扩展名）。多次 dump 不同地址不会冲突，但**同一地址重复 dump 会覆盖**。
:::

## 同进程无 ptrace 读取原理

为什么 `dump_mem` 能直接读目标进程内存，不需要 root 也不需要 ptrace？因为 **ZjDroid 和目标 App 在同一个进程里**。

Xposed 注入的机制是把 ZjDroid 的代码**直接加载进目标 App 的进程**。所以当 `NativeFunction.dumpMemory(addr, len)` 执行时，它就是在目标进程自己的地址空间里跑，`memcpy(buffer, (void*)addr, len)` 读的是"自己的内存"——进程读自己的内存天然合法，无需任何跨进程权限。

```mermaid
flowchart LR
    subgraph "目标 App 进程（一个进程）"
        A["Dalvik 虚拟机<br/>跑着 App 代码"]
        B["ZjDroid 代码<br/>（Xposed 注入进来）"]
        C["libdvmnative.so<br/>（同一进程内的 so）"]
        MEM["进程地址空间<br/>DEX/堆/栈/so 映射"]
    end
    B --> C
    C -->|"memcpy 自己进程的内存<br/>天然合法、无需 ptrace"| MEM
```

对比 PC 端工具（gdbserver、frida-server 跨进程附加）需要 root 或调试权限，ZjDroid 的同进程读取是它"在设备上顺手"的根本原因。

### 但有一个前提：地址必须已映射

同进程读取合法，**不代表任何地址都能读**。如果 `startaddr` 落在**未映射**的地址段（比如还没有 `mmap` 出来的区域，或已 `munmap` 的区域），`memcpy` 会触发 `SIGSEGV`，目标进程直接崩。

::: danger 不要拿任意地址去试
`dump_mem` 不会校验地址合法性。拿一个瞎编的地址去 dump，大概率直接把目标 App 搞崩。**地址必须来自可信来源**：mCookie、hprof 里的对象地址、IDA/GDB 确认的地址。dump 前先想清楚"这个地址此刻是不是已经被映射了"。
:::

## 产物分析：在 PC 上怎么看那堆原始字节

`dump_mem` 的产物是无扩展名的原始字节文件，没有任何结构。在 PC 上分析它：

```bash
# 拉到 PC
adb pull /data/data/com.target/files/87654321 ./memdump.bin

# 用 hexdump 快速看
hexdump -C memdump.bin | head

# 或用 xxd
xxd memdump.bin | head

# 用 strings 抓可读字符串（找密钥、URL 等明文）
strings -a memdump.bin | grep -iE 'http|key|token|password'
```

更专业的工具：010 Editor（可套 DEX 结构模板）、IDA（当二进制段加载）、Wireshark 的 hex 视图。如果 dump 的是 DEX 结构体，可以手写一个小脚本按 Dalvik `DexFile` 结构体偏移解析字段。

## 常见踩坑

| 现象 | 根因 | 对策 |
|------|------|------|
| 发完指令 App 直接闪退 | startaddr 落在未映射地址，SIGSEGV | 只用可信来源的地址；先小 length 试探（如 64 字节） |
| `the cmd is invalid` | JSON 里 `startaddr` 写成了 `start` | 源码解析的 key 是 `startaddr`，不是 `start` |
| 产物文件是空的或很短 | 地址合法但 length 超出已映射区间，读到边界就停了 | 减小 length 分段 dump |
| 拿 mCookie 当地址 dump 出来看不懂 | Dalvik `DexFile` 结构体偏移因版本而异 | 对照目标 Android 版本的 Dalvik 源码看偏移；或直接用 `dump_dexfile` 走标准路径 |
| 十六进制地址喂进去没反应 | JSON 里地址应该是**十进制整数**，不是 `0x...` | 把 `0x53A4F31` 换算成 `87654321` 再传 |

## dump_mem vs dump_dexfile vs backsmali

| | `dump_mem` | `dump_dexfile` | `backsmali` |
|---|---|---|---|
| 输入 | 任意地址 + 长度 | mCookie（经 dexpath） | mCookie（经 dexpath） |
| 输出 | 原始字节（无结构） | odex 格式 DEX | 标准 DEX |
| 是否懂 DEX 结构 | ❌ 完全不懂，纯字节拷贝 | ✅ native 层懂 Dalvik 结构 | ✅ dexlib2 懂 DEX 结构 |
| 速度 | 最快（一次 memcpy） | 快（native 一步） | 慢（反汇编+重组） |
| 适用 | 任意内存取证、手动验证 | 快速拿 DEX | 拿可读 DEX |

一句话：`dump_mem` 是"给我地址我给你字节"的瑞士军刀，`dump_dexfile`/`backsmali` 是"我知道这是 DEX、按 DEX 结构处理"的专用工具。三者共享同一条同进程内存读取通道。

## 📎 交叉链接

- 基础用法与指令 → [内存区域 Dump](./mem-dump)
- mCookie 为何是地址 → [DEX 在内存中的结构与 mCookie 原理](../architecture/dex-in-memory)
- JNI 读内存原理 → [Native 层与 JNI 桥](../architecture/native-bridge)
- 堆 dump 联动 → [Dalvik 堆 Dump](./heap-dump)
- 脱壳端到端流程 → [脱壳端到端实战时序](../architecture/unpacking-end-to-end)

## 小结

`dump_mem` 的难点不在指令本身，而在"地址从哪来"和"读到的字节怎么用"。地址的真实来源是 mCookie（它本身就是 Dalvik 结构体指针）、hprof 里的对象地址、IDA/GDB 的地址、或自己 hook 出的指针——**不是** `dump_dexinfo` 日志（它只给 filepath 和 mCookie）。32 位整数寻址划定了硬边界，同进程读取免去了 ptrace 但要求地址已映射。把 `dump_mem` 和 `dump_dexfile`、`dump_heap` 组合使用，能从字节、DEX、Java 对象三个视角交叉印证同一片内存，这是 ZjDroid 内存取证能力的真正威力。
