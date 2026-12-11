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
