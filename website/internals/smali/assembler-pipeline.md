---
title: smali 汇编器端到端流程
order: 1
---

# 🔄 smali 汇编器端到端流程

[smali](./) 把 smali 文本汇编成 DEX。本篇拆解从"读 .smali 文件"到"写出 DEX"的完整流水线——四阶段：词法 → 语法 → 树遍历 → 构建。入口是 [`main.assembleSmaliFile`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/org/jf/smali/main.java)。

## 🎯 流水线全景

```mermaid
flowchart LR
    FILE[".smali 文本"] --> LEX["① smaliFlexLexer<br/>词法分析"]
    LEX --> TOK["CommonTokenStream<br/>Token 流"]
    TOK --> PAR["② smaliParser<br/>语法分析"]
    PAR --> AST["AST<br/>(CommonTree)"]
    AST --> WALK["③ smaliTreeWalker<br/>树遍历"]
    WALK --> DEXOBJ["dexlib2 对象<br/>(ClassDef/Method/Instruction)"]
    DEXOBJ --> BUILD["④ DexBuilder<br/>写入 DEX"]
    BUILD --> DEX[".dex 文件"]
```

四阶段都由 ANTLR 工具链驱动——smaliFlexLexer（JFlex 生成）、smaliParser / smaliTreeWalker（ANTLR 生成）。

## 📖 阶段一：词法分析（smaliFlexLexer）

[`smaliFlexLexer`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/org/jf/smali/smaliFlexLexer.java) 实现 `TokenSource` + `LexerErrorInterface`，逐字符把 smali 文本切成 Token：

```java
public class smaliFlexLexer implements TokenSource, LexerErrorInterface {
    // 把 .smali 文本流切成 Token：指令名、寄存器、类型描述符、字符串字面量等
}
```

assembleSmaliFile 里这样启动词法：

```java
lexer = new smaliFlexLexer(reader);           // reader 包装 .smali 文件
tokens = new CommonTokenStream((TokenSource)lexer);  // 汇成 Token 流
```

Token 类型由 `smaliParser.tokenNames` 定义（如 `INSTRUCTION`、`REGISTER`、`TYPE_DESC`、`STRING`）。`--print-tokens` 选项可打印每个 Token 调试。

## 📖 阶段二：语法分析（smaliParser）

[`smaliParser`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/org/jf/smali/smaliParser.java) 继承 ANTLR 的 `Parser`，按 smali 语法规则把 Token 流组装成 AST：

```java
public class smaliParser extends Parser {
    public smali_file_return smali_file() throws ... {
        // 入口规则：解析整个 smali 文件 → 产出 AST
    }
}
```

```java
smaliParser parser = new smaliParser(tokens);
parser.setAllowOdex(allowOdex);
parser.setApiLevel(apiLevel);
smaliParser.smali_file_return result = parser.smali_file();

// 语法错误检查
if (parser.getNumberOfSyntaxErrors() > 0 || lexer.getNumberOfSyntaxErrors() > 0) {
    return false;  // 有错误中止
}

CommonTree t = result.getTree();  // 拿到 AST
```

关键设置：
- `setAllowOdex`：是否允许 odex 指令（运行时优化指令）
- `setApiLevel`：目标 Android API 级别（决定可用指令集）
- 语法错误超过 0 即中止，不进入树遍历

## 📖 阶段三：树遍历（smaliTreeWalker）

[`smaliTreeWalker`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/org/jf/smali/smaliTreeWalker.java) 继承 ANTLR 的 `TreeParser`，遍历 AST，**产出 dexlib2 对象**：

```java
public class smaliTreeWalker extends TreeParser {
    public void setDexBuilder(DexBuilder dexBuilder) { ... }  // 注入 DexBuilder
    // 遍历 class_spec / method_spec / instruction 等规则
    // 每条指令 → 对应的 ImmutableInstruction 对象
}
```

```java
CommonTreeNodeStream treeStream = new CommonTreeNodeStream(t);
treeStream.setTokenStream(tokens);

smaliTreeWalker dexGen = new smaliTreeWalker(treeStream);
dexGen.setVerboseErrors(verboseErrors);
dexGen.setDexBuilder(dexBuilder);   // 把 DexBuilder 传进去
dexGen.smali_file();                // 遍历 AST，边遍历边往 DexBuilder 塞类/方法/指令
```

这一步是**文本到对象的转换核心**：AST 里的每条 smali 指令（如 `invoke-virtual`）被映射成 dexlib2 的 `ImmutableInstruction35c` 等对象。指令对象的格式体系详见 [dexlib2 指令格式系统](../dexlib2/instruction-formats-system)。

## 📖 阶段四：DexBuilder 写入

TreeWalker 把类/方法/指令塞进 [`DexBuilder`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/org/jf/dexlib2/writer/builder/DexBuilder.java)（dexlib2 的 mutable 构建器）。main 收集所有 .smali 文件后调 DexBuilder 写出最终 DEX。

ZjDroid 的特殊用法：不写文件而是**内存重组**——[`MemoryBackSmali`](/source/smali/MemoryBackSmali) 走 baksmali 反向流程（内存 DEX → smali → 重组 dex），smali 汇编器在此用于"修改后重打包"。

## 🔧 错误处理三件套

| 类 | 处理什么 | 触发时机 |
|----|---------|---------|
| `LexerErrorInterface` | 词法错误接口 | Lexer 遇到非法字符 |
| `SemanticException` | 语义错误（带 token 位置） | TreeWalker 发现语义冲突 |
| `OdexedInstructionException` | odex 指令在不允许时使用 | setAllowOdex(false) 却遇 odex 指令 |

```mermaid
flowchart TD
    LEX["smaliFlexLexer"] -->|"非法字符"| LEXERR["LexerErrorInterface"]
    PAR["smaliParser"] -->|"语法不符"| SYNERR["getNumberOfSyntaxErrors > 0"]
    WALK["smaliTreeWalker"] -->|"语义冲突"| SEMERR["SemanticException"]
    WALK -->|"误用 odex 指令"| ODEXERR["OdexedInstructionException"]
    LEXERR & SYNERR & SEMERR & ODEXERR --> ABORT["中止汇编<br/>return false"]
```

## 📎 相关

- smali 包总览 → [smali 汇编器概览](./)
- 词法分析器 → [smaliFlexLexer](./smaliFlexLexer)
- 语法分析器 → [smaliParser](./main)
- 树遍历器 → [smaliTreeWalker](./smaliTreeWalker)
- 指令对象体系 → [dexlib2 指令格式系统](../dexlib2/instruction-formats-system)
- 字面量解析 → [LiteralTools](./LiteralTools)

## 📌 小结

| 阶段 | 组件 | 输入 → 输出 |
|------|------|------------|
| 词法 | smaliFlexLexer | .smali 文本 → Token 流 |
| 语法 | smaliParser | Token 流 → AST |
| 树遍历 | smaliTreeWalker | AST → dexlib2 对象 |
| 构建 | DexBuilder | dexlib2 对象 → .dex 文件 |
