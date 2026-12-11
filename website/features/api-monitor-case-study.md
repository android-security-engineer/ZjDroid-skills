---
title: API 监控实战：从日志还原 App 行为画像
---

# API 监控实战：从日志还原 App 行为画像

[敏感 API 监控](./api-monitor) 讲了原理，[API 监控清单](../reference/api-hooks) 列了 17 类方法。但真正上手时，面对 logcat 里刷屏的 `zjdroid-apimonitor-<包名>` 日志，新手往往不知道**怎么从一堆 `Invoke xxx->yyy` 里读出"这个 App 到底干了什么坏事"**。本篇用一个疑似恶意 App 的完整日志流，逐行解读，教你把日志还原成行为画像。

## 监控日志的两种行

先建立基本认知。每条 API 监控日志有两种形态：

**形态 A：框架自动打印的方法签名**（来自 `AbstractBahaviorHookCallBack.beforeHookedMethod`）

```
Invoke android.telephony.SmsManager->sendTextMessage
```

格式固定是 `Invoke <类名>-><方法名>`。这一行告诉你"调了什么方法"，所有 hook 都会有。

**形态 B：子类 `descParam` 打印的参数细节**

```
Send SMS ->
SMS DestNumber:10086
SMS Content:你好
```

这一段告诉你"参数是什么"。不同 hook 的细节行不同，本篇后半有速查表。

读懂画像的核心技巧：**把形态 A 当骨架（时间线上发生了哪些动作），把形态 B 当血肉（每个动作的具体内容）**。

```
            logcat 里的一条 hook 命中
          ┌──────────────────────────────────────┐
          │  形态A：框架自动打印（骨架）          │
          │  Invoke android.telephony.SmsManager │
          │       ->sendTextMessage              │  ← 所有 hook 都有，固定格式
          ├──────────────────────────────────────┤
          │  形态B：descParam 打印（血肉）         │
          │  Send SMS ->                         │  ← 标志行（快速扫这个）
          │  SMS DestNumber:10086                │  ← 字段细节（坐实内容）
          │  SMS Content:你好                    │
          └──────────────────────────────────────┘
              ▼ 阅读策略
   先扫形态A串时间线  →  回头看形态B补细节  →  归并成行为画像
```

## 实战：一个疑似扣费木马的日志流

假设我们用 ZjDroid 监控了一个可疑 App `com.evil.sms`。正常操作 App 几分钟后，`adb logcat -s zjdroid-apimonitor-com.evil.sms` 抓到下面这批日志。我们逐段解读。

```bash
adb shell logcat -s zjdroid-apimonitor-com.evil.sms
```

下面这张图概括了这条日志流如何从"一堆 Invoke 行"逐步被还原成一份行为画像——左列是时间线上滚动的原始日志段，右列是每段对应还原出的行为，最右是最终画像的风险等级：

```mermaid
flowchart LR
    subgraph LOG["📱 logcat: zjdroid-apimonitor-com.evil.sms"]
        L1["① getLine1Number/getAccountsByType/listen"]
        L2["② URL.openConnection + AbstractHttpClient.execute POST"]
        L3["③ SmsManager.sendTextMessage →1066xxxx"]
        L4["④ Runtime.exec → su"]
        L5["⑤ AudioRecord/MediaRecorder + Camera.takePicture"]
        L6["⑥ PackageManager.installPackage → plugin.apk"]
    end
    subgraph BEH["行为还原"]
        B1["偷读隐私：号码/账号/位置"]
        B2["明文上报 imei/phone/loc"]
        B3["偷发扣费短信"]
        B4["探测 root 提权"]
        B5["录音 + 拍照"]
        B6["静默安装后门"]
    end
    subgraph RISK["画像风险等级"]
        R1["中"]
        R2["高"]
        R3["极高"]
        R4["高"]
        R5["高"]
        R6["极高"]
    end
    L1 --> B1 --> R1
    L2 --> B2 --> R2
    L3 --> B3 --> R3
    L4 --> B4 --> R4
    L5 --> B5 --> R5
    L6 --> B6 --> R6
```

> 这条链路的核心：**形态 A（`Invoke 类->方法`）串成时间线，形态 B（标志行+字段细节）补全每个动作的具体内容**，最后归并成右列的行为与风险。下面六段逐段细读。

### 第一段：启动即偷读隐私

```
Invoke android.telephony.TelephonyManager->getLine1Number
Read PhoneNumber ->
Invoke android.accounts.AccountManager->getAccountsByType
Get Account By Type ->
type :com.google
Invoke android.telephony.TelephonyManager->listen
Listen Telephone State Change ->
PhoneStateListener ClassName = com.evil.sms.phone.PhoneSpy
Listen Enent = LISTEN_CELL_LOCATION
```

**解读**：App 一启动就读本机号码（`getLine1Number`）、读 Google 账号（`getAccountsByType("com.google")`）、还注册了一个**自定义的 `PhoneSpy` 监听器**监听基站位置（`LISTEN_CELL_LOCATION`）。

- `getLine1Number` → 偷取本机手机号，这是设备指纹的常见组成；
- `getAccountsByType` → 偷取账号信息；
- `LISTEN_CELL_LOCATION` + 自定义监听器 → **持续追踪用户地理位置**，且用的是 App 自己的类 `com.evil.sms.phone.PhoneSpy`，意图非常可疑。

光这一段就能判定：App 有主动收集隐私的行为。

### 第二段：联网上报

```
Invoke java.net.URL->openConnection
Connect to URL ->
The URL = http://api.evil-track.com/collect
Invoke org.apache.http.impl.client.AbstractHttpClient->execute
Connect to URL ->
HTTP Method : POST
HTTP URL : /collect
Content-Type:application/x-www-form-urlencoded
HTTP POST Content : imei=356938035643809&phone=13800138000&loc=39.9,116.4
Status Code = 200
```

**解读**：App 把第一段偷到的隐私**明文 POST 上报**到 `api.evil-track.com`。

- `URL.openConnection` 先建立连接，`AbstractHttpClient.execute` 真正发请求——两个 hook 都触发了；
- POST body 里赫然有 `imei`、`phone`、`loc`（经纬度），正是上一段偷来的数据；
- `Status Code = 200` 是 `NetWorkHook` 在 `afterHookedMethod` 里打印的返回值，说明上报成功。

注意 `NetWorkHook` 是少数**同时记录请求参数和响应状态码**的 hook——这是 [功能原理](./api-monitor) 里提过的"完整还原一次 HTTP 交互"的价值。

### 第三段：偷发短信（扣费）

```
Invoke android.telephony.SmsManager->sendTextMessage
Send SMS ->
SMS DestNumber:1066xxxx
SMS Content:YZ 8765
```

**解读**：App 偷偷给 `1066xxxx`（典型 SP 计费号码段）发了内容为 `YZ 8765` 的短信。这是**短信扣费木马**的典型行为——给 SP 发一条特定格式短信就会被扣费。

- `sendTextMessage` 的 `args[0]` 是目标号码、`args[2]` 是内容，`SmsManagerHook.descParam` 把这两个关键字段都打出来了；
- 如果是数据短信会走 `sendDataMessage`（内容 Base64 编码输出），长短信走 `sendMultipartTextMessage`（内容拼接输出）。

### 第四段：尝试提权

```
Invoke java.lang.Runtime->exec
Create New Process ->
Command0 = /system/bin/su
```

**解读**：App 尝试执行 `su`——**这是在探测 root**。如果设备已 root，这一步会成功，App 随后可能用 root 权限做更危险的事（静默安装、改系统文件）。

- `RuntimeHook` 把 `exec` 的每个参数都列成 `Command0/Command1/...`；
- 如果是通过 `ProcessBuilder` 启动的进程，`ProcessBuilderHook` 会把命令拼成一行打印（`Command su -c ...`）。

### 第五段：录音 + 拍照

```
Invoke android.media.AudioRecord-><init>
Audio Recording ->
Invoke android.media.MediaRecorder->start
Media Record: Start ->
Save Path: ->/data/data/com.evil.sms/files/voice.amr
Invoke android.hardware.Camera->takePicture
Camera take a picture->
```

**解读**：App **同时录音和拍照**。

- `AudioRecord`（底层录音）和 `MediaRecorder`（高层录音/录像）都可能触发，看 App 用哪套 API；
- `MediaRecorderHook` 会打印保存路径 `voice.amr`——你可以用 `adb pull` 把这个文件拉出来听；
- `CameraHook` 的 `takePicture` 表示拍了静态照片，`setPreviewCallback` 系列表示在持续取预览帧（可能在做实时人脸/二维码检测）。

### 第六段：静默安装

```
Invoke android.app.PackageManager->installPackage
Slient Install APK ->
The APK URL = file:///data/data/com.evil.sms/files/plugin.apk
```

**解读**：App 在**静默安装**另一个 APK `plugin.apk`。

- `PackageManagerHook.installPackage` 正常需要系统权限，App 能调说明要么设备已 root、要么利用了某漏洞；
- 这通常是**木马自我复制/植入后门**的行为——先下个 `plugin.apk`，再静默装上。

## 行为画像汇总

把六段日志浓缩成一份行为画像：

| 行为 | 日志证据 | 风险等级 |
|------|---------|---------|
| 偷读本机号码 | `getLine1Number` | 中 |
| 偷读账号 | `getAccountsByType` | 中 |
| 持续追踪位置 | `listen` + `LISTEN_CELL_LOCATION` + `PhoneSpy` | 高 |
| 明文上报隐私 | `AbstractHttpClient.execute` POST 含 imei/phone/loc | 高 |
| 偷发扣费短信 | `sendTextMessage` → `1066xxxx` | 极高 |
| 探测 root | `Runtime.exec` → `su` | 高 |
| 录音 | `AudioRecord` + `MediaRecorder` → `voice.amr` | 高 |
| 拍照 | `Camera.takePicture` | 高 |
| 静默安装后门 | `PackageManager.installPackage` → `plugin.apk` | 极高 |

这份画像足以支撑一份恶意行为分析报告。而它**全部来自 logcat**，无需脱壳、无需看代码——这就是 ZjDroid API 监控的核心价值：**行为层面的取证，比代码层面更直接**。

## 17 类 Hook 输出格式速查

实战中要快速读懂日志，记住每类 hook 的"标志行"最快。下表按真实 `descParam` 输出整理（`Invoke 类->方法` 那行省略，所有 hook 都有）：

| Hook | 触发方法 | 标志输出行 | 关键信息字段 |
|------|---------|-----------|-------------|
| SmsManagerHook | sendTextMessage | `Send SMS ->` | `SMS DestNumber`、`SMS Content` |
| | sendDataMessage | `Send Data SMS ->` | `SMS DestNumber`、`SMS destinationPort`、`SMS Base64 Content` |
| | sendMultipartTextMessage | `Send Multipart SMS ->` | 拼接后的 `SMS Content` |
| | getAllMessagesFromIcc | `Read SMS From Icc ->` | — |
| TelephonyManagerHook | getLine1Number | `Read PhoneNumber ->` | — |
| | listen | `Listen Telephone State Change ->` | `PhoneStateListener ClassName`、`Listen Enent` |
| NetWorkHook | URL.openConnection | `Connect to URL ->` | `The URL =` |
| | AbstractHttpClient.execute | `Connect to URL ->` | `HTTP Method`、`HTTP URL`、headers、`HTTP POST Content`、`Status Code`（after） |
| ContentResolverHook | query | `Read ContentProvider -> Uri =` | `Query SQL =` |
| | insert | `Insert ContentProvider -> Uri =` | `Insert SQL =` |
| | update | `Update ContentProvider -> uri=` | `Update SQL =` |
| | delete | `Delete ContentProvider -> uri=` | `Delete SQL =` |
| | notifyChange | `Register ContentProvider Change -> Uri =` | `ContentObserver ClassName` |
| AccountManagerHook | getAccounts | `Get Account ->` | — |
| | getAccountsByType | `Get Account By Type ->` | `type :` |
| CameraHook | takePicture | `Camera take a picture->` | — |
| | setPreviewCallback 等 | `Camera setPreview ->` | — |
| AudioRecordHook | AudioRecord init | `Audio Recording ->` | — |
| MediaRecorderHook | start | `Media Record: Start ->` | `Save Path: ->` |
| | stop | `Media Record: Stop ->` | — |
| RuntimeHook | Runtime.exec | `Create New Process ->` | `Command0 =`、`Command1 =`… |
| ProcessBuilderHook | ProcessBuilder.start | `Create New Process ->` | `Command` (整行拼接) |
| ActivityManagerHook | killBackgroundProcesses | `kill packagename =` | — |
| | forceStopPackage | `kill packagename =` | — |
| ActivityThreadHook | handleReceiver | `The Receiver Information:` | — |
| ContextImplHook | registerReceiver | `Register BroatcastReceiver` | `BroatcastReceiver ClassName =`、`Intent Action =` |
| PackageManagerHook | setComponentEnabledSetting | `Set ComponentEnabled ->` | `The Component ClassName:`、`Component New State` |
| | installPackage | `Slient Install APK ->` | `The APK URL =` |
| | deletePackage | `Slient UnInstall APK ->` | `The APK PackageName =` |
| | getInstalledPackages | `Query Installed Apps ->` | — |
| NotificationManagerHook | notify | `Send Notification ->` | — |
| AlarmManagerHook | setImpl | `The Alarm Information:` | `TriggerAtMillis`、`windowMillis`、`intervalMillis`、`The ComponentName` 或 `The Intent Action` |

::: tip 标志行优先扫
logcat 刷得很快时，先只扫"标志行"（如 `Send SMS ->`、`Connect to URL ->`、`Create New Process ->`、`Slient Install APK ->`），快速定位高危行为，再回头细看上下文的字段细节。
:::

## 两个 tag 要分开看

ZjDroid 有两个 logcat tag，别搞混：

| tag | 内容 | 何时有 |
|-----|------|-------|
| `zjdroid-shell-<包名>` | 指令执行结果（脱壳、dump 等的进度和产物路径） | 你发指令后才出现 |
| `zjdroid-apimonitor-<包名>` | API 行为监控日志（本篇讲的） | App 一运行就自动滚动 |

```bash
# 只看行为监控
adb logcat -s zjdroid-apimonitor-com.evil.sms
# 只看指令结果
adb logcat -s zjdroid-shell-com.evil.sms
# 两个都看
adb logcat -s zjdroid-apimonitor-com.evil.sms:D zjdroid-shell-com.evil.sms:D
```

## 实战技巧清单

1. **先操作、后看日志**：API 监控是被动记录，要先让 App"表演"（点各功能、停留、登录），日志才会产生。
2. **关注 `Invoke` 行的类名**：看到 `com.evil.sms.phone.PhoneSpy` 这种自定义类出现在监听器/回调里，几乎一定有问题。
3. **POST body 是金矿**：`NetWorkHook` 抓到的 `HTTP POST Content` 经常直接暴露上报的隐私字段，是取证铁证。
4. **命令执行看 `Command` 行**：`su`、`chmod 777`、`mount` 等出现在 `Runtime.exec`/`ProcessBuilder` 日志里，是提权/破坏信号。
5. **`Save Path` 可追文件**：`MediaRecorderHook` 打印的保存路径，可以 `adb pull` 出来作为物证（录音文件、照片）。
6. **结合脱壳看代码**：日志告诉你"调了 `sendTextMessage`"，脱壳后看代码能告诉你"在哪个类的哪个方法调的、调用条件是什么"——两者互补。

## 📎 交叉链接

- 监控原理 → [敏感 API 监控](./api-monitor)
- 子系统架构 → [API 监控子系统架构](../architecture/api-monitor-arch)
- 完整方法清单 → [API 监控清单](../reference/api-hooks)
- 日志输出机制 → [Logger 源码精讲](../source/util/Logger)

## 🕵️ 拓展：完整的恶意 App 分析

本篇只讲 API 监控一个视角。要把它和**脱壳、hprof 堆取证**串成完整的恶意 App 分析流水线（代码视角×行为视角×堆视角交叉印证），见专门篇：

→ [端到端恶意 App 分析案例](../guide/malware-analysis-walkthrough)

## 小结

API 监控的价值不在"hook 了哪些方法"，而在"能不能从日志里读出 App 的行为故事"。方法很简单：用 `Invoke 类->方法` 当时间线骨架，用各 hook 的标志行（`Send SMS ->`、`Connect to URL ->`、`Create New Process ->`、`Slient Install APK ->` 等）快速定位高危动作，再用字段细节行（号码、URL、POST body、命令参数、保存路径）坐实具体内容。把这条链路走熟，面对任何陌生 App 都能几分钟内画出一份行为风险画像。
