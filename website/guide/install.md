---
title: 安装与启用模块
order: 1
---

# 📦 安装与启用模块

环境就绪后，把 ZjDroid 模块装进设备、在 Xposed 里启用、软重启生效。本章把每一步的细节和坑都讲清。

## 🔄 安装启用流程

```mermaid
flowchart TD
    A["adb install zjdroid.apk"] --> B["打开 Xposed Installer<br/>→ 模块页"]
    B --> C["勾选启用 ZjDroid<br/>（collect runtime information）"]
    C --> D["软重启设备"]
    D --> E["启动目标 App"]
    E --> F["Xposed 注入<br/>ReverseXposedModule.handleLoadPackage"]
    F --> G["hook Application.onCreate 之后<br/>注册 CommandBroadcastReceiver"]
    G --> H["logcat 验证<br/>the package = * has hook"]
```

## 1️⃣ 安装 ZjDroid APK

把编译好的 ZjDroid APK 安装到设备上：

```bash
adb install zjdroid.apk
```

::: tip INSTALL_FAILED_NO_MATCHING_ABIS
如果报这个错，是因为设备/模拟器是 x86，而 ZjDroid 的 native 库（`libdvmnative.so`/`libluajava.so`）只有 `armeabi`。要么换 ARM 设备/模拟器，要么给 x86 模拟器装 ARM 翻译包（Genymotion 的 ARM Translation）。
:::

## 2️⃣ 在 Xposed 中启用模块

1. 打开设备上的 **Xposed Installer**；
2. 进入 **模块**（Modules）页面；
3. 找到 **ZjDroid**（描述为 "collect the runtime information of the applications"），**勾选启用**它；
4. **重启设备**（软重启即可）。

### Xposed 版本与 Android 版本对应

| Android 版本 | Xposed 版本 | 说明 |
|-------------|------------|------|
| 4.4（Dalvik） | Xposed 2.6 ~ 3.1 | **ZjDroid 最佳搭档** |
| 4.4（ART） | 不支持脱壳 | ZjDroid 依赖 Dalvik 结构，ART 不可用 |
| 4.1 ~ 4.3 | Xposed 2.x | 也可用，但功能可能受限 |
| 5.0+ | Xposed 3.1.x（ART 重写版） | 脱壳不可用 |

::: warning ⚠️ 一定要软重启
仅勾选模块不重启，模块不会生效。Xposed Installer 里有"软重启"选项，比重启快；也可 `adb shell su -c "setprop ctl.restart surfaceflinger && setprop ctl.restart zygote"`。
:::

### 验证 Xposed 已激活

进 Xposed Installer 首页，应显示绿色"Xposed Framework version xx is active"。若显示红色未激活，说明 Xposed 没正确刷入，模块也不会生效。

## 3️⃣ 模块的工作方式

ZjDroid 的入口是 [`ReverseXposedModule`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/com/android/reverse/mod/ReverseXposedModule.java)，它实现了 `IXposedHookLoadPackage`。关键逻辑：

```java
public void handleLoadPackage(LoadPackageParam lpparam) throws Throwable {
    // 跳过系统应用
    if (lpparam.appInfo == null ||
        (lpparam.appInfo.flags & (FLAG_SYSTEM | FLAG_UPDATED_SYSTEM_APP)) != 0) {
        return;
    }
    // 只处理第一个 Application，且排除自身
    else if (lpparam.isFirstApplication && !ZJDROID_PACKAGENAME.equals(lpparam.packageName)) {
        Logger.PACKAGENAME = lpparam.packageName;        // 记录目标包名（用于 logcat tag）
        PackageMetaInfo pminfo = PackageMetaInfo.fromXposed(lpparam);
        ModuleContext.getInstance().initModuleContext(pminfo);
        DexFileInfoCollecter.getInstance().start();       // 开始 hook DEX 加载
        LuaScriptInvoker.getInstance().start();           // 准备 Lua 环境
        ApiMonitorHookManager.getInstance().startMonitor(); // 开始 API 监控
    }
}
```

三个要点：

- 🚫 **跳过系统应用**（`FLAG_SYSTEM`），只 hook 第三方 App；
- 🔁 **每个进程只初始化一次**（`isFirstApplication`）；
- 🚫 **排除自身**（`com.android.reverse`），避免 hook 自己。

## 4️⃣ 延迟注册广播接收器

ZjDroid 不是一注入就立即监听广播，而是 hook 了目标 App 的 `Application.onCreate`，**在 `onCreate` 执行后才注册** `CommandBroadcastReceiver`：

```java
// ModuleContext.ApplicationOnCreateHook
public void afterHookedMethod(HookParam param) {
    if (!HAS_REGISTER_LISENER) {
        fristApplication = (Application) param.thisObject;
        IntentFilter filter = new IntentFilter(CommandBroadcastReceiver.INTENT_ACTION);
        fristApplication.registerReceiver(new CommandBroadcastReceiver(), filter);
        HAS_REGISTER_LISENER = true;
    }
}
```

::: tip 💡 为什么延迟到 onCreate 之后
注入时机很早（`handleLoadPackage` 阶段），那时 Application 的 Context 还没完全就绪，无法注册 `BroadcastReceiver`。等 `Application.onCreate` 跑完，Context 已可用，注册才安全。

**实操影响**：你在目标 App 的 `Application.onCreate` 执行**之前**发广播，是收不到的。安全做法是等 App 主界面出来再发指令。
:::

## 5️⃣ 验证模块已生效

启动一个目标 App，然后查看 logcat：

```bash
adb shell logcat -s zjdroid-shell-com.example.target
```

如果看到类似下面的日志，说明 ZjDroid 已成功注入：

```
the package = com.example.target has hook
the app target id = 12345
```

::: danger ❌ 没看到 has hook 日志
排查顺序：
1. Xposed 是否显示"已激活"？
2. ZjDroid 模块是否勾选启用？
3. 设备是否软重启过？
4. 目标 App 是否是第三方 App（非系统应用）？
5. 包名是否拼对（`zjdroid-shell-<包名>` 里的包名要和目标完全一致）？
:::

## 6️⃣ 同时监控多个 App

ZjDroid 对每个被注入的进程独立工作，logcat tag 带包名区分。所以可以同时分析多个 App，只要用各自的包名过滤：

```bash
# 终端 A：看 App1
adb shell logcat -s zjdroid-shell-com.app1
# 终端 B：看 App2
adb shell logcat -s zjdroid-shell-com.app2
```

发指令时用各自的 PID 路由即可，互不干扰。

---

模块就绪后，进入 [发送第一条指令](./first-command)。
