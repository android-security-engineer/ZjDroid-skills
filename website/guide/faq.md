---
title: 常见问题与排错
order: 7
---

# 🆘 常见问题与排错（FAQ）

把 ZjDroid 使用过程中最常踩的坑集中在一页，按"现象 → 原因 → 对策"组织。先看本页，再回查对应章节。

## 🗺️ 排错总览：从现象定位到根因

```mermaid
flowchart TD
    Q["现象：指令没反应 / 报错 / 取不到产物"] --> Q1{"logcat 有<br/>'has hook' 吗？"}
    Q1 -->|"否"| M1["模块未注入<br/>→ 见 §1"]
    Q1 -->|"是"| Q2{"广播发出去了吗？<br/>(am broadcast 无报错)"}
    Q2 -->|"否/报错"| M2["广播/路由问题<br/>→ 见 §2"]
    Q2 -->|"是"| Q3{"logcat 有<br/>zjdroid-shell 输出吗？"}
    Q3 -->|"否"| M3["Handler 未分发<br/>→ 见 §3"]
    Q3 -->|"有，但 dump 失败"| M4["脱壳/dump 失败<br/>→ 见 §4"]
    Q3 -->|"有，产物路径已打印"| Q4{"能取出文件吗？"}
    Q4 -->|"否"| M5["取产物权限<br/>→ 见 §5"]
    Q4 -->|"是"| OK["✅ 完成"]
```

---

## §1 模块未注入（看不到 `has hook`）

### 现象

发广播后 `logcat -s zjdroid-shell-*` 完全无输出，目标 App 启动时也看不到：

```
the package = com.example.target has hook
```

### 原因与对策

| 原因 | 排查方法 | 对策 |
|------|---------|------|
| 模块未在 Xposed 启用 | Xposed Installer → 模块页，确认 ZjDroid 已勾选 | 勾选后**软重启**设备 |
| 软重启后未生效 | 重启只重启 Zygote，个别机型不彻底 | 改用完整重启 `adb reboot` |
| 目标 App 装在 sdcard | App 装在外存时 Xposed 可能不注入 | `pm set-install-location 1` 后重装 |
| ART 模式下脱壳失效 | ZjDroid 脱壳依赖 Dalvik 的 `mCookie`，ART 不走 `openDexFileNative` | 切换到 Dalvik 运行时（[见 §6](#§6-art-下脱壳失效)） |
| 目标 App 早于模块启动 | 模块只在新进程启动时注入，已运行的进程不会补注入 | `am force-stop` 目标 App 后重启它 |
| Xposed 框架版本不符 | Android 5.0+ 需 Xposed for Lollipop+，4.4 用原版 | 按 [安装与启用](./install) 的版本对应表选对框架 |

::: tip 一行命令自检注入
```bash
adb shell logcat -d | grep "has hook"
```
重启目标 App 后立即跑这条，能看到 `the package = <包名> has hook` 即注入成功。
:::

---

## §2 广播发不出去 / 路由不到目标

### 现象

`am broadcast` 报错，或广播发出但目标进程收不到。

### 原因与对策

| 现象 | 原因 | 对策 |
|------|------|------|
| `Error: broadcast package not found` | `--ei target <PID>` 给的是包名而非 PID | 用 `adb shell pidof <包名>` 拿到数字 PID 再传 |
| 广播发出但无响应 | 目标 App 进程已死 / PID 变了 | 重启 App，重新 `pidof` 取最新 PID |
| 多实例时路由错乱 | ZjDroid 用 PID 路由，PID 复用可能命中僵尸进程 | `am force-stop` 清掉所有实例再重来 |
| JSON 解析失败 | `--es cmd` 的 JSON 引号未转义或格式错误 | [见 §3](#§3-json-指令格式错误) |

### 正确的广播格式速查

```bash
# 标准格式：action=com.zjdroid.invoke, target=PID, cmd=JSON
adb shell am broadcast -a com.zjdroid.invoke \
  --ei target $(adb shell pidof com.example.target) \
  --es cmd '{"action":"dump_dexinfo"}'
```

::: warning action 必须是 com.zjdroid.invoke
不是 `com.android.reverse.action`、不是 `com.zjdroid.action`。`CommandBroadcastReceiver` 在 manifest 注册的 action 是 `com.zjdroid.invoke`，写错则广播石沉大海。
:::

---

## §3 JSON 指令格式错误

### 现象

logcat 出现 JSON 解析异常，或 Handler 静默不执行。

### 常见错误

| 错误写法 | 问题 | 正确写法 |
|---------|------|---------|
| `--es cmd "{'action':'dump_mem'}"` | 单引号在 shell 内合法，但部分 shell/Android 版本下 am 解析有坑 | 用双引号包 JSON，内部用转义 `\"` |
| `--es cmd '{"action":"dump_mem","startaddr":12345678,"length":1024}'` ✅ | — | — |
| `{"action":"dump_mem","startaddr":"0x12345678"}` | 服务端用 `JSONObject.getInt("startaddr")` 解析，`0x` 十六进制字符串**解析不了**，会抛 `JSONException` | 传十进制整数，如 `"startaddr":12345678` |
| `{"action":"dump_mem","start":123}` | 参数名写错，服务端读的是 `startaddr`，会报 `No value for startaddr` | 改成 `"startaddr":123` |
| `{"action":"dump_mem"}` 缺 startaddr | dump_mem 必须带起始地址 | 补 `,"startaddr":123` |
| 地址自己写成十进制数 | `dump_mem` 的 `startaddr`/`length` 都是 32 位 int，按十进制传 | 用 `0x...` 时先自行换算成十进制 |
| `{"action":"invoke","code":"..."}` 含换行 | shell 里多行字符串难处理 | 把 Lua 脚本写进文件再传，或用单行精简版 |

::: tip dump_mem 的参数名是 startaddr
源码里 `CommandHandlerParser.PARAM_START_DUMP_MEMERY = "startaddr"`（注意拼写的 legacy 命名）。传 `addr`/`address`/`start` 都不认。
:::

---

## §4 脱壳 / Dump 失败

### 4.1 `dump_dexinfo` 列不出 DEX

| 原因 | 对策 |
|------|------|
| 目标 App 还没加载 DEX（启动太早） | 等 App 进入主界面后再发，或 hook 的是 Application.onCreate 之后，确保 DexFile 已加载 |
| ART 运行时 | ART 不走 Dalvik 的 `openDexFileNative`，`DexFileInfoCollecter` 收不到 mCookie | [见 §6](#§6-art-下脱壳失效) |

### 4.2 `backsmali` / `dump_dexfile` 报地址无效

| 现象 | 原因 | 对策 |
|------|------|------|
| `Segmentation fault` / SIGSEGV | mCookie 对应的 DEX 内存已被 GC/卸载 | App 刚加载完 DEX 立刻脱，别等太久 |
| dump 出的 dex 损坏 | 壳在 dump 时机已加密/混淆了内存 | 多试几个时机：onCreate、首个 Activity、主界面 |
| 多 DEX 只脱到一个 | `dump_dexinfo` 列出多个 mCookie，每次只脱一个 | 用 `dump_class` 的 `index` 逐个脱 |

### 4.3 `dump_mem` 读取出错

| 现象 | 原因 | 对策 |
|------|------|------|
| SIGSEGV | 起始地址未映射 / 已 unmap | 地址必须来自 `dump_dexinfo` 的 mCookie、hprof 对象地址、或 hook 捕获的指针，不能瞎猜 |
| 读出全 0 | 地址在进程地址空间但无数据 | 确认地址在 `[heap]/[anon]/[dex]` 段，用 `/proc/<PID>/maps` 核对 |
| 超过 32 位边界 | 32 位进程地址空间 ~3GB，地址超界读不到 | ZjDroid 是 32 位工具，4GB+ 地址不可达 |

::: warning 地址来源必须可靠
`dump_mem` 的 `startaddr` **不是用户随意填的**——它必须是一个真实存在的内存地址。合法来源见 [内存 Dump 进阶](../features/mem-dump-advanced)：① mCookie 本身 ② hprof 里的对象地址 ③ IDA 静态分析地址 ④ hook 捕获的指针。随便填 `0x12345678` 几乎必 SIGSEGV。
:::

---

## §5 取不到产物文件

### 现象

logcat 已打印 `the dex data save to = /data/data/<包名>/files/dexfile.dex`，但 `adb pull` 拉不到。

### 原因与对策

产物在目标 App 私有目录 `/data/data/<包名>/files/`，**不在 `/sdcard/`，也不在 `/sdcard/XAndReverseTool/`**（后者是死代码常量 `Constant.FILESAVEPATH`，从未被使用，[详见](../source/util/Constant)）。

| 设备状态 | 取出方式 |
|---------|---------|
| 已 root | `adb root && adb shell su -c "cat /data/data/<包名>/files/<file>" > /tmp/<file>` |
| debuggable App | `adb shell run-as <包名> cat files/<file> > /tmp/<file>` |
| 上述都不可行 | 在 App 内加个导出功能，或临时把 App 设为 debuggable |

```bash
# root 设备一键取 dexfile
adb shell su -c "cp /data/data/$(adb shell pm path com.example.target | head -1 | sed 's/package://;s/\/base.apk//')/files/dexfile.dex /sdcard/ && chmod 666 /sdcard/dexfile.dex" && adb pull /sdcard/dexfile.dex
```

::: tip hprof 要先转换
取出的 `.hprof` 是 Dalvik 格式，用 MAT 前需转换：
```bash
hprof-conv <PID>.hprof mat.hprof
```
:::

---

## §6 ART 下脱壳失效

### 现象

Android 5.0+ 默认 ART 运行时，`dump_dexinfo` 列不出 DEX，`backsmali` 无产物。

### 原因

ZjDroid 的脱壳链路依赖 **Dalvik 专属**的几个关键点：

```mermaid
flowchart LR
    A["openDexFileNative<br/>Dalvik 加载 DEX 入口"] --> B["mCookie<br/>Dalvik DexFile 结构体指针"]
    B --> C["libdvmnative.so<br/>读 Dalvik 内存结构"]
    C --> D["dexlib2 MemoryReader<br/>直读内存"]

    A -.->|"❌ ART 不走此入口"| X1["收不到 mCookie"]
    B -.->|"❌ ART 无此结构"| X2["读不出 DEX"]
    C -.->|"❌ libdvmnative 针对 Dalvik"| X3["解析错乱"]
```

ART 的 DexFile 加载走 `OpenAndAppendName`/`DexFile.openInMemoryDexFiles` 等不同路径，结构体布局也不同。

### 对策

| 方案 | 操作 |
|------|------|
| 切回 Dalvik（最稳） | `adb shell setprop persist.sys.dalvik.vm.lib.0 libdvm.so` 后重启；仅 Android 4.4 可切，5.0+ 已移除 Dalvik |
| 用 ART 时代工具 | ART 下请改用 FRIDA / BlackDex / Youpki 等 ART 兼容脱壳工具 |
| 降级设备/模拟器 | 用 Android 4.4 (API 19) 的 Dalvik 环境，ZjDroid 的最佳适配版本 |

::: danger ZjDroid 是 Dalvik 时代工具
ZjDroid 的整个脱壳实现围绕 Dalvik 的 `mCookie` 与 `libdvmnative.so` 构建，**不支持 ART**。在 ART 设备上能装能注入，但脱壳核心功能失效。这是设计时代的局限，非 bug。详见 [适用场景与局限](../intro/limitations)。
:::

---

## §7 API 监控没输出

### 现象

App 已运行、模块已注入，但 `logcat -s zjdroid-apimonitor-*` 无任何敏感 API 调用记录。

### 对策

| 原因 | 对策 |
|------|------|
| 目标 App 还没触发敏感行为 | 主动操作 App（发短信、联网、读通讯录）再观察 |
| 17 类之外的 API | ZjDroid 只 hook 了 [17 类固定 API](../features/api-monitor)，不覆盖的 API 不会有输出 |
| tag 名带包名 | 必须用 `zjdroid-apimonitor-<目标包名>`，不是只 `zjdroid-apimonitor` |
| ART 下部分 hook 失效 | 同 §6，部分 Dalvik 专属 hook 在 ART 下不生效 |

---

## §8 日志 Tag 速查

| Tag | 含义 | 来源 |
|-----|------|------|
| `zjdroid-shell-<包名>` | 指令执行结果（dump 路径、状态） | `Logger.LOGTAG_COMMAN` |
| `zjdroid-apimonitor-<包名>` | 敏感 API 监控输出 | `Logger.LOGTAG_WORKFLOW` |

```bash
# 两个 tag 一起看
adb shell logcat -s zjdroid-shell-com.example.target:*,zjdroid-apimonitor-com.example.target:*
```

---

## §9 安装阶段错误码

| 错误码 | 原因 | 对策 |
|--------|------|------|
| `INSTALL_FAILED_NO_MATCHING_ABIS` | 设备 x86，ZjDroid native 库只有 armeabi | 换 ARM 设备/模拟器，或装 ARM Translation |
| `INSTALL_FAILED_OLDER_SDK` | 设备 Android 版本低于 ZjDroid 最低支持 | 用 Android 4.x 设备 |
| `INSTALL_PARSE_FAILED_NO_CERTIFICATES` | APK 签名问题 | 重新签名 `apksigner` |

---

## 🔗 相关文档

- [安装与启用](./install) — 模块安装、Xposed 启用、软重启
- [发送第一条指令](./first-command) — 端到端可照抄 demo
- [查看执行结果](./view-results) — 产物取出与 hprof-conv
- [内存 Dump 进阶](../features/mem-dump-advanced) — dump_mem 地址来源与踩坑
- [脱壳端到端实战](../architecture/unpacking-end-to-end) — 脱壳时序与失败对策
- [适用场景与局限](../intro/limitations) — Dalvik/ART 支持边界
