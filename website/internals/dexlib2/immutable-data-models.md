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
        this.registerA = Preconditions.checkByteRegister(registerA);
        this.reference = ImmutableReferenceFactory.of(opcode.referenceType, reference);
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
<!-- 上述构造函数已含寄存器范围校验（Preconditions.checkByteRegister）与引用类型分派（ImmutableReferenceFactory.of 按 opcode.referenceType），与源码一致 -->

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
