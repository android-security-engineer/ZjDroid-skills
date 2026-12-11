---
title: Constant
order: 6
---

# 📌 Constant

> ZjDroid 全局常量仓库：集中定义工具输出目录名等全局配置常量，避免魔法字符串散落各处。

| 属性 | 值 |
|------|-----|
| **源码路径** | [`src/com/android/reverse/util/Constant.java`](https://github.com/android-security-engineer/ZjDroid-skills/blob/master/src/com/android/reverse/util/Constant.java) |
| **类型** | `public class`（常量类） |
| **所在包** | `com.android.reverse.util` |
| **关键依赖** | 无 |
| **实际被引用** | ❌ 全代码库无引用（死代码，见下） |

## 🎯 职责（设计意图）

`Constant` 的**设计意图**是作为 ZjDroid 的全局配置常量中心：把 `"XAndReverseTool"` 这个输出目录名集中管理，避免魔法字符串散落各处，一处修改全局生效。

## 🔍 关键字段

| 常量 | 值 | 说明 |
|------|-----|------|
| `FILESAVEPATH` | `"XAndReverseTool"` | 设计上用于 ZjDroid 输出文件的根目录名 |

```java
public class Constant {
    public static String FILESAVEPATH = "XAndReverseTool";
}
```

::: danger ⚠️ 重要：这是死代码，实际产物路径不依赖它
经全代码库检索，`Constant.FILESAVEPATH` **没有任何地方引用**——它从未被实际使用。各 CommandHandler 的产物路径用的是 [`ModuleContext.getAppContext().getFilesDir()`](/source/collecter/ModuleContext)，即目标 App 的私有目录 `/data/data/<包名>/files/`，与 `Constant` 无关：

| Handler | 实际产物路径 | 拼接方式 |
|---------|------------|---------|
| `BackSmaliCommandHandler` | `.../files/dexfile.dex` | `getFilesDir()+"/dexfile.dex"` |
| `DumpDexFileCommandHandler` | `.../files/dexdump.odex` | `getFilesDir()+"/dexdump.odex"` |
| `DumpMemCommandHandler` | `.../files/<起始地址>` | `getFilesDir()+"/"+start` |
| `DumpHeapCommandHandler` | `.../files/<PID>.hprof` | `getFilesDir()+"/"+PID+".hprof"` |

所以**不要去 `/sdcard/XAndReverseTool/` 找产物**——产物在目标 App 的 `files/` 目录下。详见 [查看执行结果](/guide/view-results)。
:::

## 🧠 为什么会留下这个死代码

推测是 ZjDroid 早期设计打算把产物写到外部存储 `/sdcard/XAndReverseTool/`（早期 Android 不需要 scoped storage，写 sdcard 很常见），后来改用 App 私有目录 `getFilesDir()`（更安全、无需 sdcard 权限），但 `Constant` 类没删干净，遗留至今。`FILESAVEPATH` 声明为 `public static String`（非 `final`），也说明它本就打算允许运行时修改——典型的"配置常量"写法，只是最终没接上。

::: tip 对二次开发的提示
如果你要二次开发 ZjDroid 并希望产物写到统一的外部目录，可以真正启用这个常量：把各 Handler 里的 `getFilesDir()` 替换成 `Environment.getExternalStorageDirectory()+"/"+Constant.FILESAVEPATH`，并加上 WRITE_EXTERNAL_STORAGE 权限。但要注意 Android 10+ 的 scoped storage 限制。
:::

## 🔗 调用关系（实际）

```mermaid
flowchart LR
    C["Constant.FILESAVEPATH<br/>'XAndReverseTool'"] -.->|"❌ 无引用<br/>死代码"| X["未被任何类使用"]
    M["ModuleContext.getFilesDir()"] --> A["各 CommandHandler<br/>实际产物路径拼接"]
    A --> FS["/data/data/<包名>/files/<br/>dexfile.dex / dexdump.odex / ..."]
```

## 📌 小结

`Constant` 是 ZjDroid 里**最简单也最容易被误读**的类：它看似定义了输出目录，实则是一段死代码——真正的产物路径由 `ModuleContext.getFilesDir()` 决定，落在目标 App 的 `files/` 目录。读源码时看到它，知道"这是个没用上的遗留常量"即可，别被它的名字误导去找 `/sdcard/XAndReverseTool/`。
