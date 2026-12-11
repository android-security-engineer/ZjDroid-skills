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

::: warning API 监控无开关指令
API 监控是 ZjDroid **唯一一个不需要发指令就生效**的能力——模块一注入目标进程就自动开启（`ReverseXposedModule` 里 `startMonitor()` 自动调用）。所以不存在"开启 api_monitor"的命令，看不到 `zjdroid-apimonitor-*` 只可能是下面两类原因。详见 [API 监控](../features/api-monitor)。
:::

| 原因 | 排查 |
|------|------|
| 模块未注入该进程 | 回退 [症状一](#症状一广播无反应) 排查 Xposed 激活/适用范围 |
| 目标方法未触发 | 手动操作 App 走那条代码路径，让被 hook 的方法被调用 |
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
| 无 apimonitor | 查模块注入 + 触发目标方法（监控自动开启无需指令） |
| 格式异常 | 升级版本 + 调大 logcat buffer |
| 广播成功无效果 | 验证 JSON 合法 + target PID 正确 |
