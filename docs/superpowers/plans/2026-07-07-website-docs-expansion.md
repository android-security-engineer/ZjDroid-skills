# ZjDroid 文档站扩充（实战篇 + 数据模型总览 + 日志规约）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: `superpowers:subagent-driven-development`
> Steps use checkbox (`- [ ]`) syntax.

**Goal:** 在已有 204 篇文档基础上，扩充 5 篇高价值新文档（端到端脱壳实战、hprof 实操分析、日志格式规约、dexlib2 两个深层包的数据模型总览），并加厚 2 篇薄篇，使文档从"覆盖全"升级为"实战深"。

**Architecture:** 自身源码 55 类已由 source/ 全覆盖，不再新增逐类文档。本轮扩充沿三条线：① features/ 加 2 篇实战向（脱壳走查、hprof 分析），区别于 architecture/ 的原理向；② reference/ 加 1 篇日志格式规约，被多篇引用；③ internals/dexlib2/ 加 2 篇包总览，覆盖 immutable（79 类）与 dexbacked（数十类）深层子包——这两个子包源码类多但属数据模型，做"架构分层 + 代表性类对比 + 指令族命名规律"总览而非逐类。所有新文档首行即加 frontmatter（规避 cleanUrls 死链误报），配 mermaid/asciiflow 图，含 GitHub 源码链接。

**Tech Stack:** VitePress 1.6.4, vitepress-plugin-mermaid, base=/ZjDroid-skills/, cleanUrls:true, ignoreDeadLinks:true。自身源码在 `src/com/android/reverse/`，第三方库在 `src/org/jf/dexlib2/`。GitHub 仓库 `github.com/android-security-engineer/ZjDroid-skills`。

**Risks:**
- dexlib2 深层包类多（immutable/instruction 38 类、dexbacked/instruction 36 类），逐类讲会失控 → 缓解：总览文档只讲架构分层、命名规律、2-3 个代表性类对比，不逐类枚举
- 新增 features/reference 文档需手动改 config.mts 侧边栏，遗漏则侧边栏不显示 → 缓解：每个 Task 含"接入侧边栏"Step，build 后目视确认
- cleanUrls:true + 无 frontmatter 会触发"401 dead link"build 误报 → 缓解：每篇新文档首行即加 frontmatter，最后统一 `npx vitepress build` 验证

---

### Task 1: dexlib2 immutable 包数据模型总览

**Depends on:** None
**Files:**
- Create: `website/internals/dexlib2/immutable-data-models.md`
- Modify: `website/internals/dexlib2/index.md`（加新篇链接）

- [ ] **Step 1: 创建 immutable-data-models.md — 总览 dexlib2/immutable 包的不可变数据模型架构**

```markdown
---
title: immutable 包：不可变数据模型
order: 60
---

# 🧱 immutable 包：不可变数据模型

`src/org/jf/dexlib2/immutable/` 是 dexlib2 的**不可变（immutable）数据模型实现**——所有 DEX 元素（类、方法、字段、指令、注解、编码值）在这里都有一个"构造后不可变"的对应类。共 79 个类，是 baksmali 反向重建 DEX 时的核心数据载体。

## 为什么需要不可变模型

DEX 元素有两种读取方式：① **dexbacked**（按偏移现读现解，省内存但每次访问都要解析）；② **immutable**（构造时一次性读出所有字段存为 final，访问快但占内存）。immutable 模型用于**写 DEX / 重组 DEX**场景——`DexFileBuilder` 接收的就是 immutable 对象。

```mermaid
flowchart LR
    subgraph READ["读 DEX"]
        DEX["内存中的 DEX 字节"] --> DB["DexBacked*<br/>现读现解(按偏移)"]
    end
    subgraph WRITE["写 DEX / 重组"]
        DB -->|"of() 转换"| IM["Immutable*<br/>final 字段缓存"]
        IM --> BUILDER["DexFileBuilder"]
        BUILDER --> OUT["新 DEX 字节"]
    end
    DB -.->|"实现同一接口"| IF["Instruction/ClassDef 接口"]
    IM -.->|"实现同一接口"| IF
```

## 三层继承结构

immutable 包的所有类继承自 `ImmutableDexFile` → 元素类 → 具体形态：

| 层级 | 类 | 职责 |
|------|------|------|
| 顶层 | `ImmutableDexFile` | 整个 DEX 文件的不可变容器，持有 class 集合 |
| 元素 | `ImmutableClassDef` `ImmutableMethod` `ImmutableField` | DEX 三大元素（类/方法/字段）的不可变形态 |
| 实现 | `ImmutableInstruction21c` 等 | 具体指令格式的不可变实现 |

## 指令族的命名规律

immutable 指令类按 Dalvik 指令格式（format）命名，规律是 `ImmutableInstruction<format>`：

- `ImmutableInstruction10t` — format 10t（1 字节操作码 + 跳转偏移，如 `goto`）
- `ImmutableInstruction21c` — format 21c（1 寄存器 + 类型/字符串引用，如 `const-string`）
- `ImmutableInstruction35c` — format 35c（最多 5 寄存器 + 引用，如 `invoke-virtual`）
- `ImmutableInstruction3rc` — format 3rc（寄存器范围 + 引用，如 `invoke-virtual/range`）

命名中数字编码了指令的字节布局：`21c` = 2 字节中 1 个寄存器位 + c 类引用。详见 [Dalvik 指令格式](https://source.android.com/devices/tech/dalvik/dalvik-bytecode)。

## 代表性类对比：ImmutableInstruction21c

[`ImmutableInstruction21c`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/org/jf/dexlib2/immutable/instruction/ImmutableInstruction21c.java) 是 format 21c 指令的不可变实现：

```java
public class ImmutableInstruction21c extends ImmutableInstruction implements Instruction21c {
    private final int registerA;
    private final ImmutableReference reference;

    public ImmutableInstruction21c(@Nonnull Opcode opcode, int registerA, @Nonnull Reference reference) {
        super(opcode);
        this.registerA = registerA;          // 构造时存值
        this.reference = ImmutableReference.of(reference);
    }

    public static ImmutableInstruction21c of(Instruction21c instruction) {
        // of() 工厂方法：若入参已是 immutable 则直接返回，避免重复构造
        if (instruction instanceof ImmutableInstruction21c) return (ImmutableInstruction21c) instruction;
        return new ImmutableInstruction21c(instruction.getOpcode(), instruction.getRegisterA(), instruction.getReference());
    }

    @Override public int getRegisterA() { return registerA; }        // getter 直接返回
    @Nonnull @Override public ImmutableReference getReference() { return reference; }
}
```

对比 DexBackedInstruction21c 的"现读现解"：

| 维度 | ImmutableInstruction21c | DexBackedInstruction21c |
|------|------------------------|------------------------|
| 字段 | `final registerA/reference` 构造时存 | 持有 `dexFile + instructionStart` 偏移 |
| getter | `return registerA` | `dexFile.readUbyte(instructionStart + 1)` 现读 |
| 访问成本 | O(1) | 每次访问都解析字节 |
| 适用 | 写 DEX / 反复访问 | 一次性遍历 / 省内存 |

两者都实现 `Instruction21c` 接口，调用方可透明替换——这是 dexlib2 能在"读"和"写"之间无缝转换的关键。

## of() 工厂模式

几乎所有 immutable 类都有静态 `of(XxxInstruction)` 方法，规则统一：入参若已是 immutable 实例则直接返回（避免复制），否则新构造。这让"dexbacked → immutable"的批量转换不会产生冗余对象。

## 编码值族（EncodedValue）

DEX 里的常量值（字段默认值、注解实参）用编码值族表示，immutable 包提供 13 种：

| 族 | 类 | 用途 |
|----|------|------|
| 标量 | `ImmutableIntEncodedValue` `ImmutableBooleanEncodedValue` `ImmutableStringEncodedValue` ... | int/boolean/String 等基本类型默认值 |
| 复合 | `ImmutableArrayEncodedValue` `ImmutableAnnotationEncodedValue` | 数组、注解 |
| 工厂 | `ImmutableEncodedValueFactory` | 按运行时类型分派到具体 immutable 类 |

## 📎 相关

- dexbacked 对照 → [dexbacked 包：按偏移读取的数据模型](./dexbacked-data-models)
- 重组 DEX 的使用方 → [DexFileBuilder 源码精讲](../../source/smali/DexFileBuilder)
- baksmali 反汇编流程 → [baksmali 子系统](../baksmali/)

## 小结

| 要点 | 说明 |
|------|------|
| 定位 | 不可变数据模型，用于写/重组 DEX |
| 类数 | 79 个，按 DEX 元素 + 指令格式 + 编码值分层 |
| 命名 | `Immutable<Element>` / `ImmutableInstruction<format>` |
| 关键模式 | `of()` 工厂避免重复构造；与 dexbacked 实现同一接口可互换 |
| 在 ZjDroid 中 | `MemoryBackSmali` 走 baksmali → immutable → DexFileBuilder 重组 DEX |
```

- [ ] **Step 2: 在 dexlib2/index.md 加新篇链接 — 接入包总览索引**

文件: `website/internals/dexlib2/index.md`（在现有包列表末尾追加）

```markdown
- [immutable 包：不可变数据模型](./immutable-data-models) — 79 个不可变类，写/重组 DEX 的数据载体，含指令族命名规律与 of() 工厂模式
- [dexbacked 包：按偏移读取的数据模型](./dexbacked-data-models) — 按偏移现读现解的轻量数据模型，与 immutable 实现同一接口可互换
```

- [ ] **Step 3: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"
  - Output does NOT contain: "Build failed"

- [ ] **Step 4: 提交**

Run: `git add website/internals/dexlib2/immutable-data-models.md website/internals/dexlib2/index.md && git commit -m "docs(internals): add dexlib2 immutable package data models overview"`

---

### Task 2: dexlib2 dexbacked 包数据模型总览

**Depends on:** Task 1（同属 dexlib2 总览，引用 immutable 篇做对照）
**Files:**
- Create: `website/internals/dexlib2/dexbacked-data-models.md`
- Modify: `website/internals/dexlib2/index.md`（若 Task 1 未追加则追加，已追加则跳过）

- [ ] **Step 1: 创建 dexbacked-data-models.md — 总览 dexlib2/dexbacked 包的按偏移读取模型**

```markdown
---
title: dexbacked 包：按偏移读取的数据模型
order: 61
---

# 📖 dexbacked 包：按偏移读取的数据模型

`src/org/jf/dexlib2/dexbacked/` 是 dexlib2 的**按偏移读取（lazy/backed）数据模型**——所有 DEX 元素类只持有 `DexBackedDexFile` 引用 + 在 DEX 字节中的起始偏移，getter 调用时才现读现解。这是 baksmali **读取 DEX** 时的主力模型，省内存、适合一次性遍历。

## 与 immutable 的定位分工

| 维度 | dexbacked | immutable |
|------|-----------|-----------|
| 读取时机 | 懒加载，getter 时现读 | 构造时一次性读全 |
| 内存 | 低（只存偏移） | 高（存所有字段） |
| 访问成本 | 每次 getter 都解析字节 | O(1) |
| 主用途 | 读 DEX / 遍历 | 写 DEX / 重组 |
| 在 ZjDroid 中 | baksmali 读内存 DEX | DexFileBuilder 重组输出 |

两者实现同一接口（`Instruction21c`、`ClassDef` 等），可在 `of()` 工厂方法间转换——详见 [immutable 包总览](./immutable-data-models)。

## 核心入口：DexBackedDexFile

[`DexBackedDexFile`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/org/jf/dexlib2/dexbacked/DexBackedDexFile.java) 是整个 dexbacked 模型的根，持有 DEX 字节缓冲：

```java
public class DexBackedDexFile extends DexFile {
    private final DexBackedDexFile dexFile;
    private final int hashCode;
    // 持有底层的 ByteBuffer/byte[]，所有子元素都通过它读字节

    public DexBackedDexFile(@Nonnull DexBackedDexFile dexFile, int offset) { ... }

    // 各 section 的入口：返回按偏移迭代的器
    public DexBackedClassDef getClassDef(int index) { ... }
    public Collection<DexBackedClassDef> getClasses() { ... }
}
```

子元素（`DexBackedClassDef`、`DexBackedMethod` 等）只存 `dexFile + 偏移`，getter 时委托 `dexFile.readUbyte/readUshort` 现读。

## raw 子包：DEX 物理布局

`dexbacked/raw/`（23 个类）映射 DEX 文件的物理 section 布局，按 DEX 头里的 offset 表逐 section 读取：

```mermaid
flowchart TD
    HEADER["HeaderItem<br/>DEX 头(魔数/校验/各 section 偏移)"]
    HEADER --> S1["StringIdItem<br/>字符串 ID 表"]
    HEADER --> S2["TypeIdItem<br/>类型 ID 表"]
    HEADER --> S3["ProtoIdItem<br/>方法原型 ID 表"]
    HEADER --> S4["FieldIdItem<br/>字段 ID 表"]
    HEADER --> S5["MethodIdItem<br/>方法 ID 表"]
    HEADER --> S6["ClassDefItem<br/>类定义表"]
    S6 --> S7["ClassDataItem<br/>类数据(方法/字段)"]
    S7 --> S8["CodeItem<br/>方法字节码"]
    S1 & S2 & S3 --> DATA["data 区<br/>实际字符串/类型字符串"]
```

每个 `*Item` 类对应 DEX 文件格式的一个 section，提供 `readUbyte/readUshort/readInt` 在该 section 内按偏移读取。详见 [Dalvik DEX 格式](https://source.android.com/devices/tech/dalvik/dex-format)。

## 指令族的命名规律（与 immutable 一致）

`DexBackedInstruction<format>` 按 Dalvik 指令格式命名：

- `DexBackedInstruction21c` — 1 寄存器 + 引用
- `DexBackedInstruction35c` — 5 寄存器 + 引用（invoke 系）
- `DexBackedInstruction3rc` — 寄存器范围 + 引用（invoke/range）

命名规律与 immutable 包完全对称，便于在两套模型间对照。

## 代表性类对比：DexBackedInstruction21c

```java
public class DexBackedInstruction21c extends DexBackedInstruction implements Instruction21c {
    public DexBackedInstruction21c(@Nonnull DexBackedDexFile dexFile, int opcode, int instructionStart) {
        super(dexFile, opcode, instructionStart);   // 只存偏移
    }

    @Override public int getRegisterA() {
        return dexFile.readUbyte(instructionStart + 1);   // 现读：偏移+1 处读 1 字节
    }

    public Reference getReference() {
        int referenceIndex = dexFile.readUshort(instructionStart + 2);  // 偏移+2 处读引用索引
        // 按 opcode.referenceType 分派到字符串/类型/方法引用
        return dexFile.getStringReference(referenceIndex);  // 例如
    }
}
```

对比 `ImmutableInstruction21c.getRegisterA() = return registerA`（直接返回缓存值）——现读现解的代价是每次访问都解析字节，但省了构造时的全量读取。

## BaseDexBuffer：字节读取基类

`BaseDexBuffer` 是所有 raw 类的基类，提供按偏移读取基础类型的方法：

| 方法 | 读取 | 字节数 |
|------|------|--------|
| `readUbyte(offset)` | 无符号 byte | 1 |
| `readUshort(offset)` | 无符号 short | 2 |
| `readInt(offset)` | 有符号 int | 4 |
| `readLong(offset)` | long | 8 |

所有读取都基于一个共享的字节缓冲（`byte[]` 或 `ByteBuffer`），偏移是相对当前 section 的。

## 在 ZjDroid 中的角色

```mermaid
flowchart LR
    MEM["内存中的 DEX<br/>(mCookie 指向)"] -->|"dexlib2 MemoryReader<br/>包装为字节源"| DBF["DexBackedDexFile"]
    DBF --> BAK["baksmali 遍历<br/>DexBackedClassDef/Method/Instruction"]
    BAK --> SMALI["smali 文本"]
```

ZjDroid 的 `MemoryBackSmali` 把内存 DEX 包装成字节源交给 `DexBackedDexFile`，baksmali 由此遍历出所有类/方法/指令——这是脱壳链路中"读 DEX"的一侧。

## 📎 相关

- immutable 对照 → [immutable 包：不可变数据模型](./immutable-data-models)
- 字节读取基类 → [BaseDexBuffer](./dexbacked/BaseDexBuffer)（若已有则链，否则链 index）
- MemoryBackSmali 使用方 → [MemoryBackSmali 源码精讲](../../source/smali/MemoryBackSmali)

## 小结

| 要点 | 说明 |
|------|------|
| 定位 | 按偏移懒加载模型，读 DEX 的主力 |
| 核心入口 | DexBackedDexFile 持有字节缓冲 |
| 子包 | raw（23类，物理 section）/ instruction / value / util |
| 命名 | 与 immutable 对称：DexBackedInstruction\<format\> |
| 在 ZjDroid 中 | MemoryBackSmali 读内存 DEX 的入口 |
```

- [ ] **Step 2: 接入 dexlib2/index.md（若 Task 1 已加则跳过）**

Run: `grep -q "dexbacked-data-models" website/internals/dexlib2/index.md && echo "ALREADY_LINKED" || echo "NEED_ADD"`
Expected: 若 `NEED_ADD`，把 Task 1 Step 2 的两行链接追加到 index.md

- [ ] **Step 3: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 4: 提交**

Run: `git add website/internals/dexlib2/dexbacked-data-models.md website/internals/dexlib2/index.md && git commit -m "docs(internals): add dexlib2 dexbacked package data models overview"`

---

### Task 3: 日志格式规约参考

**Depends on:** None
**Files:**
- Create: `website/reference/log-format.md`
- Modify: `website/.vitepress/config.mts`（reference 侧边栏加条目）

- [ ] **Step 1: 创建 log-format.md — 规约全站 logcat 日志行的格式与 tag**

```markdown
---
title: 日志格式规约
---

# 📜 日志格式规约

ZjDroid 所有输出走 logcat，分两个 tag、若干标志行。本页是全站日志行的**格式速查与规约**——掌握这些行规约，就能在刷屏的 logcat 里快速定位关键信息。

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
```

- [ ] **Step 2: 在 config.mts reference 侧边栏加条目 — 接入日志规约**

文件: `website/.vitepress/config.mts`（找到 `'/reference/'` sidebar 块，在 items 列表末尾追加）

```typescript
// 在 reference sidebar 的 items 数组末尾追加：
{ text: '日志格式规约', link: '/reference/log-format' }
```

- [ ] **Step 3: 验证 build + 侧边栏**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"
  - Output does NOT contain: "Build failed"

- [ ] **Step 4: 提交**

Run: `git add website/reference/log-format.md website/.vitepress/config.mts && git commit -m "docs(reference): add logcat log format specification reference"`

---

### Task 4: hprof 实操分析实战篇

**Depends on:** Task 3（引用 log-format 的产物路径行规约）
**Files:**
- Create: `website/features/heap-dump-analysis.md`
- Modify: `website/.vitepress/config.mts`（features 侧边栏加条目）
- Modify: `website/features/heap-dump.md:90-124`（加"深入分析"衔接段）

- [ ] **Step 1: 创建 heap-dump-analysis.md — 讲透拿到 hprof 后怎么用 MAT 找泄漏与敏感数据**

```markdown
---
title: hprof 实操分析：用 MAT 找泄漏与敏感数据
---

# 🔬 hprof 实操分析：用 MAT 找泄漏与敏感数据

[dump_heap](./heap-dump) 给你一个 `<PID>.hprof`，但拿到文件只是开始——怎么从几十 MB 的堆快照里**定位内存泄漏**、**挖出残留的敏感明文**，才是堆 dump 的真正价值。本篇用两个场景讲透 hprof 的实操分析流程。

## 前置：格式转换

Android 导出的 hprof 与标准 Java hprof 格式略有不同，MAT 直接打开会报错。先转换：

```bash
# 拉到 PC
adb shell su -c "cp /data/data/com.example.target/files/12345.hprof /sdcard/"
adb pull /sdcard/12345.hprof ./

# 转 MAT 可读格式
hprof-conv 12345.hprof standard.hprof
```

::: tip hprof-conv 在哪
`hprof-conv` 在 Android SDK 的 `platform-tools/` 目录下。确认 `platform-tools` 在 PATH 里，或用完整路径 `~/Android/Sdk/platform-tools/hprof-conv`。
:::

## 工具选择

| 工具 | 优势 | 适合 |
|------|------|------|
| [MAT](https://eclipse.org/mat/) | 支配树、GC 路径、泄漏 suspects 自动报告 | 深度分析泄漏 |
| Android Studio Profiler | 集成、可视化对象图 | 快速浏览 |
| [VisualVM](https://visualvm.github.io/) | 轻量 | 简单查看 |

本篇以 MAT 为例（找泄漏最专业）。

## 场景一：找内存泄漏

App 反复进退出某 Activity，内存涨不回——典型泄漏。

### 步骤 1：开泄漏 suspects 报告

MAT 打开 hprof 后选 "Leak Suspects Report"，自动生成疑似泄漏点：

```mermaid
flowchart LR
    OPEN["打开 hprof"] --> LEAK["Leak Suspects<br/>自动报告"]
    LEAK --> SUSPECT["Problem Suspect 1<br/>某对象占内存 X%"]
    SUSPECT --> DOM["点开看支配树<br/>Dominator Tree"]
    DOM --> PATH["找到 GC Roots<br/>最短路径"]
    PATH --> FIX["定位引用链<br/>→ 改代码"]
```

### 步骤 2：用 Dominator Tree 看谁占内存最多

`Histogram` → 选按 retained size 排序 → 找异常大的对象。retained size = 该对象被 GC 后能释放的内存。

### 步骤 3：找 GC Roots 引用链

对可疑对象右键 → `Merge Shortest Paths to GC Roots` → `exclude weak/soft references`——这条链告诉你"谁持有这个对象导致它没法回收"。

常见泄漏根因（ZjDroid 监控目标 App 时常见）：

| 链上的持有者 | 泄漏原因 |
|-------------|---------|
| 单例静态字段持有 Activity | 单例生命周期长于 Activity |
| 内部类持有外部 Activity | 非静态内部类隐式引用 |
| 注册的 BroadcastReceiver/Listener 未反注册 | `registerReceiver` 后忘 `unregister`（ZjDroid 的 `ContextImplHook` 会监控到注册） |

## 场景二：挖敏感数据残留

App 解密出的密钥、token、明文密码常驻堆里。hprof 里能直接捞出来。

### 步骤 1：用 OQL 查可疑类型

MAT 的 OQL（Object Query Language）按类名查对象：

```sql
-- 查所有 byte[]，按 size 降序
SELECT s, s.length, toString(s) FROM byte[] s WHERE s.length > 32

-- 查 String 包含 "key"/"token"/"password"
SELECT s FROM java.lang.String s WHERE s.toString().matches(".*(?i)(key|token|password).*")
```

### 步骤 2：看对象内容

OQL 结果双击对象 → `Copy` → `Value`，直接看 byte[]/String 的内容。解密后的明文常以 `byte[]` 形式暂存。

### 步骤 3：追引用关系（谁持有了这段明文）

对可疑对象右键 → `List Objects` → `with incoming references`——告诉你哪个业务对象持有这段明文，从而定位解密逻辑所在的类。

```mermaid
flowchart TD
    OQL["OQL 查 byte[]/String"] --> LIST["列出匹配对象"]
    LIST --> VIEW["看内容<br/>找明文密钥/token"]
    VIEW --> REF["incoming references<br/>谁持有它"]
    REF --> CLASS["定位业务类<br/>→ 脱壳后看该类解密逻辑"]
```

## 与 dump_mem 联动

hprof 给 Java 堆对象视角，`dump_mem` 给 Native 内存字节视角。两者互补：

- hprof 里看到 `byte[]` 持有解密明文，想看它在 Native 层是否还有副本 → 用对象地址 `dump_mem` 周边区域；
- `dump_mem` 抓到一段疑似密钥，想找哪个 Java 对象持有 → 对照 hprof 引用关系。

详见 [内存 Dump 进阶](./mem-dump-advanced) 的"联动取证"一节。

## 实操检查清单

- [ ] hprof 已 `hprof-conv` 转换
- [ ] MAT 打开无报错
- [ ] 跑完 Leak Suspects 报告
- [ ] 至少看了一次 Dominator Tree（按 retained size 排序）
- [ ] 至少跑了一次 OQL 查 byte[]/String
- [ ] 对可疑对象看过 incoming references

## 📎 相关

- 导出 hprof → [Dalvik 堆 Dump](./heap-dump)
- 与 dump_mem 联动 → [内存 Dump 进阶](./mem-dump-advanced)
- 日志里 hprof 路径行 → [日志格式规约](../reference/log-format)
- MAT 官方 → [eclipse.org/mat](https://eclipse.org/mat/)

## 小结

| 要点 | 说明 |
|------|------|
| 前置 | `hprof-conv` 转 MAT 格式 |
| 找泄漏 | Leak Suspects → Dominator Tree → GC Roots 引用链 |
| 挖敏感数据 | OQL 查 byte[]/String → 看内容 → incoming references 定位业务类 |
| 联动 | 与 dump_mem 互补，Java 堆 + Native 内存双视角 |
```

- [ ] **Step 2: 在 config.mts features 侧边栏加条目 — 接入 hprof 分析篇**

文件: `website/.vitepress/config.mts:181-200`（features sidebar items 列表，在 heap-dump 之后追加）

```typescript
// 在 { text: 'Dalvik 堆 Dump', link: '/features/heap-dump' } 之后追加：
{ text: 'hprof 实操分析', link: '/features/heap-dump-analysis' }
```

- [ ] **Step 3: 在 heap-dump.md 加"深入分析"衔接段 — 引导到新篇**

文件: `website/features/heap-dump.md:110-112`（在 `::: tip Android hprof 格式转换` 块之后、`## 📌 小结` 之前插入）

```markdown
## 🔬 拿到 hprof 之后怎么分析

本篇只讲"怎么导出 hprof"。拿到文件后的**深度分析**——用 MAT 找内存泄漏、用 OQL 挖残留的密钥/token 明文、与 dump_mem 联动取证——见专门篇：

→ [hprof 实操分析：用 MAT 找泄漏与敏感数据](./heap-dump-analysis)
```

- [ ] **Step 4: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 5: 提交**

Run: `git add website/features/heap-dump-analysis.md website/.vitepress/config.mts website/features/heap-dump.md && git commit -m "docs(features): add hprof hands-on analysis with MAT and OQL"`

---

### Task 5: 端到端脱壳实战走查篇

**Depends on:** Task 3（引用 log-format 的日志行规约）、Task 4（引用 heap-dump-analysis）
**Files:**
- Create: `website/features/unpacking-walkthrough.md`
- Modify: `website/.vitepress/config.mts`（features 侧边栏加条目）

- [ ] **Step 1: 创建 unpacking-walkthrough.md — 一个加固 App 从 0 到拿到可读 dex 的完整走查**

```markdown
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

## 小结

| 步骤 | 指令 | 产出 |
|------|------|------|
| 环境自检 | `getprop` + `has hook` | 确认可脱 |
| 列 DEX | `dump_dexinfo` | DEX 路径 + mCookie 清单 |
| 定位业务 DEX | `dump_class` | 类名清单 |
| 脱壳 | `backsmali` / `dump_dexfile` | dexfile.dex / odex |
| 取产物 | `adb pull` | PC 上的 dex |
| 看代码 | `jadx-gui` | 真实业务代码 |
```

- [ ] **Step 2: 在 config.mts features 侧边栏加条目 — 接入脱壳走查篇**

文件: `website/.vitepress/config.mts`（features sidebar items 列表，在 backsmali 之后追加）

```typescript
// 在 { text: '内存 BackSmali 脱壳', link: '/features/backsmali' } 之后追加：
{ text: '端到端脱壳实战走查', link: '/features/unpacking-walkthrough' }
```

- [ ] **Step 3: 验证 build + 全站无死链**

Run: `cd website && rm -rf .vitepress/cache && npx vitepress build 2>&1 | grep -E "dead link\(s\)|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"
  - Output does NOT contain: "401 dead link" or "Build failed"

- [ ] **Step 4: 提交**

Run: `git add website/features/unpacking-walkthrough.md website/.vitepress/config.mts && git commit -m "docs(features): add end-to-end unpacking walkthrough with mermaid flowchart"`

---

## 执行说明

5 个 Task 中：Task 1 与 Task 2 弱依赖（同属 dexlib2 总览，Task 2 引用 Task 1 的对照），可串行；Task 3 独立；Task 4 依赖 Task 3（引用日志规约）；Task 5 依赖 Task 3 + Task 4。建议按 1→2→3→4→5 顺序执行，每个 Task 的 build 验证 Step 确保不引入死链。
