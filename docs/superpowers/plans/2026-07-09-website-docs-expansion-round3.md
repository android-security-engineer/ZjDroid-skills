# ZjDroid 文档站扩充第三轮（汇编器流程 + 指令格式系统 + 实战查表）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: `superpowers:subagent-driven-development`
> Steps use checkbox (`- [ ]`) syntax.

**Goal:** 在 214 篇基础上再增 5 篇，从"实战篇+总览篇"转向"原理深挖篇+查表篇"：补 smali 汇编器端到端流程总览（Lexer→Parser→TreeWalker→DexBuilder）、dexlib2 指令格式体系总览（35 个 format 类 + 20 个指令接口）、guide 日志排查实战、加固方案对照表、功能选型对比表，形成互相引用的查表网络。

**Architecture:** 数据流：smali 文本 → smaliFlexLexer 词法 → CommonTokenStream → smaliParser 语法 → AST → smaliTreeWalker 树遍历 → DexBuilder（dexlib2）→ DEX 文件。指令格式体系：dexlib2/iface/instruction 下 20 个接口（OneRegisterInstruction/OffsetInstruction 等）+ formats/ 子包 35 个具体格式类（Instruction10t..Instruction51l + Payload）。这 5 篇互相引用：汇编器流程末尾引用指令格式系统（TreeWalker 产出指令对象）；功能选型表引用各 features 文档；加固对照表引用 guide/apkprotect。

**Tech Stack:** VitePress 1.6.4, vitepress-plugin-mermaid, base=/ZjDroid-skills/, cleanUrls:true, ignoreDeadLinks:true。smali 源码 src/org/jf/smali/，dexlib2 源码 src/org/jf/dexlib2/iface/instruction/，GitHub 仓库 github.com/android-security-engineer/ZjDroid-skills。

**Risks:**
- 5 篇中有 3 篇改 config.mts（guide/reference/features 各 1）→ 串行执行避免写冲突
- 指令格式 35 个类不能逐类讲 → 缓解：按编号规律（10t/11x/21c/31i/35c）分组讲命名含义
- 加固方案对照表属外部信息 → 缓解：聚焦 ZjDroid 对各方案的脱壳能力表现，不深入各壳内部原理

---

### Task 1: smali 汇编器端到端流程总览

**Depends on:** None
**Files:**
- Create: `website/internals/smali/assembler-pipeline.md`
- Modify: `website/internals/smali/index.md`（加链接）

- [ ] **Step 1: 创建 assembler-pipeline.md — 串联 Lexer/Parser/TreeWalker/DexBuilder 的汇编主流程**

```markdown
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

TreeWalker 把类/方法/指令塞进 [`DexBuilder`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/org/jf/dexlib2/builder/DexBuilder.java)（dexlib2 的 mutable 构建器）。main 收集所有 .smali 文件后调 DexBuilder 写出最终 DEX。

ZjDroid 的特殊用法：不写文件而是**内存重组**——[`MemoryBackSmali`](/source/smali/DexFileBuilder) 走 baksmali 反向流程（内存 DEX → smali → 重组 dex），smali 汇编器在此用于"修改后重打包"。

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
```

- [ ] **Step 2: 在 smali/index.md 加链接 — 接入汇编器流程总览**

文件: `website/internals/smali/index.md`（在现有相关链接列表末尾追加，先读确认位置）

```markdown
- [smali 汇编器端到端流程](./assembler-pipeline) — 词法→语法→树遍历→DexBuilder 四阶段流水线
```

- [ ] **Step 3: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 4: 提交**

Run: `git add website/internals/smali/assembler-pipeline.md website/internals/smali/index.md && git commit -m "docs(internals): add smali assembler end-to-end pipeline overview"`

---

### Task 2: dexlib2 指令格式系统总览

**Depends on:** None
**Files:**
- Create: `website/internals/dexlib2/instruction-formats-system.md`
- Modify: `website/internals/dexlib2/index.md`（加链接）

- [ ] **Step 1: 创建 instruction-formats-system.md — 总览 35 个 format 类 + 20 个指令接口**

```markdown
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

格式类通过实现这些接口暴露能力。按能力分组：

| 能力组 | 接口 | 提供方法 |
|--------|------|---------|
| 寄存器 | `OneRegisterInstruction` `TwoRegisterInstruction` `ThreeRegisterInstruction` `FiveRegisterInstruction` `VariableRegisterInstruction` `RegisterRangeInstruction` | `getRegisterA/B/C/D/E()` 等 |
| 跳转 | `OffsetInstruction` `SwitchPayload` | `getCodeOffset()`、跳转表元素 |
| 引用 | `ReferenceInstruction` | `getReference()` |
| 立即数 | `NarrowLiteralInstruction` `WideLiteralInstruction` `NarrowHatLiteralInstruction` `LongHatLiteralInstruction` | `getNarrowLiteral()` 等 |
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
```

- [ ] **Step 2: 在 dexlib2/index.md 加链接 — 接入指令格式系统**

文件: `website/internals/dexlib2/index.md`（在子包结构表或相关链接区追加，先读确认位置）

```markdown
- [dexlib2 指令格式系统](./instruction-formats-system) — 20 能力接口 + 35 格式类的指令格式体系
```

- [ ] **Step 3: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 4: 提交**

Run: `git add website/internals/dexlib2/instruction-formats-system.md website/internals/dexlib2/index.md && git commit -m "docs(internals): add dexlib2 instruction formats system overview"`

---

### Task 3: 日志排查实战

**Depends on:** None
**Files:**
- Create: `website/guide/log-troubleshooting.md`
- Modify: `website/.vitepress/config.mts`（guide 进阶组加条目）

- [ ] **Step 1: 创建 log-troubleshooting.md — 日志无输出/格式异常/广播失败的排查**

```markdown
---
title: 日志排查实战
---

# 🔍 日志排查实战

ZjDroid 靠 logcat 反馈结果。新手最常卡的点不是命令写错，而是**看不到日志**——模块没生效、tag 过滤错、缓冲区被刷掉。本篇按症状给排查路径。

## 🩺 症状速查表

| 症状 | 可能原因 | 见下节 |
|------|---------|--------|
| 广播发出后 logcat 完全无反应 | 模块未激活/目标进程不存在 | [症状一](#症状一广播无反应) |
| 看到 zjdroid-shell 但无 zjdroid-apimonitor | 监控未开启/目标方法未触发 | [症状二](#症状二只有-shell-没有-apimonitor) |
| 日志格式残缺、字段对不上 | 版本不匹配/日志被截断 | [症状三](#症状三日志格式异常) |
| 广播返回但命令没执行 | 参数 JSON 格式错/权限不足 | [症状四](#症状四广播成功但命令没执行) |

## 症状一：广播无反应

发广播后 logcat 一行 zjdroid 都没有。

```bash
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd '{"action":"dump_dexinfo"}'
adb shell logcat -d | grep zjdroid   # 期望有输出
```

排查树：

```mermaid
flowchart TD
    NOPE["无 zjdroid 日志"] --> Q1{"Xposed 模块<br/>是否激活?"}
    Q1 -->|"未激活"| X1["Xposed Installer 里<br/>勾选 ZjDroid 并重启"]
    Q1 -->|"已激活"| Q2{"目标进程<br/>是否存在?"}
    Q2 -->|"pidof 为空"| X2["先启动目标 App<br/>再发广播"]
    Q2 -->|"存在"| Q3{"目标进程是否<br/>被 Xposed 注入?"}
    Q3 -->|"未注入"| X3["检查 Xposed 适用范围<br/>(全局 or 指定包名)"]
    Q3 -->|"已注入"| Q4{"广播 action<br/>拼写正确?"}
    Q4 -->|"错"| X4["action 必须是<br/>com.zjdroid.invoke"]
    Q4 -->|"对"| X5["重启手机/重载模块"]
```

常见根因：
1. **模块没勾选**：Xposed Installer → 模块列表，确认 ZjDroid 勾选并 soft reboot
2. **目标进程没起来**：`adb shell pidof com.example.app` 必须返回 PID
3. **注入范围不对**：Xposed 设成"仅指定包名"却没加目标 App

## 症状二：只有 shell 没有 apimonitor

能看到 `zjdroid-shell-<包名>`（命令回执），但看不到 `zjdroid-apimonitor-<包名>`（API 监控）。

| 原因 | 排查 |
|------|------|
| API 监控未开启 | 发 `{"action":"api_monitor","apkname":"com.example.app"}` 开启 |
| 目标方法未触发 | 手动操作 App 走那条代码路径 |
| tag 拼错 | apimonitor 的 tag 是 `zjdroid-apimonitor-<包名>`，不是 `zjdroid-shell-` |

两个 tag 必须分开抓：

```bash
# 命令回执（dump/start/stop 等）
adb shell logcat -s zjdroid-shell-com.example.app

# API 调用监控
adb shell logcat -s zjdroid-apimonitor-com.example.app

# 两个都要看
adb shell logcat -s zjdroid-shell-com.example.app zjdroid-apimonitor-com.example.app
```

tag 命名规约详见 [日志格式规约](../reference/log-format)。

## 症状三：日志格式异常

日志行字段对不上文档（如 dump_dexinfo 输出里缺 mCookie）。

```mermaid
flowchart LR
    LOG["日志字段缺失"] --> V1{"ZjDroid 版本<br/>与文档是否对应?"}
    V1 -->|"版本旧"| UP["升级 ZjDroid.apk"]
    V1 -->|"版本对"| TRUNC{"日志是否<br/>被截断?"}
    TRUNC -->|"是"| BUF["logcat 缓冲区满<br/>用 -G 调大 ring buffer"]
    TRUNC -->|"否"| SRC["读源码核对<br/>该 action 实际输出字段"]
```

- logcat ring buffer 默认小，长输出易丢行：`adb shell logcat -G 16M` 调大
- 字段以源码 `Logger.log(...)` 为准，不是文档——文档可能滞后，详见 [日志格式规约](../reference/log-format)

## 症状四：广播成功但命令没执行

`am broadcast` 返回 `BroadcastQueue: ...` 看似成功，但目标进程没动作、没 zjdroid-shell 日志。

```bash
# 验证 JSON 是否合法（--es cmd 的值必须是合法 JSON）
echo '{"action":"dump_dexinfo"}' | python -m json.tool

# 验证 target PID 是否对（必须是指目标进程不是别的）
adb shell pidof com.example.app
```

常见根因：
- JSON 引号被 shell 吃掉：`--es cmd '{"action":"dump_dexinfo"}'` 必须用**单引号包外层**
- target PID 填错：`--ei target` 必须是目标 App 的 PID
- 权限不足：某些 action（如 backsmali 写文件）需要 root，确认 App 有写 `/data/data/<pkg>/files/` 权限（正常有）

## 🛠️ 通用排查工具箱

| 工具 | 命令 | 用途 |
|------|------|------|
| 看 Xposed 注入 | `adb shell logcat -d \| grep Xposed` | 确认目标进程被注入 |
| 看 ZjDroid 启动 | `adb shell logcat -d \| grep -i zjdroid` | 看模块加载日志 |
| 清缓冲区重来 | `adb shell logcat -c` | 清掉旧日志减少干扰 |
| 调大缓冲区 | `adb shell logcat -G 16M` | 防止长输出丢行 |
| 实时跟踪 | `adb shell logcat -s zjdroid-shell-com.example.app` | 实时看命令回执 |

## 📎 相关

- 日志格式规约 → [日志格式规约](../reference/log-format)
- 命令协议 → [指令协议](../reference/protocol)
- 环境准备 → [环境准备](./getting-started)
- 安装模块 → [安装与启用模块](./install)
- 常见问题 → [常见问题与排错](./faq)

## 📌 小结

| 症状 | 首选排查 |
|------|---------|
| 广播无反应 | 验证 Xposed 激活 + 目标 PID 存在 |
| 无 apimonitor | 开启 api_monitor + 检查 tag 拼写 |
| 格式异常 | 升级版本 + 调大 logcat buffer |
| 广播成功无效果 | 验证 JSON 合法 + target PID 正确 |
```

- [ ] **Step 2: 在 config.mts guide 进阶组加条目**

文件: `website/.vitepress/config.mts`（guide sidebar 进阶组，在"恶意 App 分析案例"后追加。先读确认当前进阶组结构）

```typescript
// 在 { text: '恶意 App 分析案例', link: '/guide/malware-analysis-walkthrough' } 之后追加：
            { text: '恶意 App 分析案例', link: '/guide/malware-analysis-walkthrough' },
            { text: '日志排查实战', link: '/guide/log-troubleshooting' }
```

- [ ] **Step 3: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 4: 提交**

Run: `git add website/guide/log-troubleshooting.md website/.vitepress/config.mts && git commit -m "docs(guide): add log troubleshooting walkthrough with symptom-based diagnosis"`

---

### Task 4: 加固方案对照表

**Depends on:** None
**Files:**
- Create: `website/reference/packer-comparison.md`
- Modify: `website/.vitepress/config.mts`（reference 附录组加条目）

- [ ] **Step 1: 创建 packer-comparison.md — 各加固方案的脱壳能力对照**

```markdown
---
title: 加固方案对照表
---

# 🛡️ 加固方案对照表

Dalvik 时代主流加固方案各有套路，ZjDroid 对它们的脱壳表现不同。本表帮你在拿到一个加固 App 时快速判断该用什么命令、要不要特殊处理。

## 📊 加固方案对照

| 加固方案 | 加固特征 | ZjDroid 脱壳能力 | 推荐命令 | 特殊处理 |
|---------|---------|----------------|---------|---------|
| 早期免费壳（梆梆免费版/爱加密免费版等） | 单 DEX 运行时解密 | ✅ 直接通杀 | `dump_dexinfo` → `backsmali` | 无 |
| 多 DEX 加固 | 业务拆多个 DEX 按需加载 | ✅ 需逐个脱 | `dump_dexinfo` 列全后逐个 `backsmali` | 见 [多 DEX 策略](../guide/multi-dex-strategy) |
| 内存多次解密 | DEX 解密后又被擦除 | ⚠️ 需抓时机 | `dump_dexinfo` 反复 dump 取并集 | 见 [多 DEX 策略](../guide/multi-dex-strategy) |
| ApkProtect | 防修改检测 | ✅ 需额外步骤 | 先过检测再脱 | 见 [ApkProtect 特殊处理](../guide/apkprotect) |
| 抽取方法体（类壳） | 方法体抽到别处运行时回填 | ⚠️ 仅 dump 到壳壳，方法体可能缺失 | `backsmali` 后核对方法数 | 需配合主动调用触发回填 |
| 资源/so 加固 | so 层解密 dex | ✅ 内存层仍可脱 | `dump_dexinfo` → `backsmali` | 等解密完成后 dump |
| ART 运行时 | 非 Dalvik | ❌ 不支持 | — | 用 FART/BlackDex 等 ART 工具 |

## 🎯 判断加固类型的线索

拿到一个加固 App，怎么判断属于哪类：

```mermaid
flowchart TD
    APK["加固 APK"] --> Q1{"反编译 classes.dex<br/>能看到业务类?"}
    Q1 -->|"能看到完整业务"| NONE["无加固 / 弱壳<br/>直接静态分析"]
    Q1 -->|"只有壳入口/加壳 SDK"| Q2{"运行时 dump_dexinfo<br/>有几个 DEX?"}
    Q2 -->|"1 个"| SINGLE["单 DEX 壳"]
    Q2 -->|"多个"| MULTI["多 DEX 加固"]
    Q2 -->|"时多时少"| ERASE["内存多次解密/抽取"]
    Q3{"ApkProtect 特征?"} --> APKPROTECT["走特殊处理"]
    Q4{"Android 5.0+ ART?"} --> ART["ZjDroid 失效"]
```

线索来源：
1. **静态反编译**：aapt/解压看 classes.dex 是否只有壳——有完整业务类就是没加固
2. **运行时 dump**：`dump_dexinfo` 看内存里有几个 DEX、文件路径在不在 base.apk
3. **方法体核对**：`dump_class` 看类的方法数，对比反编译的——方法体被抽走的类方法体为空

## 🧪 抽取方法体壳的对策

抽取类壳（DexProtector 等变种）把方法体抽到别处，运行时才回填。ZjDroid dump 到的 DEX 可能**方法体为空**（只有声明没有指令）。

对策：
1. **主动调用触发回填**：操作 App 各功能，让每个方法被调用过，壳才会把方法体回填进内存
2. **回填后再 dump**：覆盖各路径后 `dump_dexinfo` 重新脱，这次方法体应在
3. **核对方法数**：`dump_class` 输出的方法数 vs jadx 反编译壳的方法数，少则还有未回填

## ⚠️ ART 边界

ZjDroid 强绑定 Dalvik（`mCookie`/`DexFile` 结构/`libdvmnative.so` 都是 Dalvik 特有）。Android 5.0+ 默认 ART 运行时，核心脱壳能力失效：

| 运行时 | minSdk/targetSdk | ZjDroid 脱壳 |
|--------|----------------|------------|
| Dalvik | ≤4.4 | ✅ 通杀 |
| ART（兼容模式跑 Dalvik） | 5.0+ 但 App 用旧 API | ⚠️ 视情况 |
| ART（原生） | 5.0+ | ❌ 不支持 |

详见 [能力边界](../intro/limitations)。

## 📎 相关

- ApkProtect 特殊处理 → [ApkProtect](../guide/apkprotect)
- 多 DEX 策略 → [多 DEX 脱壳策略](../guide/multi-dex-strategy)
- 脱壳实战 → [端到端脱壳走查](../features/unpacking-walkthrough)
- 恶意 App 分析 → [恶意 App 分析案例](../guide/malware-analysis-walkthrough)
- 能力边界 → [能力边界](../intro/limitations)
- 命令清单 → [命令总览](./commands)

## 📌 小结

| 加固类型 | 脱壳难度 | 关键命令 |
|---------|---------|---------|
| 单 DEX 壳 | 易 | backsmali |
| 多 DEX | 中 | dump_dexinfo 列全后逐个 |
| 内存擦除 | 中 | 反复 dump 取并集 |
| 抽取方法体 | 难 | 主动调用触发回填 |
| ApkProtect | 中 | 过检测后脱 |
| ART | 不可行 | 换工具 |
```

- [ ] **Step 2: 在 config.mts reference 附录组加条目**

文件: `website/.vitepress/config.mts`（reference sidebar 附录组，在"smali 语法速查"后追加。先读确认当前附录组结构）

```typescript
// 在 { text: 'smali 语法速查', link: '/reference/smali-syntax-cheatsheet' } 之后追加：
            { text: 'smali 语法速查', link: '/reference/smali-syntax-cheatsheet' },
            { text: '加固方案对照表', link: '/reference/packer-comparison' }
```

- [ ] **Step 3: 验证 build**

Run: `cd website && npx vitepress build 2>&1 | grep -E "dead link|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"

- [ ] **Step 4: 提交**

Run: `git add website/reference/packer-comparison.md website/.vitepress/config.mts && git commit -m "docs(reference): add packer comparison table for Dalvik-era protection schemes"`

---

### Task 5: 功能选型对比表

**Depends on:** None
**Files:**
- Create: `website/features/capability-selector.md`
- Modify: `website/.vitepress/config.mts`（features 功能组加条目）

- [ ] **Step 1: 创建 capability-selector.md — 各功能选型对比**

```markdown
---
title: 功能选型对比
---

# 🧰 功能选型对比

ZjDroid 有十几个命令，新手常困惑"我该用哪个"。本表按**目标**（要拿到什么）帮你选命令，而不是按命令罗列。

## 🎯 按目标选命令

| 我想… | 用哪个命令 | 为什么不是别的 | 详见 |
|-------|----------|--------------|------|
| 拿到内存里的明文 DEX | `backsmali` | backsmali 直接反汇编成可读 smali+重组 dex；dump_dexfile 只 memcpy 不反汇编 | [backsmali](./backsmali) |
| 快取大 DEX 不怕 OOM | `dump_dexfile` | 大 DEX 跑 backsmali 会 OOM，dump_dexfile 只 memcpy | [dex-dump](./dex-dump) |
| 列出内存里有哪些 DEX | `dump_dexinfo` | 只列信息（filepath+mCookie）不脱，先侦察 | [dexinfo](./dexinfo) |
| 看某个 DEX 里有哪些类 | `dump_class` | 列类名清单，定位业务 DEX | [dump-class](./dump-class) |
| 监控敏感 API 调用 | `api_monitor` | 实时看 SmsManager/Runtime/Http 等调用 | [api-monitor](./api-monitor) |
| 抓堆内存残留明文 | `dump_heap` | hprof 比 mem-dump 更结构化，能用 MAT/OQL | [heap-dump](./heap-dump) |
| 快取某段内存原始字节 | `dump_mem` | 指定地址范围 memcpy，最灵活但要自己算地址 | [mem-dump](./mem-dump) |
| 注入 Lua 脚本动态分析 | `lua_invoke` | 比 api_monitor 更灵活，能写自定义逻辑 | [lua-invoke](./lua-invoke) |

## 🔄 三种 dump 的区别

最容易混的是 dump 系列四个命令：

```mermaid
flowchart TD
    DUMP["dump 系列四命令"]
    DUMP --> DEXINFO["dump_dexinfo<br/>侦察：列 DEX 清单<br/>输出：filepath+mCookie 文本"]
    DUMP --> DEXFILE["dump_dexfile<br/>快取：memcpy 整个 dex/odex<br/>输出：dexdump.odex 文件"]
    DUMP --> HEAP["dump_heap<br/>堆快照：整进程堆<br/>输出：PID.hprof 文件"]
    DUMP --> MEM["dump_mem<br/>原始字节：指定地址范围<br/>输出：memdump.bin 文件"]
```

| 命令 | 拿什么 | 输出 | 分析工具 | 何时用 |
|------|--------|------|---------|--------|
| dump_dexinfo | DEX 元信息 | logcat 文本 | 肉眼 | 先侦察 |
| dump_dexfile | 整个 DEX/odex | .odex 文件 | baksmali | 大 DEX 怕 OOM |
| dump_heap | 进程堆快照 | .hprof 文件 | MAT/OQL | 找残留明文 |
| dump_mem | 任意内存段 | .bin 文件 | hex 编辑器 | 精确地址取证 |

backsmali 和 dump_dexfile 都拿 DEX，区别：

| | backsmali | dump_dexfile |
|---|----------|-------------|
| 做什么 | 反汇编成 smali + 重组 dex | memcpy 原始字节 |
| 产物 | dexfile.dex（重组） | dexdump.odex（原始） |
| 风险 | 大 DEX 可能 OOM | 几乎不 OOM |
| 后续 | 直接 jadx 读 | 需 deodex 才能读 |
| 适用 | 普通 DEX | 大 DEX / odex |

## 🧪 监控类：api_monitor vs lua_invoke

两者都能动态观察运行时行为，灵活度不同：

| | api_monitor | lua_invoke |
|---|------------|-----------|
| 配置 | 预置 17 类 hook | 写 Lua 自定义 |
| 灵活度 | 固定监控项 | 任意逻辑 |
| 门槛 | 一条广播开启 | 会写 Lua |
| 适合 | 快速画像 | 深度定制分析 |

典型搭配：先用 api_monitor 快速看 App 调了什么 API，发现关键点后用 lua_invoke 针对性深入。详见 [API 监控实战](./api-monitor-case-study) 和 [Lua 注入](./lua-invoke)。

## 📦 取证类：heap vs mem

dump_heap 和 dump_mem 都取证内存，粒度不同：

| | dump_heap | dump_mem |
|---|----------|---------|
| 范围 | 整进程堆 | 指定地址段 |
| 结构化 | 高（hprof 有对象图） | 低（原始字节） |
| 找明文 | OQL 查 byte[]/String | hex 搜字符串 |
| 需要知道 | 无（全堆） | 起止地址 |

找解密 key 等残留明文优先 dump_heap（能用 MAT OQL 精确查），dump_mem 用于精确地址取证。详见 [hprof 实操分析](./heap-dump-analysis) 和 [内存 Dump 进阶](./mem-dump-advanced)。

## 🗺️ 典型场景选型流程

```mermaid
flowchart TD
    START["我要分析加固 App"] --> Q1{"先侦察还是直接脱?"}
    Q1 -->|"侦察"| DEXINFO["dump_dexinfo<br/>看有几个 DEX"]
    Q1 -->|"直接脱"| BACK["backsmali<br/>脱第一个"]
    DEXINFO --> Q2{"DEX 多吗?"}
    Q2 -->|"多"| MULTIDEX["走多 DEX 策略"]
    Q2 -->|"少"| BACK
    BACK --> Q3{"要看运行时行为?"}
    Q3 -->|"要"| API["api_monitor 开启"]
    Q3 -->|"不要"| DONE["拿到 dex 静态分析"]
    API --> Q4{"需要抓明文?"}
    Q4 -->|"要"| HEAP["dump_heap"]
    Q4 -->|"不要"| DONE
    HEAP --> CROSS["交叉印证<br/>(代码×行为×堆)"]
```

## 📎 相关

- 全部命令清单 → [命令总览](../reference/commands)
- 命令协议 → [指令协议](../reference/protocol)
- 端到端脱壳 → [端到端脱壳走查](./unpacking-walkthrough)
- 恶意 App 分析 → [恶意 App 分析案例](../guide/malware-analysis-walkthrough)
- 多 DEX → [多 DEX 脱壳策略](../guide/multi-dex-strategy)

## 📌 小结

| 目标 | 首选命令 |
|------|---------|
| 脱普通 DEX | backsmali |
| 脱大 DEX | dump_dexfile |
| 列 DEX 清单 | dump_dexinfo |
| 监控 API | api_monitor |
| 找堆明文 | dump_heap |
| 取精确地址 | dump_mem |
| 自定义分析 | lua_invoke |
```

- [ ] **Step 2: 在 config.mts features 功能组加条目**

文件: `website/.vitepress/config.mts`（features sidebar 功能实现原理组，在末尾追加。先读确认当前 features 组结构）

```typescript
// 在 features 功能组 items 末尾追加：
            { text: '功能选型对比', link: '/features/capability-selector' }
```

- [ ] **Step 3: 验证 build + 全站无死链**

Run: `cd website && rm -rf .vitepress/cache && npx vitepress build 2>&1 | grep -E "dead link\(s\)|build complete|Build failed"`
Expected:
  - Exit code: 0
  - Output contains: "build complete"
  - Output does NOT contain: "401 dead link" or "Build failed"

- [ ] **Step 4: 提交**

Run: `git add website/features/capability-selector.md website/.vitepress/config.mts && git commit -m "docs(features): add capability selector table for choosing the right command"`

---

## 执行说明

5 个 Task 全部独立无强依赖。但有 3 个 Task 改 config.mts（Task3 guide/Task4 reference/Task5 features 各改一处不同区块）、2 个改各自 index.md（Task1 smali/Task2 dexlib2）。config.mts 虽改不同区块仍建议串行避免 git 冲突。按 1→2→3→4→5 顺序执行，每 Task 后 build 验证。Task5 含清 cache 全站 build 验证。
