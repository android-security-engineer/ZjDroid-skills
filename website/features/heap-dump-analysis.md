---
title: hprof 实操分析：用 MAT 找泄漏与敏感数据
---

# 🔬 hprof 实操分析：用 MAT 找泄漏与敏感数据

[dump_heap](./heap-dump) 给你一个 `<PID>.hprof`，但拿到文件只是开始——怎么从几十 MB 的堆快照里**定位内存泄漏**、**挖出残留的敏感明文**，才是堆 dump 的真正价值。本篇用两个场景讲透 hprof 的实操分析流程。

## 前置：格式转换

Android 导出的 hprof 与标准 Java hprof 格式略有不同，MAT 直接打开会报错。先转换：

```bash
# 拉到 PC
adb shell su -c "cp /data/data/com.example.target/files/12345.hprof /sdcard/"
adb pull /sdcard/12345.hprof ./

# 转 MAT 可读格式
hprof-conv 12345.hprof standard.hprof
```

::: tip hprof-conv 在哪
`hprof-conv` 在 Android SDK 的 `platform-tools/` 目录下。确认 `platform-tools` 在 PATH 里，或用完整路径 `~/Android/Sdk/platform-tools/hprof-conv`。
:::

## 工具选择

| 工具 | 优势 | 适合 |
|------|------|------|
| [MAT](https://eclipse.org/mat/) | 支配树、GC 路径、泄漏 suspects 自动报告 | 深度分析泄漏 |
| Android Studio Profiler | 集成、可视化对象图 | 快速浏览 |
| [VisualVM](https://visualvm.github.io/) | 轻量 | 简单查看 |

本篇以 MAT 为例（找泄漏最专业）。

## 场景一：找内存泄漏

App 反复进退出某 Activity，内存涨不回——典型泄漏。

### 步骤 1：开泄漏 suspects 报告

MAT 打开 hprof 后选 "Leak Suspects Report"，自动生成疑似泄漏点：

```mermaid
flowchart LR
    OPEN["打开 hprof"] --> LEAK["Leak Suspects<br/>自动报告"]
    LEAK --> SUSPECT["Problem Suspect 1<br/>某对象占内存 X%"]
    SUSPECT --> DOM["点开看支配树<br/>Dominator Tree"]
    DOM --> PATH["找到 GC Roots<br/>最短路径"]
    PATH --> FIX["定位引用链<br/>→ 改代码"]
```

### 步骤 2：用 Dominator Tree 看谁占内存最多

`Histogram` → 选按 retained size 排序 → 找异常大的对象。retained size = 该对象被 GC 后能释放的内存。

### 步骤 3：找 GC Roots 引用链

对可疑对象右键 → `Merge Shortest Paths to GC Roots` → `exclude weak/soft references`——这条链告诉你"谁持有这个对象导致它没法回收"。

常见泄漏根因（ZjDroid 监控目标 App 时常见）：

| 链上的持有者 | 泄漏原因 |
|-------------|---------|
| 单例静态字段持有 Activity | 单例生命周期长于 Activity |
| 内部类持有外部 Activity | 非静态内部类隐式引用 |
| 注册的 BroadcastReceiver/Listener 未反注册 | `registerReceiver` 后忘 `unregister`（ZjDroid 的 `ContextImplHook` 会监控到注册） |

## 场景二：挖敏感数据残留

App 解密出的密钥、token、明文密码常驻堆里。hprof 里能直接捞出来。

### 步骤 1：用 OQL 查可疑类型

MAT 的 OQL（Object Query Language）按类名查对象：

```sql
-- 查所有 byte[]，按 size 降序
SELECT s, s.length, toString(s) FROM byte[] s WHERE s.length > 32

-- 查 String 包含 "key"/"token"/"password"
SELECT s FROM java.lang.String s WHERE s.toString().matches(".*(?i)(key|token|password).*")
```

### 步骤 2：看对象内容

OQL 结果双击对象 → `Copy` → `Value`，直接看 byte[]/String 的内容。解密后的明文常以 `byte[]` 形式暂存。

### 步骤 3：追引用关系（谁持有了这段明文）

对可疑对象右键 → `List Objects` → `with incoming references`——告诉你哪个业务对象持有这段明文，从而定位解密逻辑所在的类。

```mermaid
flowchart TD
    OQL["OQL 查 byte[]/String"] --> LIST["列出匹配对象"]
    LIST --> VIEW["看内容<br/>找明文密钥/token"]
    VIEW --> REF["incoming references<br/>谁持有它"]
    REF --> CLASS["定位业务类<br/>→ 脱壳后看该类解密逻辑"]
```

## 与 dump_mem 联动

hprof 给 Java 堆对象视角，`dump_mem` 给 Native 内存字节视角。两者互补：

- hprof 里看到 `byte[]` 持有解密明文，想看它在 Native 层是否还有副本 → 用对象地址 `dump_mem` 周边区域；
- `dump_mem` 抓到一段疑似密钥，想找哪个 Java 对象持有 → 对照 hprof 引用关系。

详见 [内存 Dump 进阶](./mem-dump-advanced) 的"联动取证"一节。

## 实操检查清单

- [ ] hprof 已 `hprof-conv` 转换
- [ ] MAT 打开无报错
- [ ] 跑完 Leak Suspects 报告
- [ ] 至少看了一次 Dominator Tree（按 retained size 排序）
- [ ] 至少跑了一次 OQL 查 byte[]/String
- [ ] 对可疑对象看过 incoming references

## 📎 相关

- 导出 hprof → [Dalvik 堆 Dump](./heap-dump)
- 与 dump_mem 联动 → [内存 Dump 进阶](./mem-dump-advanced)
- 日志里 hprof 路径行 → [日志格式规约](../reference/log-format)
- MAT 官方 → [eclipse.org/mat](https://eclipse.org/mat/)

## 小结

| 要点 | 说明 |
|------|------|
| 前置 | `hprof-conv` 转 MAT 格式 |
| 找泄漏 | Leak Suspects → Dominator Tree → GC Roots 引用链 |
| 挖敏感数据 | OQL 查 byte[]/String → 看内容 → incoming references 定位业务类 |
| 联动 | 与 dump_mem 互补，Java 堆 + Native 内存双视角 |
