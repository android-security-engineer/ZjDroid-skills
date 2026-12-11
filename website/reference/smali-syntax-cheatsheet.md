---
title: smali 语法速查
---

# 📝 smali 语法速查

ZjDroid 脱壳后拿到 dex，用 baksmali 反汇编成 smali。本页是**读 smali 的语法速查**——不教你写 smali，教你**看懂**反汇编出来的 smali，定位业务逻辑。

## 🏗️ 基本结构

一个 smali 文件对应一个类：

```smali
.class public Lcom/example/Foo;       # 类声明（L开头;结尾）
.super Ljava/lang/Object;              # 父类
.sourceFile "Foo.java"                 # 源文件名

# 直接方法（类里定义的方法）
.method public constructor <init>()V
    .registers 2                       # 该方法用 2 个寄存器
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

# 虚方法
.method public bar(Ljava/lang/String;)V
    ...
.end method
```

## 🏷️ 类型描述符

smali 用 JVM 类型描述符，不是 Java 写法：

| smali | Java | 含义 |
|-------|------|------|
| `V` | void | 无返回值 |
| `Z` | boolean | 布尔 |
| `B` | byte | 字节 |
| `S` | short | 短整 |
| `C` | char | 字符 |
| `I` | int | 整数 |
| `J` | long | 长整（占 2 寄存器） |
| `F` | float | 单精度 |
| `D` | double | 双精度（占 2 寄存器） |
| `Ljava/lang/String;` | String | 对象类型（L开头;结尾） |
| `[I` | int[] | 数组（[前缀） |
| `[[B` | byte[][] | 二维数组 |

## 🔢 寄存器

Dalvik 是寄存器机。方法里 `.registers N` 声明总寄存器数：

```smali
.method public foo(II)V
    .registers 4          # 4 个寄存器：v0,v1（局部）+ p0,p1,p2（参数）
    # p0 = this，p1 = 第一个 int 参数，p2 = 第二个 int 参数
    add-int v0, p1, p2    # v0 = p1 + p2
    return-void
.end method
```

| 寄存器 | 含义 |
|--------|------|
| `v0,v1,...` | 局部寄存器 |
| `p0` | this（实例方法） |
| `p1,p2,...` | 参数 |

::: tip v 和 p 的关系
`p0` 实际就是 `vN`（N=registers-参数数）。baksmali 用 p 前缀让参数更醒目。
:::

## ⚙️ 常用指令

### 移动与赋值

| 指令 | 含义 |
|------|------|
| `move v0, v1` | v0 = v1（int） |
| `move-object v0, v1` | v0 = v1（对象引用） |
| `move-result v0` | v0 = 上一条调用的返回值 |
| `move-result-object v0` | v0 = 上一条调用的返回对象 |
| `const/4 v0, 0x1` | v0 = 1 |
| `const-string v0, "hello"` | v0 = "hello" |

### 调用

| 指令 | 含义 |
|------|------|
| `invoke-virtual {p0, p1}, Lcom/Foo;->bar(Ljava/lang/String;)V` | 调实例方法 |
| `invoke-direct {p0}, Lcom/Foo;-><init>()V` | 调直接方法（构造/private） |
| `invoke-static {}, Lcom/Foo;->getInstance()Lcom/Foo;` | 调静态方法 |
| `invoke-super {p0}, Ljava/lang/Object;->toString()Ljava/lang/String;` | 调父类方法 |
| `invoke-interface {p0}, Ljava/lang/Runnable;->run()V` | 调接口方法 |

调用格式：`invoke-* {寄存器列表}, 类引用->方法名(参数描述符)返回描述符`

### 分支与返回

| 指令 | 含义 |
|------|------|
| `return-void` | 返回 void |
| `return v0` | 返回 int |
| `return-object v0` | 返回对象 |
| `if-eqz v0, :cond_0` | if (v0 == 0) goto :cond_0 |
| `if-nez v0, :cond_0` | if (v0 != 0) goto :cond_0 |
| `goto :cond_0` | 无条件跳转 |
| `:cond_0` | 标签 |

### 字段访问

| 指令 | 含义 |
|------|------|
| `iget v0, p0, Lcom/Foo;->mField:I` | 读实例字段 |
| `iput v0, p0, Lcom/Foo;->mField:I` | 写实例字段 |
| `sget v0, Lcom/Foo;->sField:I` | 读静态字段 |
| `sput v0, Lcom/Foo;->sField:I` | 写静态字段 |

## 🛡️ 异常处理

```smali
:try_start_0
    invoke-virtual {p0}, Lcom/Foo;-> risky()V
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    return-void

    :catch_0
    move-exception v0
    invoke-virtual {v0}, Ljava/lang/Exception;->printStackTrace()V
    return-void
```

## 🔍 阅读策略：定位业务逻辑

```mermaid
flowchart LR
    SMALI["拿到 smali 文件"] --> C["先看 .class/.super<br/>确认是哪个类"]
    C --> M["找业务方法名<br/>(.method 后的名)"]
    M --> R["看 .registers + 参数<br/>了解签名"]
    R --> I["逐条读指令<br/>(invoke/const/if)"]
    I --> F["对照 API 监控日志<br/>确认运行时是否触发"]
```

::: tip 配合 jadx
smali 看字节码细节，jadx 看 Java 伪代码更直观。脱壳后建议**两个都开**：jadx 快速理解逻辑，smali 确认具体指令。
:::

## 📎 相关

- 脱壳拿到 dex → [端到端脱壳实战走查](../features/unpacking-walkthrough)
- 反汇编原理 → [Adaptors 包](../internals/baksmali/adaptors-overview)
- 完整指令集 → [Dalvik bytecode](https://source.android.com/devices/tech/dalvik/dalvik-bytecode)

## 📌 小结

| 要点 | 说明 |
|------|------|
| 类型描述符 | V/Z/B/S/C/I/J/F/D + L对象; + [数组 |
| 寄存器 | v 局部 + p0=this/p1+参数 |
| 调用 | invoke-virtual/direct/static/super/interface |
| 阅读 | 先类声明→方法名→签名→逐指令 |
