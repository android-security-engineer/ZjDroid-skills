---
title: dexlib2 指令格式系统
order: 10
---

# 🧱 dexlib2 指令格式系统

Dalvik 字节码每条指令有固定的**格式**（format）——决定指令占几字节、有几个寄存器操作数、带不带立即数/引用。dexlib2 用 `iface/instruction/` 下 20 个接口描述指令的能力面，用 `iface/instruction/formats/` 下 35 个类描述具体格式。

## 🎯 两层抽象：接口 vs 格式

```mermaid
flowchart TD
    INSTR["Instruction<br/>(根接口)"]
    INSTR --> IFACE["能力接口层（20 个）<br/>OneRegisterInstruction<br/>OffsetInstruction<br/>ReferenceInstruction ..."]
    INSTR --> FMT["格式类层（35 个）<br/>formats/Instruction10t<br/>Instruction11x<br/>Instruction21c ..."]
    IFACE -.->|"格式类实现<br/>对应能力接口"| FMT
```

- **能力接口**（`iface/instruction/`）：描述"这条指令能做什么"——有没有寄存器、是不是跳转、带不带引用
- **格式类**（`iface/instruction/formats/`）：描述"这条指令长什么样"——几字节、几个寄存器槽位

## 📐 格式命名规则

35 个格式类名形如 `InstructionXYz`，命名是 Dalvik 指令格式编号的直译：

| 命名片段 | 含义 | 示例 |
|---------|------|------|
| 前两位数字 | 指令格式编号 | `10t`=格式10t、`21c`=格式21c |
| `t` | 带跳转目标（offset） | Instruction10t（goto） |
| `x` | 无操作数 | Instruction10x（return-void） |
| `n`/`s`/`i`/`l` | 立即数类型（narrow/short/int/long） | Instruction11n、Instruction21s、Instruction31i、Instruction51l |
| `c` | 带引用（类型/方法/字段/字符串） | Instruction21c、Instruction22c |
| `h` | hat 字面量（高 16 位） | Instruction21ih、Instruction21lh |

## 📊 常见格式速查

| 格式类 | 字节 | 寄存器数 | 典型指令 | 用途 |
|--------|------|---------|---------|------|
| Instruction10t | 2 | 0+跳转 | `goto` | 无条件跳转 |
| Instruction10x | 2 | 0 | `return-void` | 无操作数 |
| Instruction11x | 2 | 1 | `move-result`、`return` | 单寄存器 |
| Instruction11n | 2 | 1+立即数 | `const/4` | 寄存器+小立即数 |
| Instruction12x | 2 | 2 | `move` | 双寄存器 |
| Instruction21c | 4 | 1+引用 | `const-string`、`new-instance` | 寄存器+引用 |
| Instruction21s | 4 | 1+立即数 | `const/16` | 寄存器+short |
| Instruction21t | 4 | 1+跳转 | `if-eqz` | 寄存器+条件跳转 |
| Instruction22c | 4 | 2+引用 | `iget`/`iput` | 双寄存器+引用 |
| Instruction31i | 6 | 1+立即数 | `const` | 寄存器+int |
| Instruction35c | 6 | 5+引用 | `invoke-virtual` | 5 寄存器+引用 |
| Instruction3rc | 6 | 范围+引用 | `invoke-virtual/range` | 寄存器范围+引用 |
| Instruction51l | 8 | 1+立即数 | `const-wide` | 寄存器+long |

## 🔌 20 个能力接口

格式类通过实现这些接口暴露能力。按能力分组（不含 `Instruction` 根接口和 `SwitchElement` 数据结构，故 20 个能力接口）：

| 能力组 | 接口 | 提供方法 |
|--------|------|---------|
| 寄存器 | `OneRegisterInstruction` `TwoRegisterInstruction` `ThreeRegisterInstruction` `FiveRegisterInstruction` `VariableRegisterInstruction` `RegisterRangeInstruction` | `getRegisterA/B/C/D/E()` 等 |
| 跳转 | `OffsetInstruction` `SwitchPayload` | `getCodeOffset()`、跳转表元素 |
| 引用 | `ReferenceInstruction` | `getReference()` |
| 立即数 | `NarrowLiteralInstruction` `WideLiteralInstruction` `NarrowHatLiteralInstruction` `LongHatLiteralInstruction`（父接口 `HatLiteralInstruction` 定义 `getHatLiteral()`） | `getNarrowLiteral()` 等 |
| 字段偏移 | `FieldOffsetInstruction` | `getFieldOffset()` |
| 方法索引 | `InlineIndexInstruction` `VtableIndexInstruction` | inline/vtable 索引 |
| 验证错误 | `VerificationErrorInstruction` | `getVerificationError()` |
| Payload | `PayloadInstruction` | `getPayload()` |

## 🌳 Instruction 继承层级

```mermaid
flowchart TD
    BASE["Instruction<br/>(根接口)"]
    BASE --> FMT["formats/InstructionXX<br/>(35 个具体格式)"]
    FMT --> IMUT["immutable/instruction/<br/>ImmutableInstructionXX<br/>(不可变实现)"]
    FMT --> DEXB["dexbacked/instruction/<br/>DexBackedInstructionXX<br/>(按偏移读取实现)"]
    FMT --> BLD["builder/instruction/<br/>BuilderInstructionXX<br/>(可变构建实现)"]
```

同一个格式（如 21c）有三种实现：immutable（写 DEX 用）、dexbacked（读 DEX 用，按偏移现读）、builder（构建中用）。三模型详见 [immutable 数据模型](./immutable-data-models) 和 [dexbacked 数据模型](./dexbacked-data-models)。

## 🔧 特殊格式

| 类 | 特殊性 |
|----|--------|
| `ArrayPayload` | `.array-data` 块，存原始字节数组 |
| `PackedSwitchPayload` | `.packed-switch` 表，等间距跳转 |
| `SparseSwitchPayload` | `.sparse-switch` 表，稀疏跳转 |
| `UnknownInstruction` | 未知格式，保留原始字节 |

这些不是常规指令，而是指令流里的数据块（switch/array 的实际数据）。

## 📎 相关

- dexlib2 总览 → [dexlib2 概览](./)
- immutable 指令 → [immutable 数据模型](./immutable-data-models)
- dexbacked 指令 → [dexbacked 数据模型](./dexbacked-data-models)
- smali 汇编如何产出指令对象 → [smali 汇编器流程](../smali/assembler-pipeline)
- 已有指令格式文档 → [指令格式](./instruction/InstructionFormats)、[Opcode](./instruction/Opcode)

## 📌 小结

| 要点 | 说明 |
|------|------|
| 两层 | 20 能力接口 + 35 格式类 |
| 命名 | InstructionXYz = 格式编号直译 |
| 三实现 | immutable/dexbacked/builder 同格式三种实现 |
| 特殊 | Array/PackedSwitch/SparseSwitch 是数据块 |
