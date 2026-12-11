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
    APK["加固 APK"] --> Q4{"Android 5.0+ ART?"}
    Q4 -->|"是 ART"| ART["ZjDroid 失效<br/>用 FART/BlackDex"]
    Q4 -->|"是 Dalvik"| Q3{"ApkProtect 特征?"}
    Q3 -->|"是"| APKPROTECT["走特殊处理<br/>先过检测再脱"]
    Q3 -->|"否"| Q1{"反编译 classes.dex<br/>能看到业务类?"}
    Q1 -->|"能看到完整业务"| NONE["无加固 / 弱壳<br/>直接静态分析"]
    Q1 -->|"只有壳入口/加壳 SDK"| Q2{"运行时 dump_dexinfo<br/>有几个 DEX?"}
    Q2 -->|"1 个"| SINGLE["单 DEX 壳"]
    Q2 -->|"多个"| MULTI["多 DEX 加固"]
    Q2 -->|"时多时少"| ERASE["内存多次解密/抽取"]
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
