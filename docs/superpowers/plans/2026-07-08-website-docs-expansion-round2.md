# ZjDroid 文档站扩充第二轮（MethodItem 体系 + 恶意 App 案例 + smali 速查 + 多 DEX 策略）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: `superpowers:subagent-driven-development`
> Steps use checkbox (`- [ ]`) syntax.

**Goal:** 在 209 篇基础上再增 5 篇，覆盖 baksmali 反汇排版核心 MethodItem 体系、端到端恶意 App 分析案例、smali 语法速查、Adaptors 包总览、多 DEX 脱壳策略，使文档从"功能全"走向"实战深 + 原理透"。

**Architecture:** baksmali/Adaptors 17 类只有 2 类有文档，MethodItem 体系 24 个子类是反汇编 smali 排版的核心但散落在 MethodDefinition.md 里——本轮做 MethodItem 体系总览（按 sortOrder 分层讲，不逐类）+ Adaptors 包总览。同时补实战向：恶意 App 端到端分析（脱壳+API监控+hprof 联动，区别于单点 case-study）、多 DEX 逐个脱壳策略。再加 smali 语法速查（新手读反汇编产物的入口）。所有新文档首行加 frontmatter，配 mermaid，含源码链接，接入 config.mts 或 index.md。

**Tech Stack:** VitePress 1.6.4, vitepress-plugin-mermaid, base=/ZjDroid-skills/, cleanUrls:true。baksmali 源码在 `src/org/jf/baksmali/`，GitHub 仓库 `github.com/android-security-engineer/ZjDroid-skills`。

**Risks:**
- MethodItem 24 子类逐类讲会失控 → 缓解：按 sortOrder 分层（标签/寄存器信息/指令/异常处理/空白）讲，代表性类举例
- 恶意 App 案例引用多文档 → 缓解：Task5 依赖 Task3/4 完成后再写
- guide/reference 新文档需手动改 config.mts → 缓解：每 Task 含接入 Step + build 验证

---

### Task 1: Adaptors 包总览

**Depends on:** None
**Files:**
- Create: `website/internals/baksmali/adaptors-overview.md`
- Modify: `website/internals/baksmali/index.md`（加链接）

- [ ] **Step 1: 创建 adaptors-overview.md — 总览 baksmali/Adaptors 包 17 类的反汇编适配器架构**

```markdown
---
title: Adaptors 包：反汇编适配器架构
order: 3
---

# 🧩 Adaptors 包：反汇编适配器架构

`src/org/jf/baksmali/Adaptors/` 是 baksmali 反汇编的**输出适配层**——把 dexlib2 的数据模型对象（`DexBackedClassDef`/`Method`/`Instruction`）转换成可读的 smali 文本。共 17 个类，按职责分四组。

## 架构定位

Adaptors 处于 baksmali 管线的中段——上游是 dexlib2 读取的 DEX 数据模型，下游是 `IndentingWriter` 文本输出：

```mermaid
flowchart LR
    subgraph UP["上游：dexlib2 数据模型"]
        DEX["DexBackedDexFile"]
        CD["DexBackedClassDef"]
        MD["DexBackedMethod"]
        IN["DexBackedInstruction"]
    end
    subgraph AD["Adaptors 适配层（本包）"]
        CLS["ClassDefinition<br/>类级输出"]
        MTH["MethodDefinition<br/>方法级输出"]
        FLD["FieldDefinition<br/>字段级输出"]
        MI["MethodItem 体系<br/>指令排版"]
    end
    subgraph DOWN["下游：文本输出"]
        IW["IndentingWriter<br/>smali 文本"]
    end
    DEX --> CLS
    CD --> CLS
    CLS --> MD --> MTH
    MTH --> IN --> MI
    CD --> FLD
    CLS --> IW
    MTH --> IW
    FLD --> IW
```

## 四组类

| 组 | 代表类 | 职责 |
|----|--------|------|
| 定义类 | `ClassDefinition` `MethodDefinition` `FieldDefinition` | 把类/方法/字段转成 smali 的 `.class`/`.method`/`.field` 声明 |
| 排版类 | `MethodItem` 及 24 个子类 | 方法体内指令的排序与文本输出（详见 [MethodItem 体系](./method-item-system)） |
| 格式类 | `AnnotationFormatter` `ReferenceFormatter` `RegisterFormatter` | 注解、引用、寄存器的格式化 |
| 写出类 | `CommentingIndentingWriter` | 带注释的缩进文本 writer |

## 定义类三件套

`ClassDefinition` 是入口，持有 `ClassDef` 数据模型，`writeTo` 时遍历字段和方法：

```mermaid
flowchart TD
    CD["ClassDefinition.writeTo(ClassDef)"] --> H[".class 头<br/>继承/接口/注解"]
    H --> F["遍历字段<br/>→ FieldDefinition"]
    H --> M["遍历方法<br/>→ MethodDefinition"]
    F --> OUT["IndentingWriter"]
    M --> OUT
```

`MethodDefinition` 更复杂——它要把方法体的指令流转换成**有序的 MethodItem 列表**再逐个写出，详见 [MethodItem 体系](./method-item-system)。

## 格式类

| 类 | 格式化什么 | 示例输出 |
|----|-----------|---------|
| `AnnotationFormatter` | 类/方法/字段注解 | `@Lcom/anno/Test;(value="x")` |
| `ReferenceFormatter` | 指令里的类型/方法/字段引用 | `Lcom/Foo;->bar()V` |
| `RegisterFormatter` | 寄存器名（v0/p0） | `v0`、`p0` |

## CommentingIndentingWriter

`IndentingWriter` 的子类，在写出文本时自动按层级缩进，并支持插入注释行（`;` 开头）。Adaptors 所有类的 `writeTo` 最终都写到这个 writer。

## 在 ZjDroid 中的角色

```mermaid
flowchart LR
    MEM["内存 DEX"] --> DBF["DexBackedDexFile"]
    DBF --> AD["Adaptors<br/>ClassDefinition/MethodDefinition"]
    AD --> SMALI["smali 文本<br/>→ DexFileBuilder 重组"]
```

ZjDroid 的 `MemoryBackSmali` 走 baksmali：内存 DEX → dexlib2 读取 → Adaptors 转 smali → 重组 dex。Adaptors 是"读 DEX 到 smali 文本"这步的核心。

## 📎 相关

- MethodItem 排版机制 → [MethodItem 体系](./method-item-system)
- ClassDefinition 详解 → [ClassDefinition](./ClassDefinition)
- MethodDefinition 详解 → [MethodDefinition](./MethodDefinition)
- dexlib2 数据模型 → [dexbacked 包](../dexlib2/dexbacked-data-models)

## 小结

| 要点 | 说明 |
|------|------|
| 定位 | baksmali 反汇编的输出适配层 |
| 类数 | 17 类，分定义/排版/格式/写出四组 |
| 入口 | ClassDefinition.writeTo |
| 在 ZjDroid 中 | MemoryBackSmali 读 DEX → smali 的核心层 |
```

- [ ] **Step 2: 在 index.md 加链接 — 接入 Adaptors 总览**

文件: `website/internals/baksmali/index.md`（在现有链接列表末尾追加）

```markdown
- [Adaptors 包：反汇编适配器架构](./adaptors-overview) — 17 类反汇编适配器，分定义/排版/格式/写出四组
- [MethodItem 体系：方法体指令排版](./method-item-system) — 24 个 MethodItem 子类按 sortOrder 决定同一地址处的输出顺序
```

- [ ] **Step 3: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 4: 提交**

Run: `git add website/internals/baksmali/adaptors-overview.md website/internals/baksmali/index.md && git commit -m "docs(internals): add baksmali Adaptors package overview"`

---

### Task 2: MethodItem 体系总览

**Depends on:** Task 1（同属 baksmali 总览，引用 Adaptors 总览）
**Files:**
- Create: `website/internals/baksmali/method-item-system.md`
- Modify: `website/internals/baksmali/index.md`（若 Task 1 已加则跳过）
- Modify: `website/internals/baksmali/MethodDefinition.md`（加衔接段）

- [ ] **Step 1: 创建 method-item-system.md — 总览 24 个 MethodItem 子类的排序与输出机制**

```markdown
---
title: MethodItem 体系：方法体指令排版
order: 4
---

# 📐 MethodItem 体系：方法体指令排版

baksmali 反汇编一个方法时，不是逐条指令原样输出——它把方法体拆成一系列 **MethodItem**，每个 MethodItem 代表 smali 文本中的一行（指令、标签、.catch、寄存器信息、注释、空行等），然后按 `getSortOrder()` 排序后逐个写出。这保证了 smali 输出的可读性：标签在前、指令在中、异常处理在后。

## 核心机制：sortOrder 排序

[`MethodItem`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/org/jf/baksmali/Adaptors/MethodItem.java) 是抽象基类，实现 `Comparable`，排序键是 `getSortOrder()` 返回的 double：

```java
public abstract class MethodItem implements Comparable<MethodItem> {
    public int getCodeAddress() { ... }          // 该 item 所属的代码地址
    public abstract double getSortOrder();        // 同一地址内的排序键
    public int compareTo(MethodItem methodItem) {
        // 先按 codeAddress 排，同地址内按 sortOrder 排
        ...
        return ((Double)getSortOrder()).compareTo(methodItem.getSortOrder());
    }
    public abstract boolean writeTo(IndentingWriter writer) throws IOException;
}
```

**排序规则**：先按 `codeAddress`（指令在方法体内的偏移）升序，**同一地址内**按 `getSortOrder()` 升序。

## sortOrder 分层表

24 个 MethodItem 子类按 sortOrder 值分七层：

| 层 | 代表类 | sortOrder | 含义 |
|----|--------|-----------|------|
| 标签 | `LabelMethodItem` | 0 | `:cond_0` 等跳转标签，最前 |
| 调试 | `StartLocalMethodItem` `LineNumberMethodItem` 等 | 负值/小值 | `.local`/`.line` 调试信息 |
| 前寄存器信息 | `PreInstructionRegisterInfoMethodItem` | 99.9 | 指令前的寄存器状态注释 |
| 指令本体 | `InstructionMethodItem` | 100 | 实际的 smali 指令 |
| 后寄存器信息 | `PostInstructionRegisterInfoMethodItem` | 100.1 | 指令后的寄存器状态注释 |
| 结束标签 | `EndTryLabelMethodItem` | 101 | `.end try` 标签 |
| 异常处理 | `CatchMethodItem` | 102 | `.catch` 指令 |
| 空白 | `BlankMethodItem` | `Integer.MAX_VALUE` | 空行分隔，最后 |

::: tip 为什么用 double 不用 int
寄存器信息项要在指令**前后**紧贴输出，用 99.9 / 100.1 这种小数能保证它夹在指令（100）两侧而不需要额外排序逻辑。int 做不到这种"贴身"效果。
:::

## 同一地址的输出样例

假设地址 0x04 处有一条 `if-eqz` 指令带异常处理，排序后输出：

```smali
:try_start_0            # LabelMethodItem, sortOrder=0
                        # BlankMethodItem, MAX_VALUE (实际空白行位置看实现)
if-eqz v0, :cond_0      # InstructionMethodItem, sortOrder=100
    # v0=0              # PreInstructionRegisterInfoMethodItem, 99.9 (在前)
:try_end_0              # EndTryLabelMethodItem, sortOrder=101
.catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0   # CatchMethodItem, 102
```

## MethodItem 体系全景

```mermaid
flowchart TD
    BASE["MethodItem 抽象基类<br/>getCodeAddress/getSortOrder/writeTo"]
    BASE --> LBL["标签层<br/>LabelMethodItem=0"]
    BASE --> DBG["调试层<br/>StartLocal/EndLocal/LineNumber<br/>BeginEpilogue/EndPrologue/RestartLocal"]
    BASE --> REG["寄存器信息层<br/>PreInstrRegInfo=99.9<br/>PostInstrRegInfo=100.1"]
    BASE --> INS["指令层<br/>InstructionMethodItem=100<br/>+ Format 子类(ArrayData/PackedSwitch/SparseSwitch)"]
    BASE --> TRY["异常处理层<br/>EndTryLabel=101<br/>Catch=102"]
    BASE --> CMT["注释/空白层<br/>CommentMethodItem<br/>BlankMethodItem=MAX_VALUE"]
```

## 指令层的 Format 子包

`Adaptors/Format/` 下的子类处理特殊指令格式：

| 类 | 处理 | 特殊输出 |
|----|------|---------|
| `InstructionMethodItem` | 普通指令 | 标准 smali |
| `PackedSwitchMethodItem` | packed-switch | `.packed-switch` 表 |
| `SparseSwitchMethodItem` | sparse-switch | `.sparse-switch` 表 |
| `ArrayDataMethodItem` | fill-array-data | `.array-data` 块 |
| `UnresolvedOdexInstructionMethodItem` | 未解析 odex 指令 | 注释标记 |
| `InstructionMethodItemFactory` | 工厂 | 按指令 format 分派到具体类 |

## 注释类

| 类 | 输出 | 触发 |
|----|------|------|
| `CommentMethodItem` | `# 注释` | 分析时主动插入的说明 |
| `CommentedOutMethodItem` | 被注释掉的指令 | 死代码/未解析指令 |
| `SyntheticAccessCommentMethodItem` | 合成访问注释 | 编译器生成的 synthetic 方法 |

## 与 MethodDefinition 的关系

[`MethodDefinition`](./MethodDefinition) 负责把方法体指令流转换成 MethodItem 列表：

```mermaid
flowchart LR
    INS["DexBackedInstruction 流"] --> FAC["InstructionMethodItemFactory"]
    FAC --> MI["MethodItem 列表"]
    MI --> SORT["按 codeAddress + sortOrder 排序"]
    SORT --> WRITE["逐个 writeTo(IndentingWriter)"]
    WRITE --> SMALI["smali 方法体文本"]
```

MethodDefinition 还会插入调试 MethodItem（从 `DebugInfo` 解析）、LabelMethodItem（跳转目标）、CatchMethodItem（异常表）。详见 [MethodDefinition](./MethodDefinition)。

## 📎 相关

- Adaptors 包总览 → [Adaptors 包](./adaptors-overview)
- 方法定义 → [MethodDefinition](./MethodDefinition)
- 类定义 → [ClassDefinition](./ClassDefinition)

## 小结

| 要点 | 说明 |
|------|------|
| 核心 | MethodItem 按 codeAddress + sortOrder 排序后写出 |
| sortOrder | double 值分层：标签0/调试负/寄存器99.9,100.1/指令100/异常101,102/空白MAX |
| 子类数 | 24 个，分标签/调试/寄存器/指令/异常/注释六组 |
| 设计巧思 | double 让寄存器信息贴身夹住指令 |
```

- [ ] **Step 2: 接入 index.md（若 Task 1 已加则跳过）**

Run: `grep -q "method-item-system" website/internals/baksmali/index.md && echo "ALREADY" || echo "NEED_ADD"`
Expected: 若 NEED_ADD，把 Task 1 Step 2 的两行链接追加

- [ ] **Step 3: 在 MethodDefinition.md 加衔接段 — 引导到 MethodItem 体系**

文件: `website/internals/baksmali/MethodDefinition.md`（在文末"📎 相关"或小结前插入）

```markdown
## 📐 MethodItem 排版机制

本篇讲 MethodDefinition 如何把方法体转成 MethodItem 列表。MethodItem 体系 24 个子类按 `getSortOrder()` 决定同一地址处的输出顺序——标签在前、指令在中、异常处理在后——详见专门篇：

→ [MethodItem 体系：方法体指令排版](./method-item-system)
```

- [ ] **Step 4: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 5: 提交**

Run: `git add website/internals/baksmali/method-item-system.md website/internals/baksmali/index.md website/internals/baksmali/MethodDefinition.md && git commit -m "docs(internals): add MethodItem system overview with sortOrder layering"`

---

### Task 3: smali 语法速查

**Depends on:** None
**Files:**
- Create: `website/reference/smali-syntax-cheatsheet.md`
- Modify: `website/.vitepress/config.mts`（reference 附录组加条目）

- [ ] **Step 1: 创建 smali-syntax-cheatsheet.md — 新手读反汇编产物的 smali 语法入口**

```markdown
---
title: smali 语法速查
---

# 📝 smali 语法速查

ZjDroid 脱壳后拿到 dex，用 baksmali 反汇编成 smali。本页是**读 smali 的语法速查**——不教你写 smali，教你**看懂**反汇编出来的 smali，定位业务逻辑。

## 基本结构

一个 smali 文件对应一个类：

```smali
.class public Lcom/example/Foo;       # 类声明（L开头;结尾）
.super Ljava/lang/Object;              # 父类
.sourceFile "Foo.java"                 # 源文件名

# 直接方法（类里定义的方法）
.method public constructor <init>()V
    .registers 2                       # 该方法用 2 个寄存器
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

# 虚方法
.method public bar(Ljava/lang/String;)V
    ...
.end method
```

## 类型描述符

smali 用 JVM 类型描述符，不是 Java 写法：

| smali | Java | 含义 |
|-------|------|------|
| `V` | void | 无返回值 |
| `Z` | boolean | 布尔 |
| `B` | byte | 字节 |
| `S` | short | 短整 |
| `C` | char | 字符 |
| `I` | int | 整数 |
| `J` | long | 长整（占 2 寄存器） |
| `F` | float | 单精度 |
| `D` | double | 双精度（占 2 寄存器） |
| `Ljava/lang/String;` | String | 对象类型（L开头;结尾） |
| `[I` | int[] | 数组（[前缀） |
| `[[B` | byte[][] | 二维数组 |

## 寄存器

Dalvik 是寄存器机。方法里 `.registers N` 声明总寄存器数：

```smali
.method public foo(II)V
    .registers 4          # 4 个寄存器：v0,v1（局部）+ p0,p1,p2（参数）
    # p0 = this，p1 = 第一个 int 参数，p2 = 第二个 int 参数
    add-int v0, p1, p2    # v0 = p1 + p2
    return-void
.end method
```

| 寄存器 | 含义 |
|--------|------|
| `v0,v1,...` | 局部寄存器 |
| `p0` | this（实例方法） |
| `p1,p2,...` | 参数 |

::: tip v 和 p 的关系
`p0` 实际就是 `vN`（N=registers-参数数）。baksmali 用 p 前缀让参数更醒目。
:::

## 常用指令

### 移动与赋值

| 指令 | 含义 |
|------|------|
| `move v0, v1` | v0 = v1（int） |
| `move-object v0, v1` | v0 = v1（对象引用） |
| `move-result v0` | v0 = 上一条调用的返回值 |
| `move-result-object v0` | v0 = 上一条调用的返回对象 |
| `const/4 v0, 0x1` | v0 = 1 |
| `const-string v0, "hello"` | v0 = "hello" |

### 调用

| 指令 | 含义 |
|------|------|
| `invoke-virtual {p0, p1}, Lcom/Foo;->bar(Ljava/lang/String;)V` | 调实例方法 |
| `invoke-direct {p0}, Lcom/Foo;-><init>()V` | 调直接方法（构造/private） |
| `invoke-static {}, Lcom/Foo;->getInstance()Lcom/Foo;` | 调静态方法 |
| `invoke-super {p0}, Ljava/lang/Object;->toString()Ljava/lang/String;` | 调父类方法 |
| `invoke-interface {p0}, Ljava/lang/Runnable;->run()V` | 调接口方法 |

调用格式：`invoke-* {寄存器列表}, 类引用->方法名(参数描述符)返回描述符`

### 分支与返回

| 指令 | 含义 |
|------|------|
| `return-void` | 返回 void |
| `return v0` | 返回 int |
| `return-object v0` | 返回对象 |
| `if-eqz v0, :cond_0` | if (v0 == 0) goto :cond_0 |
| `if-nez v0, :cond_0` | if (v0 != 0) goto :cond_0 |
| `goto :cond_0` | 无条件跳转 |
| `:cond_0` | 标签 |

### 字段访问

| 指令 | 含义 |
|------|------|
| `iget v0, p0, Lcom/Foo;->mField:I` | 读实例字段 |
| `iput v0, p0, Lcom/Foo;->mField:I` | 写实例字段 |
| `sget v0, Lcom/Foo;->sField:I` | 读静态字段 |
| `sput v0, Lcom/Foo;->sField:I` | 写静态字段 |

## 异常处理

```smali
:try_start_0
    invoke-virtual {p0}, Lcom/Foo;-> risky()V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    return-void

    :catch_0
    move-exception v0
    invoke-virtual {v0}, Ljava/lang/Exception;->printStackTrace()V
    return-void
```

## 阅读策略：定位业务逻辑

```mermaid
flowchart LR
    SMALI["拿到 smali 文件"] --> C["先看 .class/.super<br/>确认是哪个类"]
    C --> M["找业务方法名<br/>(.method 后的名)"]
    M --> R["看 .registers + 参数<br/>了解签名"]
    R --> I["逐条读指令<br/>(invoke/const/if)"]
    I --> F["对照 API 监控日志<br/>确认运行时是否触发"]
```

::: tip 配合 jadx
smali 看字节码细节，jadx 看 Java 伪代码更直观。脱壳后建议**两个都开**：jadx 快速理解逻辑，smali 确认具体指令。
:::

## 📎 相关

- 脱壳拿到 dex → [端到端脱壳实战走查](../features/unpacking-walkthrough)
- 反汇编原理 → [Adaptors 包](../internals/baksmali/adaptors-overview)
- 完整指令集 → [Dalvik bytecode](https://source.android.com/devices/tech/dalvik/dalvik-bytecode)

## 小结

| 要点 | 说明 |
|------|------|
| 类型描述符 | V/Z/B/S/C/I/J/F/D + L对象; + [数组 |
| 寄存器 | v 局部 + p0=this/p1+参数 |
| 调用 | invoke-virtual/direct/static/super/interface |
| 阅读 | 先类声明→方法名→签名→逐指令 |
```

- [ ] **Step 2: 在 config.mts reference 附录组加条目**

文件: `website/.vitepress/config.mts`（reference sidebar 附录组，在"日志格式规约"后追加）

```typescript
// 在 { text: '日志格式规约', link: '/reference/log-format' } 之后追加：
            { text: '日志格式规约', link: '/reference/log-format' },
            { text: 'smali 语法速查', link: '/reference/smali-syntax-cheatsheet' }
```

- [ ] **Step 3: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 4: 提交**

Run: `git add website/reference/smali-syntax-cheatsheet.md website/.vitepress/config.mts && git commit -m "docs(reference): add smali syntax cheatsheet for reading disassembled output"`

---

### Task 4: 多 DEX 脱壳策略

**Depends on:** None
**Files:**
- Create: `website/guide/multi-dex-strategy.md`
- Modify: `website/.vitepress/config.mts`（guide 进阶组加条目）

- [ ] **Step 1: 创建 multi-dex-strategy.md — 加固 App 多 DEX 逐个脱壳策略**

```markdown
---
title: 多 DEX 脱壳策略
---

# 🧩 多 DEX 脱壳策略

加固 App 常把业务拆成多个 DEX，运行时按需解密加载。`dump_dexinfo` 一次能列出多个，但 `backsmali`/`dump_dexfile` 一次只脱一个。本篇讲怎么系统地把多个 DEX 全部脱出来、不遗漏、不覆盖。

## 多 DEX 的来源

```mermaid
flowchart TD
    APK["APK 内 classes.dex<br/>(壳代码)"] -->|"App 启动"| SHELL["壳运行<br/>解密隐藏 DEX"]
    SHELL --> H1["hidden1.dex → 内存"]
    SHELL --> H2["hidden2.dex → 内存"]
    SHELL --> H3["hidden3.dex → 内存"]
    H1 & H2 & H3 -->|"dump_dexinfo<br/>列出全部"| LIST["mCookie 清单"]
    LIST -->|"逐个 backsmali<br/>每次只脱一个"| OUT1["dexfile-1.dex"] & OUT2["dexfile-2.dex"] & OUT3["dexfile-3.dex"]
```

关键限制：
- `backsmali` 每次覆盖同一个 `dexfile.dex` → 脱一个必须立刻改名
- DEX 可能**延迟加载**（进更深界面才加载）→ 一次 dump_dexinfo 不一定全

## 策略一：快照式——一次列全，逐个脱

适合 DEX 在启动时就全部加载的情况。

```bash
PKG=com.example.protected
PID=$(adb shell pidof $PKG)

# 1. 一次列全
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd '{"action":"dump_dexinfo"}'
adb shell logcat -d -s zjdroid-shell-$PKG | grep "filepath" > /tmp/dexlist.txt
cat /tmp/dexlist.txt
```

输出形如：
```
filepath:/data/app/.../base.apk mCookie:87654321
filepath:/data/data/.../hidden1.dex mCookie:87654322
filepath:/data/data/.../hidden2.dex mCookie:87654323
```

```bash
# 2. 逐个脱（跳过 base.apk 壳代码）
i=1
while read line; do
  path=$(echo "$line" | sed 's/.*filepath://;s/ mCookie.*//')
  case "$path" in *base.apk) continue ;; esac   # 跳过壳
  adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
    --es cmd "{\"action\":\"backsmali\",\"dexpath\":\"$path\"}"
  sleep 15   # 等 backsmali 跑完（看 logcat save to）
  adb shell su -c "cp /data/data/$PKG/files/dexfile.dex /sdcard/dexfile-$i.dex"
  adb pull /sdcard/dexfile-$i.dex ./
  i=$((i+1))
done < /tmp/dexlist.txt
```

## 策略二：渐进式——边操作边 dump

DEX 延迟加载时（进某功能才解密），需要在每个关键时机 dump_dexinfo：

```mermaid
flowchart TD
    A["启动 App"] --> D1["dump_dexinfo #1<br/>拿到初始 DEX"]
    D1 --> B["进入登录页"]
    B --> D2["dump_dexinfo #2<br/>可能多出登录 DEX"]
    D2 --> C["进入主功能"]
    C --> D3["dump_dexinfo #3<br/>可能多出业务 DEX"]
    D3 --> END["对比三次清单<br/>取并集"]
```

```bash
# 每次操作后 dump，记录新出现的 mCookie
for stage in "启动" "登录" "主功能"; do
  adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
    --es cmd '{"action":"dump_dexinfo"}'
  adb shell logcat -d -s zjdroid-shell-$PKG | grep "mCookie" > "/tmp/dex-$stage.txt"
  # 手动操作 App 到下一阶段
done

# 取并集去重
cat /tmp/dex-*.txt | sort -u
```

## 策略三：大 DEX 用 dump_dexfile 省 OOM

某些 DEX 太大，backsmali 跑反汇编会 OOM 崩 App。改用 `dump_dexfile`（只 memcpy 不反汇编）：

```bash
# 大 DEX：快取 odex，回 PC 反编译
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd "{\"action\":\"dump_dexfile\",\"dexpath\":\"$path\"}"
adb shell su -c "cp /data/data/$PKG/files/dexdump.odex /sdcard/"
adb pull /sdcard/dexdump.odex ./big.odex

# PC 上用 baksmali deodex 后再读
baksmali deodex big.odex -o smali_out/
```

详见 [DEX 内存 Dump](../features/dex-dump)。

## 避免覆盖的命名规范

| 脱法 | 产物名 | 建议 |
|------|--------|------|
| backsmali | `dexfile.dex`（覆盖） | pull 后立即改名 `dex-{序号}.dex` |
| dump_dexfile | `dexdump.odex`（覆盖） | pull 后立即改名 `odex-{序号}.odex` |

## 定位业务 DEX 的技巧

多个 DEX 不知哪个是业务逻辑。用 `dump_class` 看类名：

```bash
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd "{\"action\":\"dump_class\",\"dexpath\":\"$path\"}"
```

| 类名特征 | 判定 |
|---------|------|
| `Lcom/example/LoginActivity;` 业务类 | ✅ 优先脱 |
| `La/a/b/c;` 混淆短名 | 可能是混淆业务，结合脱后看 |
| 壳 SDK 包名 | ❌ 跳过 |

## 📎 相关

- 基础脱壳流程 → [端到端脱壳实战走查](../features/unpacking-walkthrough)
- dump_class 用法 → [类信息枚举](../features/dump-class)
- dump_dexfile vs backsmali → [DEX 内存 Dump](../features/dex-dump)
- 日志行规约 → [日志格式规约](../reference/log-format)

## 小结

| 场景 | 策略 |
|------|------|
| DEX 启动时全加载 | 快照式：一次列全逐个脱 |
| DEX 延迟加载 | 渐进式：每阶段 dump 取并集 |
| 单个 DEX 太大 | dump_dexfile 省 OOM |
| 防覆盖 | pull 后立即改名加序号 |
```

- [ ] **Step 2: 在 config.mts guide 进阶组加条目**

文件: `website/.vitepress/config.mts`（guide sidebar 进阶组，在"工作流程总览"后追加）

```typescript
// 在 { text: '工作流程总览', link: '/guide/workflow' } 之后追加：
            { text: '工作流程总览', link: '/guide/workflow' },
            { text: '多 DEX 脱壳策略', link: '/guide/multi-dex-strategy' }
```

- [ ] **Step 3: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 4: 提交**

Run: `git add website/guide/multi-dex-strategy.md website/.vitepress/config.mts && git commit -m "docs(guide): add multi-DEX unpacking strategy with snapshot/progressive/OOM approaches"`

---

### Task 5: 端到端恶意 App 分析案例

**Depends on:** Task 3（引用 smali 速查）、Task 4（引用多 DEX 策略）
**Files:**
- Create: `website/guide/malware-analysis-walkthrough.md`
- Modify: `website/.vitepress/config.mts`（guide 进阶组加条目）
- Modify: `website/features/api-monitor-case-study.md`（加案例衔接）

- [ ] **Step 1: 创建 malware-analysis-walkthrough.md — 端到端恶意 App 分析全流程案例**

```markdown
---
title: 端到端恶意 App 分析案例
---

# 🕵️ 端到端恶意 App 分析案例

前面各篇讲了单点能力：脱壳、API 监控、hprof 分析。本篇把它们**串成一条完整的恶意 App 分析流水线**——从拿到一个可疑 APK，到产出一份可交付的行为分析报告。

## 分析流水线全景

```mermaid
flowchart TD
    APK["可疑 APK<br/>com.evil.sms"] --> STATIC["① 静态初查<br/>(看 manifest/权限)"]
    STATIC --> DUMP["② 脱壳<br/>(dump_dexinfo→backsmali)"]
    DUMP --> CODE["③ 读真实代码<br/>(jadx+smali)"]
    CODE --> RUN["④ 运行时监控<br/>(api-monitor)"]
    RUN --> HEAP["⑤ 堆取证<br/>(dump_heap→MAT)"]
    HEAP --> CROSS["⑥ 交叉印证<br/>(代码×行为×堆)"]
    CROSS --> REPORT["⑦ 行为分析报告"]
```

## ① 静态初查

脱壳前先看 App 声明了什么权限——这是恶意行为的"意图清单"：

```bash
# 反编译 manifest
aapt dump permissions com.evil.sms.apk
```

| 权限 | 风险信号 |
|------|---------|
| `SEND_SMS` | 可能偷发扣费短信 |
| `READ_CONTACTS` / `READ_PHONE_STATE` | 偷读通讯录/手机号 |
| `CAMERA` / `RECORD_AUDIO` | 可能偷拍/录音 |
| `INSTALL_PACKAGES` | 可能静默安装后门 |
| `INTERNET` | 上报数据 |

::: tip 权限是信号不是证据
有 `SEND_SMS` 不代表一定偷发——正常短信 App 也有。需运行时监控确认"实际发了没有"。
:::

## ② 脱壳拿到真实代码

```bash
PKG=com.evil.sms
PID=$(adb shell pidof $PKG)

# 列 DEX
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd '{"action":"dump_dexinfo"}'

# 定位业务 DEX 后脱壳
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd '{"action":"dump_class","dexpath":"/data/data/.../hidden.dex"}'
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd '{"action":"backsmali","dexpath":"/data/data/.../hidden.dex"}'
adb shell su -c "cp /data/data/$PKG/files/dexfile.dex /sdcard/"
adb pull /sdcard/dexfile.dex ./
jadx-gui dexfile.dex
```

多 DEX 时按 [多 DEX 脱壳策略](./multi-dex-strategy) 逐个脱。

## ③ 读真实代码

jadx 看 Java 伪代码快速定位，smali 看具体指令确认。读懂 smali 见 [smali 语法速查](../reference/smali-syntax-cheatsheet)。

关注点：
- `SmsManager.sendTextMessage` 的调用点——发给谁、内容怎么构造
- `HttpURLConnection`/`HttpClient` 的请求——上报 URL 和数据
- `Runtime.exec` / `ProcessBuilder`——是否执行 `su` 提权
- 反射调用——是否动态加载隐藏代码

## ④ 运行时 API 监控

代码静态看只是"可能"，运行时监控看"实际"：

```bash
adb shell logcat -s zjdroid-apimonitor-$PKG
```

正常操作 App 各功能，观察日志。典型恶意行为日志见 [API 监控实战画像](../features/api-monitor-case-study)：

```
Invoke android.telephony.SmsManager->sendTextMessage
SMS DestNumber:1066xxxx
SMS Content:YZ 8765
Invoke java.lang.Runtime->exec
Command0 = /system/bin/su
```

## ⑤ 堆取证

运行时监控发现可疑对象（如解密后的 key），dump 堆抓现场：

```bash
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd '{"action":"dump_heap"}'
adb shell su -c "cp /data/data/$PKG/files/$PID.hprof /sdcard/"
adb pull /sdcard/$PID.hprof ./
hprof-conv $PID.hprof standard.hprof
```

MAT 用 OQL 挖残留明文，详见 [hprof 实操分析](../features/heap-dump-analysis)：

```sql
SELECT s, toString(s) FROM byte[] s WHERE s.length > 32
```

## ⑥ 交叉印证

三个视角互相印证，形成铁证：

```mermaid
flowchart TD
    CODE["代码视角<br/>jadx 看到 sendTextMessage 调用"] -.->|"运行时确实触发?"| BEH["行为视角<br/>api-monitor 日志"]
    BEH -.->|"数据在堆里?"| HEAP["堆视角<br/>hprof 里的明文"]
    HEAP -.->|"来源是哪个类?"| CODE
```

| 链路 | 代码证据 | 行为证据 | 堆证据 |
|------|---------|---------|--------|
| 偷发短信 | jadx 见 sendTextMessage | logcat 见 SMS DestNumber | — |
| 联网上报 | jadx 见 HttpClient.execute | logcat 见 POST Content | hprof 见上报数据对象 |
| 解密密钥 | jadx 见解密方法 | — | hprof OQL 见明文 key |

## ⑦ 行为分析报告

把交叉印证结果整理成报告：

| 行为 | 代码位置 | 运行时证据 | 风险等级 |
|------|---------|-----------|---------|
| 偷发扣费短信 | com.evil.sms.PayService.sendSms | SMS DestNumber:1066xxxx | 极高 |
| 联网上报隐私 | com.evil.sms.Report.report | POST 含 imei/phone/loc | 高 |
| 探测 root | com.evil.sms.Root.check | Runtime.exec su | 高 |
| 静默安装 | com.evil.sms.Installer.install | installPackage plugin.apk | 极高 |

这份报告**全部来自 ZjDroid 的脱壳+监控+堆 dump 三件套**，无需其他工具。

## 📎 相关

- 脱壳 → [端到端脱壳实战走查](../features/unpacking-walkthrough)
- 多 DEX → [多 DEX 脱壳策略](./multi-dex-strategy)
- 读 smali → [smali 语法速查](../reference/smali-syntax-cheatsheet)
- API 监控 → [API 监控实战画像](../features/api-monitor-case-study)
- 堆取证 → [hprof 实操分析](../features/heap-dump-analysis)

## 小结

| 步骤 | 能力 | 产出 |
|------|------|------|
| 静态初查 | aapt | 权限风险清单 |
| 脱壳 | backsmali | 真实 dex |
| 读代码 | jadx+smali | 业务逻辑理解 |
| 运行时监控 | api-monitor | 行为证据 |
| 堆取证 | dump_heap+MAT | 数据物证 |
| 交叉印证 | — | 三视角铁证 |
| 报告 | — | 可交付分析报告 |
```

- [ ] **Step 2: 在 config.mts guide 进阶组加条目**

文件: `website/.vitepress/config.mts`（guide sidebar 进阶组，在"多 DEX 脱壳策略"后追加）

```typescript
// 在 { text: '多 DEX 脱壳策略', link: '/guide/multi-dex-strategy' } 之后追加：
            { text: '多 DEX 脱壳策略', link: '/guide/multi-dex-strategy' },
            { text: '恶意 App 分析案例', link: '/guide/malware-analysis-walkthrough' }
```

- [ ] **Step 3: 在 api-monitor-case-study.md 加案例衔接段**

文件: `website/features/api-monitor-case-study.md`（文末"小结"前插入）

```markdown
## 🕵️ 拓展：完整的恶意 App 分析

本篇只讲 API 监控一个视角。要把它和**脱壳、hprof 堆取证**串成完整的恶意 App 分析流水线（代码视角×行为视角×堆视角交叉印证），见专门篇：

→ [端到端恶意 App 分析案例](../guide/malware-analysis-walkthrough)
```

- [ ] **Step 4: 验证 build + 全站无死链**

Run: `cd website && rm -rf .vitepress/cache && npx vitepress build 2>&1 | grep -E "dead link\(s\)|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"
  - Output does NOT contain: "401 dead link" or "Build failed"

- [ ] **Step 5: 提交**

Run: `git add website/guide/malware-analysis-walkthrough.md website/.vitepress/config.mts website/features/api-monitor-case-study.md && git commit -m "docs(guide): add end-to-end malware analysis walkthrough cross-linking unpack/monitor/heap"`

---

## 执行说明

5 个 Task：Task1/Task2 弱依赖（同属 baksmali 总览），Task3/Task4 独立，Task5 依赖 Task3+4。建议按 1→2→3→4→5 顺序执行，每 Task 后 build 验证。Task1/2 改 index.md 和 MethodDefinition.md，Task3/4/5 改 config.mts——串行避免 config.mts 写冲突。
