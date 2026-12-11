---
title: MethodItem 体系：方法体指令排版
order: 5
---

# 📐 MethodItem 体系：方法体指令排版

baksmali 反汇编一个方法时，不是逐条指令原样输出——它把方法体拆成一系列 **MethodItem**，每个 MethodItem 代表 smali 文本中的一行（指令、标签、.catch、寄存器信息、注释、空行等），然后按 `getSortOrder()` 排序后逐个写出。这保证了 smali 输出的可读性：标签在前、指令在中、异常处理在后。

## 🎯 核心机制：sortOrder 排序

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

## 📊 sortOrder 分层表

22 个 MethodItem 子类按 sortOrder 值分层：

| 层 | 代表类 | sortOrder | 含义 |
|----|--------|-----------|------|
| 标签 | `LabelMethodItem` | 0 | `:cond_0` 等跳转标签，最前 |
| 调试 | `StartLocalMethodItem` `LineNumberMethodItem` 等（`Debug/` 子包） | 负值/小值 | `.local`/`.line` 调试信息 |
| 前寄存器信息 | `PreInstructionRegisterInfoMethodItem` | 99.9 | 指令前的寄存器状态注释 |
| 指令本体 | `InstructionMethodItem` | 100 | 实际的 smali 指令 |
| 后寄存器信息 | `PostInstructionRegisterInfoMethodItem` | 100.1 | 指令后的寄存器状态注释 |
| 结束标签 | `EndTryLabelMethodItem` | 101 | `.end try` 标签 |
| 异常处理 | `CatchMethodItem` | 102 | `.catch` 指令 |
| 空白 | `BlankMethodItem` | `Integer.MAX_VALUE` | 空行分隔，最后 |

::: tip 为什么用 double 不用 int
寄存器信息项要在指令**前后**紧贴输出，用 99.9 / 100.1 这种小数能保证它夹在指令（100）两侧而不需要额外排序逻辑。int 做不到这种"贴身"效果。
:::

## 📝 同一地址的输出样例

假设地址 0x04 处有一条 `if-eqz` 指令带异常处理，排序后输出：

```smali
:try_start_0            # LabelMethodItem, sortOrder=0
if-eqz v0, :cond_0      # InstructionMethodItem, sortOrder=100
    # v0=0              # PreInstructionRegisterInfoMethodItem, 99.9 (在前)
:try_end_0              # EndTryLabelMethodItem, sortOrder=101
.catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0   # CatchMethodItem, 102
```

## 🌳 MethodItem 体系全景

22 个子类分布在三个位置：顶层（10 个）、`Debug/` 子包（7 个，继承 `DebugMethodItem`）、`Format/` 子包（5 个，继承 `InstructionMethodItem`）。

```mermaid
flowchart TD
    BASE["MethodItem 抽象基类<br/>getCodeAddress/getSortOrder/writeTo"]
    BASE --> LBL["标签层<br/>LabelMethodItem=0<br/>EndTryLabelMethodItem=101"]
    BASE --> DBG["调试层 DebugMethodItem + 7 子类<br/>StartLocal/EndLocal/LineNumber<br/>BeginEpilogue/EndPrologue/RestartLocal<br/>sortOrder=负值/小值"]
    BASE --> REG["寄存器信息层<br/>PreInstrRegInfo=99.9<br/>PostInstrRegInfo=100.1"]
    BASE --> INS["指令层 InstructionMethodItem=100<br/>+ Format 子类(ArrayData/PackedSwitch/<br/>SparseSwitch/UnresolvedOdex)"]
    BASE --> TRY["异常处理层<br/>CatchMethodItem=102"]
    BASE --> CMT["注释/空白层<br/>CommentMethodItem(变量sortOrder)<br/>CommentedOutMethodItem<br/>SyntheticAccessCommentMethodItem<br/>BlankMethodItem=MAX_VALUE"]
```

## 🔧 指令层的 Format 子包

`Adaptors/Format/` 下的子类处理特殊指令格式：

| 类 | 处理 | 特殊输出 |
|----|------|---------|
| `InstructionMethodItem` | 普通指令 | 标准 smali |
| `PackedSwitchMethodItem` | packed-switch | `.packed-switch` 表 |
| `SparseSwitchMethodItem` | sparse-switch | `.sparse-switch` 表 |
| `ArrayDataMethodItem` | fill-array-data | `.array-data` 块 |
| `UnresolvedOdexInstructionMethodItem` | 未解析 odex 指令 | 注释标记 |
| `InstructionMethodItemFactory` | 工厂 | 按指令 format 分派到具体类 |

## 💬 注释类

| 类 | 输出 | sortOrder | 触发 |
|----|------|-----------|------|
| `CommentMethodItem` | `# 注释` | 构造时传入 | 分析时主动插入的说明 |
| `CommentedOutMethodItem` | 被注释掉的指令 | — | 死代码/未解析指令 |
| `SyntheticAccessCommentMethodItem` | 合成访问注释 | 99.8（紧贴指令前） | 编译器生成的 synthetic 方法 |

## 🔗 与 MethodDefinition 的关系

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

## 📌 小结

| 要点 | 说明 |
|------|------|
| 核心 | MethodItem 按 codeAddress + sortOrder 排序后写出 |
| sortOrder | double 值分层：标签0/调试负/寄存器99.9,100.1/指令100/异常101,102/空白MAX |
| 子类数 | 22 个，分布在顶层(10)/Debug(7)/Format(5) |
| 设计巧思 | double 让寄存器信息贴身夹住指令 |
