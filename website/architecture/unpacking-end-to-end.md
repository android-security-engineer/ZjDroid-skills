---
title: 脱壳端到端实战时序
order: 4
---

# 🛣️ 脱壳端到端实战时序

[脱壳全链路原理](./unpacking-pipeline) 讲清了六个环节的**原理**，[工作流程总览](../guide/workflow) 讲清了**命令流**，但两者之间还缺一环：**在一个真实加固 App 上，从它启动的那一刻到你在 PC 上用 jadx 读到真实代码，每一秒到底发生了什么、你该在哪个时机发哪条指令、为什么有时第一次脱壳会失败要重来**。本篇把这条端到端时间线彻底打通。

## 为什么需要这篇

初学者最常见的困惑不是"原理不懂"，而是"操作时序对不上"：

- 我发了 `backsmali`，日志却只输出 `the cookie is not right` —— 因为 mCookie 还没被捕获；
- 我 `dump_dexinfo` 看到一堆 DEX，不知道哪个是壳、哪个是真实代码；
- 我脱出来的 `dexfile.dex` 拖进 jadx 一片空白 —— 因为脱的是壳 DEX，真实 DEX 还没加载；
- App 一启动就崩 —— 因为我在壳加载真实 DEX 之前就发了指令。

这些问题的根都在**时序**。本篇用一条完整时间线把它们一次性讲透。

## 🗺️ 端到端时间线（从开机到 jadx）

```mermaid
sequenceDiagram
    autonumber
    participant U as 分析者 PC
    participant Dev as 设备
    participant X as Xposed/ZjDroid
    participant App as 目标 App 进程
    participant DVM as Dalvik 虚拟机
    participant Coll as DexFileInfoCollecter

    Note over Dev: 设备已装 Xposed 框架 + 启用 ZjDroid 模块
    U->>Dev: am start -n com.target/.SplashActivity
    Dev->>App: fork 出目标进程
    App->>X: handleLoadPackage(target)
    Note over X: 跳过系统应用；记录包名；initModuleContext
    X->>Coll: start() 注册三个 hook
    Note over Coll: hook openDexFileNative / defineClassNative / findLibrary
    X->>X: ApiMonitorHookManager.startMonitor() 注册 17 个 API hook
    App->>App: Application.onCreate 执行（含注册广播接收器）
    Note over App: 此刻 CommandBroadcastReceiver 才生效，可收指令

    Note over App,DVM: === 壳代码开始运行 ===
    App->>DVM: 壳读自身加密 dex（文件层是密文）
    App->>DVM: 解密出真实 DEX 字节
    App->>DVM: DexFile.openDexFileNative(realDexPath,...)
    DVM-->>App: 返回 mCookie（真实 DEX 的句柄）
    Note over Coll: afterHookedMethod 触发！<br/>dynLoadedDexInfo.put(realDexPath, mCookie)
    App->>DVM: 壳调用真实业务类 → Dalvik 执行真实字节码

    Note over U: 时机到了：真实 DEX 已加载、mCookie 已记录
    U->>Dev: am broadcast dump_dexinfo
    Dev->>App: 广播命中本进程
    App->>Coll: dumpDexFileInfo()
    Coll-->>App: 遍历 dynLoadedDexInfo + PathClassLoader.dexElements
    App-->>U: logcat: filepath/mCookie 清单
    U->>Dev: am broadcast dump_class(realDexPath)
    App->>Coll: dumpLoadableClass → Dalvik getClassNameList(mCookie)
    App-->>U: logcat: 真实类名清单
    U->>Dev: am broadcast backsmali(realDexPath)
    App->>Coll: backsmaliDexFile → getCookie → MemoryBackSmali
    Coll->>DVM: getHeaderItemPtr(mCookie) 读各 section 指针
    Coll->>DVM: MemoryReader.readBytes 按指针读内存明文
    Note over Coll: baksmali 8 线程反汇编 → DexFileBuilder 重组
    App-->>U: logcat: the dexfile data save to = .../dexfile.dex
    U->>Dev: adb pull .../files/dexfile.dex
    U->>U: jadx 打开 → 读到真实代码 ✅
```

## 五个关键时机点

时间线上有五个决定成败的时机，记牢它们，操作就不会乱。

### 时机 1：handleLoadPackage —— hook 注册窗口

`ReverseXposedModule.handleLoadPackage` 在目标进程刚 fork、**任何 App 代码执行之前**就被 Xposed 调用。ZjDroid 在这里完成三件事：

```java
// ReverseXposedModule.java
DexFileInfoCollecter.getInstance().start();   // hook openDexFileNative
LuaScriptInvoker.getInstance().start();        // hook findLibrary
ApiMonitorHookManager.getInstance().startMonitor(); // hook 17 类 API
```

这意味着：**目标 App 后续发生的每一次 `openDexFileNative` 调用，都已经在 ZjDroid 的监控之下**。这是脱壳能成立的基石——hook 必须比壳代码先就位。

::: warning 系统应用会被跳过
源码显式跳过 `FLAG_SYSTEM | FLAG_UPDATED_SYSTEM_APP`，且跳过 ZjDroid 自身包名 `com.android.reverse`。所以系统进程、ZjDroid 自己不会被注入。
:::

### 时机 2：Application.onCreate 之后 —— 指令通道才打通

`CommandBroadcastReceiver` 不是在 `handleLoadPackage` 就注册的，而是在 `Application.onCreate` **之后**通过 hook 该方法注册：

```java
// ModuleContext.ApplicationOnCreateHook.afterHookedMethod
if (!HAS_REGISTER_LISENER) {
    fristApplication = (Application) param.thisObject;
    fristApplication.registerReceiver(new CommandBroadcastReceiver(), filter);
    HAS_REGISTER_LISENER = true;
}
```

所以**你在 App 的 Application.onCreate 执行完之前发广播，是收不到的**。这是"发了指令没反应"的最常见原因之一。安全做法：等 App 主界面出来、或者看到 `zjdroid-shell-<包名>` tag 里出现 `the package = xxx has hook` 日志后再发指令。

### 时机 3：openDexFileNative 返回 —— mCookie 落袋（脱壳的生命线）

这是整条链路最关键的一刻。壳代码加载真实 DEX 时必然调用 `DexFile.openDexFileNative`，它的返回值就是 `mCookie`。ZjDroid 的 `afterHookedMethod` 在它返回的瞬间记录映射：

```java
// DexFileInfoCollecter.java
public void afterHookedMethod(HookParam param) {
    String dexPath = (String) param.args[0];
    int mCookie = (Integer) param.getResult();
    if (mCookie != 0) {
        dynLoadedDexInfo.put(dexPath, new DexFileInfo(dexPath, mCookie));
    }
}
```

**为什么必须在 after 而不是 before？** 因为 `mCookie` 是方法的**返回值**，执行前还不存在。这一行 `param.getResult()` 拿到的就是 Dalvik 刚刚生成的句柄。

::: danger 这是"等真实 DEX 加载完"的判据
`the cookie is not right` 这条报错，意思就是 `getCookie(dexPath)` 在 `dynLoadedDexInfo` 里没找到、在 `PathClassLoader.dexElements` 里也没找到匹配的 `mFileName`。根因几乎总是**真实 DEX 还没被加载**（壳还没跑到那一步）。对策：多触发几次 App 的核心功能（点登录、打开主界面），让壳把真实 DEX 加载出来，再重发指令。
:::

#### 补充：defineClassNative 这第二个 mCookie 相关 hook

ZjDroid 在 `start()` 里注册了**两个**与 mCookie 相关的 hook，职责不同（注意：这里说的是 hook 注册，与 [脱壳全链路原理](./unpacking-pipeline) 里讲的"mCookie 两种获取来源"——hook 捕获 vs 反射挖取——是不同视角）：

```mermaid
flowchart LR
    subgraph H1["路径①：openDexFileNative（捕获）"]
        A1["afterHookedMethod"] -->|args[0]=dexPath<br/>getResult()=mCookie| B1["dynLoadedDexInfo.put<br/>dexPath → mCookie"]
    end
    subgraph H2["路径②：defineClassNative（关联）"]
        A2["afterHookedMethod"] -->|args[2]=mCookie<br/>args[1]=ClassLoader| B2["setDefineClassLoader<br/>mCookie → ClassLoader"]
    end
    B1 -.->|"后续 dump_class 按路径查 cookie"| USE["getCookie(dexPath)"]
    B2 -.->|"补充：记录谁加载了它"| USE2["defineClassLoader 字段"]
```

`defineClassNative(name, loader, cookie)` 是 Dalvik 定义类时的 native 入口，它的第三个参数就是 mCookie。ZjDroid 在这里**不是再捕获一次 mCookie**，而是把已捕获的 mCookie 与实际用它加载类的 `ClassLoader` 关联起来（`DexFileInfo.defineClassLoader` 字段）。这条路径的价值在分析阶段：能回答"某个 ClassLoader 加载了哪个 DEX"，对多 ClassLoader 加固（插件化、热修复框架）尤其有用。日常单 DEX 脱壳主要靠路径①，路径②是补充。

::: tip 源码核对
两个 hook 均在 [`DexFileInfoCollecter.start()`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/com/android/reverse/collecter/DexFileInfoCollecter.java#L46) 注册：`openDexFileNative`（L46）捕获、`defineClassNative`（L67）关联、`findLibrary`（L87）记录 so 路径。
:::

### 时机 4：发 dump_dexinfo —— 在正确的 dexpath 上做决策

拿到 mCookie 列表后，要判断哪个是真实 DEX。`dumpDexFileInfo` 同时遍历两条来源：

```java
// DexFileInfoCollecter.dumpDexFileInfo
HashMap<String, DexFileInfo> dexs = new HashMap<>(dynLoadedDexInfo);  // 动态加载的
// 再追加遍历 PathClassLoader.pathList.dexElements 里的主 DEX
```

判断真实 DEX 的经验：

| 特征 | 壳 DEX | 真实 DEX |
|------|--------|---------|
| 路径位置 | `/data/app/xxx/base.apk` 主 DEX | `/data/data/包名/files/...` 或 `/data/dalvik-cache/...` 动态释放 |
| 类名（用 dump_class 看） | 少量、强混淆（`a.a.a`、`b.c`） | 业务类名（`com.target.LoginActivity`） |
| 体积 | 小 | 通常更大 |
| mCookie 来源 | 主 DEX，走 dexElements 反射 | 走 openDexFileNative hook 捕获 |

拿不准时，用 `dump_class` 看类名是最稳的判据。

### 时机 5：backsmali 完成 —— 产物就绪

`backsmali` 是耗时操作（README 原话"运行较忙"），在目标进程内跑完整反汇编+重组。日志会分阶段输出：

```
start disassemble the mCookie 12345678
end disassemble the mCookie: cost time = 12s
start build the smali files to dex
end build the smali files to dex: cost time = 5s
the dexfile data save to = /data/data/com.target/files/dexfile.dex
```

**只有看到最后那行 `the dexfile data save to = ...`，产物才算就绪**。在此之前 `adb pull` 会拿到不完整的文件。耐心等。

## 🧭 操作决策树

把上面的时机点浓缩成一棵可直接照做的决策树：

```mermaid
flowchart TD
    START["App 已启动，主界面可见"] --> WAIT["等 logcat 出现<br/>'the package = xxx has hook'"]
    WAIT --> D1["发 dump_dexinfo"]
    D1 --> D2{"日志里有动态加载的 DEX？<br/>（路径在 files/ 或 dalvik-cache）"}
    D2 -->|否| TRIG["多操作 App 核心功能<br/>触发壳加载真实 DEX，再回 D1"]
    D2 -->|是| D3["对每个可疑 DEX 发 dump_class"]
    D3 --> D4{"类名是业务类？"}
    D4 -->|否，全是混淆| NEXT["换下一个 DEX 回 D3"]
    D4 -->|是| FOUND["定位到真实 DEX 的 dexpath"]
    FOUND --> CHOOSE{"选哪条脱壳路径？"}
    CHOOSE -->|"要可直接 jadx 阅读"| BS["发 backsmali(dexpath)"]
    CHOOSE -->|"要快、回 PC 再处理"| DF["发 dump_dexfile(dexpath)"]
    BS --> WAIT2["等 'the dexfile data save to' 日志"]
    DF --> WAIT2
    WAIT2 --> PULL["adb pull 产物"]
    PULL --> JADX["jadx / baksmali 阅读 ✅"]
```

## 两条脱壳路径的产物对比

| 路径 | 指令 | 产物文件 | 产物格式 | 后续处理 |
|------|------|---------|---------|---------|
| 重组 | `backsmali` | `files/dexfile.dex` | 标准 DEX（已 deodex） | 直接拖进 jadx |
| 直出 | `dump_dexfile` | `files/dexdump.odex` | odex（含 Dalvik 内联优化） | PC 上用 baksmali 带 `deodex` 再处理 |

源码里的产物路径是硬编码的：

```java
// BackSmaliCommandHandler
String filename = ".../files/dexfile.dex";
// DumpDexFileCommandHandler
String filename = ".../files/dexdump.odex";
```

所以两次脱壳不会互相覆盖文件名，但**同一路径重复执行会覆盖上一次的产物**——多次脱不同 DEX 时记得每次 pull 完改名。

## 真实日志样本（端到端）

一次成功的脱壳，`zjdroid-shell-<包名>` tag 下大概长这样（关键行）：

```
the package = com.target has hook            # 时机1：hook 就位
the app target id = 12345                    # 目标 PID，后续指令要用
[App 运行一段时间，壳加载真实 DEX...]
# 此时 openDexFileNative 的 afterHookedMethod 已静默记录 mCookie

[分析者发 dump_dexinfo]
the cmd = dump_dexinfo
The DexFile Infomation ->
filepath:/data/app/com.target-1/base.apk mCookie:12345678        # 主DEX（壳）
filepath:/data/data/com.target/files/real.dex mCookie:87654321    # 真实DEX ✅
End DexFile Infomation

[分析者发 dump_class，dexpath=/data/data/com.target/files/real.dex]
the cmd = dump_class
Start Loadable ClassName ->
ClassName = com.target.LoginActivity
ClassName = com.target.network.ApiClient
...
End Loadable ClassName

[分析者发 backsmali，dexpath=/data/data/com.target/files/real.dex]
the cmd = backsmali
start disassemble the mCookie 87654321
end disassemble the mCookie: cost time = 12s
start build the smali files to dex
end build the smali files to dex: cost time = 5s
the dexfile data save to = /data/data/com.target/files/dexfile.dex  # 产物就绪
```

## 常见失败与对策

| 现象 | 根因 | 对策 |
|------|------|------|
| 发指令无任何日志 | App 的 onCreate 还没跑完，广播接收器未注册 | 等 App 主界面可见、看到 `has hook` 日志后再发 |
| `the cmd is invalid` | JSON 格式错或 action 名拼错 | 检查 `--es cmd` 的 JSON 引号转义 |
| `the cookie is not right` | 真实 DEX 尚未加载，mCookie 未捕获 | 多操作 App 触发加载，重发 `dump_dexinfo` 确认 |
| `Can't find class loaded by the dex` | dexpath 拼错或该 DEX 未加载 | 核对 `dump_dexinfo` 输出的路径，逐字符复制 |
| 产物 jadx 打开空白 | 脱到的是壳 DEX | 用 `dump_class` 重新定位真实 DEX |
| `backsmali` 卡住很久 | App 大、设备慢 | 正常，等 `cost time` 日志；别在中间 pull |
| 重复脱壳覆盖了上次产物 | 同一路径文件名固定 | 每次 pull 后改名再脱下一个 |

## 多 DEX 加固的时序特点

部分加固把真实代码拆成多个 DEX，**按需加载**（用到某模块才 `openDexFileNative` 对应 DEX）。这种情况下：

- 第一次 `dump_dexinfo` 可能只看到部分真实 DEX；
- 必须把 App 的各个功能模块都点一遍，触发每个 DEX 的加载；
- 每次触发后 mCookie 才进入 `dynLoadedDexInfo`；
- 多个真实 DEX 要分别 `backsmali`，分别 pull 改名，最后在 PC 上合并分析。

这是为什么脱壳有时要"反复操作 App"——不是玄学，是**让壳把所有真实 DEX 都加载一遍，给 hook 足够的捕获时机**。

## 📎 交叉链接

- 六环节原理拆解 → [脱壳全链路原理](./unpacking-pipeline)
- mCookie 的内存含义 → [DEX 在内存中的结构与 mCookie 原理](./dex-in-memory)
- 注入生命周期 → [注入生命周期](./injection-lifecycle)
- 指令分发细节 → [指令流转与分发](./command-flow)
- 功能用法 → [BackSmali 脱壳](../features/backsmali)、[DEX 内存 Dump](../features/dex-dump)
- 命令速查 → [命令总览](../reference/commands)

## 小结

脱壳不是"发一条指令就完事"，而是一场**时序配合**：hook 必须比壳先就位（时机1）、指令通道必须等 onCreate 之后才通（时机2）、mCookie 必须等真实 DEX 加载后才落袋（时机3）、真实 DEX 必须靠 dump_class 鉴别（时机4）、产物必须等 `save to` 日志才算就绪（时机5）。把这五个时机和决策树记牢，面对任何加固 App 都能从容地一步步把真实代码掏出来。
