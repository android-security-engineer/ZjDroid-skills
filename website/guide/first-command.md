---
title: 发送第一条指令
order: 2
---

# 🚀 发送第一条指令

ZjDroid 所有操作都通过一条广播指令驱动。我们来发第一条：获取目标 App 当前加载的 DEX 信息（`dump_dexinfo`）——这是脱壳的第一步，也是验证"整条链路通了"的最佳试金石。

## 🔄 dump_dexinfo 端到端时序

```mermaid
sequenceDiagram
    autonumber
    participant PC as PC（adb）
    participant BR as CommandBroadcastReceiver
    participant P as CommandHandlerParser
    participant H as DumpDexInfoCommandHandler
    participant LC as logcat

    PC->>BR: am broadcast -a com.zjdroid.invoke<br/>--ei target PID --es cmd {"action":"dump_dexinfo"}
    BR->>BR: 校验 target PID == 本进程 PID
    BR->>P: parserCommand(cmd JSON)
    P->>P: action == "dump_dexinfo"
    P->>H: new DumpDexInfoCommandHandler()
    H-->>BR: handler
    BR->>H: 新线程 doAction()
    H->>H: 遍历 DexFileInfoCollecter<br/>收集各 DEX 路径 + mCookie
    H->>LC: Logger.log("filepath:... mCookie:...")<br/>tag: zjdroid-shell-{包名}
    LC-->>PC: adb logcat -s zjdroid-shell-*
```

## 📋 指令通用格式

```bash
adb shell am broadcast \
  -a com.zjdroid.invoke \
  --ei target <目标进程PID> \
  --es cmd '{"action":"<动作>"}'
```

| 参数 | 含义 |
|------|------|
| `-a com.zjdroid.invoke` | 广播的 action，ZjDroid 监听的就是它 |
| `--ei target <PID>` | 目标进程的 PID（整数 extra） |
| `--es cmd '{...}'` | 一条 JSON 字符串 extra，描述具体要做什么 |

::: tip JSON 引号转义
`cmd` 的 JSON 用**单引号**包起来，内部用**双引号**，这样 bash 不会干扰。Windows cmd 下单引号不行，要用 `\"` 转义或改用 PowerShell。推荐在 bash（Git Bash/WSL）下操作。
:::

## 🔎 获取目标 PID

```bash
adb shell pidof com.example.target
# 或
adb shell ps | grep com.example.target
```

输出一个数字，例如 `12345`，就是 `target` 的值。

::: warning App 必须正在运行
`pidof` 拿不到 PID，说明 App 没在跑或已退出。先 `adb shell am start -n com.example.target/.MainActivity` 启动它，再查 PID。而且要等 App 主界面出来（确保 `Application.onCreate` 已执行，广播接收器已注册）。
:::

## 🎯 端到端 Demo：从启动到看到结果

下面是一段可照抄的完整流程，假设目标包名 `com.example.target`：

```bash
# 1. 启动目标 App
adb shell am start -n com.example.target/.MainActivity

# 2. 等 2 秒让 App 起来（onCreate 跑完）
sleep 2

# 3. 查 PID
PID=$(adb shell pidof com.example.target)
echo "目标 PID = $PID"

# 4. 一边开 logcat 监听，一边发指令（后台跑 logcat）
adb shell logcat -s zjdroid-shell-com.example.target &
LOGCAT_PID=$!

# 5. 发 dump_dexinfo
adb shell am broadcast -a com.zjdroid.invoke \
  --ei target $PID \
  --es cmd '{"action":"dump_dexinfo"}'

# 6. 等 1 秒让日志输出
sleep 1

# 7. 停掉 logcat
kill $LOGCAT_PID
```

预期输出长这样：

```
the package = com.example.target has hook
the app target id = 12345
the cmd = dump_dexinfo
The DexFile Infomation ->
filepath:/data/app/com.example.target-1/base.apk mCookie:12345678
End DexFile Infomation
```

看到 `filepath` 和 `mCookie` 行，就说明**整条链路完全打通**：注入生效、广播收到、指令解析、handler 执行、日志回传。这一步通了，后面所有指令都只是换个 `action` 的事。

## 🧩 接收端做了什么

ZjDroid 在目标进程里的 [`CommandBroadcastReceiver`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/com/android/reverse/mod/CommandBroadcastReceiver.java) 收到广播后：

```java
public void onReceive(final Context arg0, Intent arg1) {
    if (INTENT_ACTION.equals(arg1.getAction())) {
        int pid = arg1.getIntExtra(TARGET_KEY, 0);
        if (pid == android.os.Process.myPid()) {     // 只处理发给本进程的指令
            String cmd = arg1.getStringExtra(COMMAND_NAME_KEY);
            final CommandHandler handler = CommandHandlerParser.parserCommand(cmd);
            if (handler != null) {
                new Thread(new Runnable() {           // 新线程执行，避免阻塞主线程
                    public void run() { handler.doAction(); }
                }).start();
            }
        }
    }
}
```

两个关键设计：

1. **按 PID 路由** 🔀：广播是全局的，但接收器会比较 `target` 和自己的 PID，只有匹配才执行——避免每个被注入的进程都响应同一条指令。
2. **新线程执行** 🧵：脱壳、dump 是耗时操作，放主线程会 ANR，因此 `handler.doAction()` 在新线程跑。这也意味着**广播命令立即返回，真正结果要靠 logcat 异步查看**。

## 🧭 指令解析

JSON 里的 `action` 字段决定执行哪个 handler。[`CommandHandlerParser`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/com/android/reverse/request/CommandHandlerParser.java) 是一个 if-else 分发器：

```java
String action = jsoncmd.getString("action");
if ("dump_dexinfo".equals(action))      handler = new DumpDexInfoCommandHandler();
else if ("dump_dexfile".equals(action)) handler = new DumpDexFileCommandHandler(dexpath);
else if ("backsmali".equals(action))    handler = new BackSmaliCommandHandler(dexpath);
else if ("dump_class".equals(action))   handler = new DumpClassCommandHandler(dexpath);
else if ("dump_heap".equals(action))    handler = new DumpHeapCommandHandler();
else if ("invoke".equals(action))       handler = new InvokeScriptCommandHandler(filepath, ScriptType.FILETYPE);
else if ("dump_mem".equals(action))     handler = new DumpMemCommandHandler(start, length);
```

所有指令详见 [命令总览](../reference/commands)。

## 🆘 第一次失败？排查清单

| 现象 | 排查方向 |
|------|---------|
| 发广播后 `the cmd is invalid` | JSON 格式错；检查单/双引号、action 拼写 |
| logcat 完全没输出 | App 没起来 / onCreate 没跑完 / 包名拼错 / ZjDroid 模块没启用 / 没软重启 |
| 有 `has hook` 但没有 dexinfo 输出 | `target` PID 填错（不是这个进程的 PID） |
| `the cookie is not right`（后续步骤） | 真实 DEX 还没加载，多操作 App 触发加载 |

::: tip 两个 tag 都开起来
调试时建议同时开两个 logcat 窗口：`zjdroid-shell-<包名>`（指令结果）和 `zjdroid-apimonitor-<包名>`（API 监控），能同时看到"指令在执行"和"App 在做什么"。
:::

---

下一条：[查看执行结果](./view-results)。
