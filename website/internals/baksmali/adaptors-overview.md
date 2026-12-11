---
title: Adaptors 包：反汇编适配器架构
order: 2
---

# 🧩 Adaptors 包：反汇编适配器架构

`src/org/jf/baksmali/Adaptors/` 是 baksmali 反汇编的**输出适配层**——把 dexlib2 的数据模型对象（`DexBackedClassDef`/`Method`/`Instruction`）转换成可读的 smali 文本。顶层 17 个类，外加 `Debug/`、`Format/`、`EncodedValue/` 三个子包共 36 个类，按职责分五组。

## 🎯 架构定位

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

## 📦 五组类

| 组 | 代表类 | 职责 |
|----|--------|------|
| 定义类 | `ClassDefinition` `MethodDefinition` `FieldDefinition` | 把类/方法/字段转成 smali 的 `.class`/`.method`/`.field` 声明 |
| 排版类 | `MethodItem` 及 22 个子类（分布在顶层/`Debug/`/`Format/`） | 方法体内指令的排序与文本输出（详见 [MethodItem 体系](./method-item-system)） |
| 格式类 | `AnnotationFormatter` `ReferenceFormatter` `RegisterFormatter` | 注解、引用、寄存器的格式化 |
| 值渲染类 | `EncodedValue/` 子包（`EncodedValueAdaptor` 等 3 类） | 注解默认值、常量值的渲染 |
| 写出类 | `IndentingWriter`（基类）/ `CommentingIndentingWriter`（装饰器子类） | 缩进文本 writer |

## 🧱 定义类三件套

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

## 🎨 格式类

| 类 | 格式化什么 | 示例输出 |
|----|-----------|---------|
| `AnnotationFormatter` | 类/方法/字段注解 | `@Lcom/anno/Test;(value="x")` |
| `ReferenceFormatter` | 指令里的类型/方法/字段引用 | `Lcom/Foo;->bar()V` |
| `RegisterFormatter` | 寄存器名（v0/p0） | `v0`、`p0` |

## ✍️ CommentingIndentingWriter

Adaptors 所有 `writeTo` 方法接收的是基类 `IndentingWriter`（`org.jf.util.IndentingWriter`），自动按层级缩进输出。`CommentingIndentingWriter` 是它的子类，作为**装饰器**在 `ClassDefinition` 去重场景使用——遇到重复字段/方法时插入 `#` 开头的注释行（如 `# duplicate field ignored`）标注被跳过的项。

## 🔌 在 ZjDroid 中的角色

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

## 📌 小结

| 要点 | 说明 |
|------|------|
| 定位 | baksmali 反汇编的输出适配层 |
| 类数 | 顶层 17 + 子包 19 = 36 类，分定义/排版/格式/值渲染/写出五组 |
| 入口 | ClassDefinition.writeTo |
| 在 ZjDroid 中 | MemoryBackSmali 读 DEX → smali 的核心层 |
