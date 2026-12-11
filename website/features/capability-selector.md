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
| 监控敏感 API 调用 | `api_monitor`（自动·非命令） | 实时看 SmsManager/Runtime/Http 等调用 | [api-monitor](./api-monitor) |
| 抓堆内存残留明文 | `dump_heap` | hprof 比 mem-dump 更结构化，能用 MAT/OQL | [heap-dump](./heap-dump) |
| 快取某段内存原始字节 | `dump_mem` | 指定地址范围 memcpy，最灵活但要自己算地址 | [mem-dump](./mem-dump) |
| 注入 Lua 脚本动态分析 | `invoke` | 比 api_monitor 更灵活，能写自定义逻辑 | [lua-invoke](./lua-invoke) |

::: tip API 监控无开关指令
`api_monitor` 不是发广播开启的命令——API 监控在模块注入目标进程时**自动启动**。这里列为"目标"是为了选型对照，实际无需手动开启。详见 [API 监控](./api-monitor)。
:::

## 🔄 三种 dump 的区别

最容易混的是 dump 系列四个命令：

```mermaid
flowchart TD
    DUMP["dump 系列四命令"]
    DUMP --> DEXINFO["dump_dexinfo<br/>侦察：列 DEX 清单<br/>输出：filepath+mCookie 文本"]
    DUMP --> DEXFILE["dump_dexfile<br/>快取：memcpy 整个 dex/odex<br/>输出：dexdump.odex 文件"]
    DUMP --> HEAP["dump_heap<br/>堆快照：整进程堆<br/>输出：PID.hprof 文件"]
    DUMP --> MEM["dump_mem<br/>原始字节：指定地址范围<br/>输出：files/&lt;起始地址&gt; 文件"]
```

| 命令 | 拿什么 | 输出 | 分析工具 | 何时用 |
|------|--------|------|---------|--------|
| dump_dexinfo | DEX 元信息 | logcat 文本 | 肉眼 | 先侦察 |
| dump_dexfile | 整个 DEX/odex | .odex 文件 | baksmali | 大 DEX 怕 OOM |
| dump_heap | 进程堆快照 | .hprof 文件 | MAT/OQL | 找残留明文 |
| dump_mem | 任意内存段 | 起始地址（无扩展名） | hex 编辑器 | 精确地址取证 |

backsmali 和 dump_dexfile 都拿 DEX，区别：

| | backsmali | dump_dexfile |
|---|----------|-------------|
| 做什么 | 反汇编成 smali + 重组 dex | memcpy 原始字节 |
| 产物 | dexfile.dex（重组） | dexdump.odex（原始） |
| 风险 | 大 DEX 可能 OOM | 几乎不 OOM |
| 后续 | 直接 jadx 读 | 需 deodex 才能读 |
| 适用 | 普通 DEX | 大 DEX / odex |

## 🧪 监控类：api_monitor vs invoke

两者都能动态观察运行时行为，灵活度不同：

| | api_monitor | invoke |
|---|------------|-----------|
| 配置 | 预置 hook 清单 | 写 Lua 自定义 |
| 灵活度 | 固定监控项 | 任意逻辑 |
| 门槛 | 自动开启 | 会写 Lua |
| 适合 | 快速画像 | 深度定制分析 |

典型搭配：先用 api_monitor 快速看 App 调了什么 API，发现关键点后用 invoke 针对性深入。详见 [API 监控实战](./api-monitor-case-study) 和 [Lua 注入](./lua-invoke)。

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
    Q3 -->|"要"| API["api_monitor 自动监控"]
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
| 监控 API | api_monitor（自动） |
| 找堆明文 | dump_heap |
| 取精确地址 | dump_mem |
| 自定义分析 | invoke |
