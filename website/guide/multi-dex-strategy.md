---
title: 多 DEX 脱壳策略
---

# 🧩 多 DEX 脱壳策略

加固 App 常把业务拆成多个 DEX，运行时按需解密加载。`dump_dexinfo` 一次能列出多个，但 `backsmali`/`dump_dexfile` 一次只脱一个。本篇讲怎么系统地把多个 DEX 全部脱出来、不遗漏、不覆盖。

## 📦 多 DEX 的来源

```mermaid
flowchart TD
    APK["APK 内 classes.dex<br/>(壳代码)"] -->|"App 启动"| SHELL["壳运行<br/>解密隐藏 DEX"]
    SHELL --> H1["hidden1.dex → 内存"]
    SHELL --> H2["hidden2.dex → 内存"]
    SHELL --> H3["hidden3.dex → 内存"]
    H1 & H2 & H3 -->|"dump_dexinfo<br/>列出全部"| LIST["mCookie 清单"]
    LIST -->|"逐个 backsmali<br/>每次只脱一个"| OUT1["dexfile-1.dex"] & OUT2["dexfile-2.dex"] & OUT3["dexfile-3.dex"]
```

关键限制：
- `backsmali` 每次覆盖同一个 `dexfile.dex` → 脱一个必须立刻改名
- DEX 可能**延迟加载**（进更深界面才加载）→ 一次 dump_dexinfo 不一定全

## 📸 策略一：快照式——一次列全，逐个脱

适合 DEX 在启动时就全部加载的情况。

```bash
PKG=com.example.protected
PID=$(adb shell pidof $PKG)

# 1. 一次列全
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd '{"action":"dump_dexinfo"}'
adb shell logcat -d -s zjdroid-shell-$PKG | grep "filepath" > /tmp/dexlist.txt
cat /tmp/dexlist.txt
```

输出形如：
```
filepath:/data/app/.../base.apk mCookie:87654321
filepath:/data/data/.../hidden1.dex mCookie:87654322
filepath:/data/data/.../hidden2.dex mCookie:87654323
```

```bash
# 2. 逐个脱（跳过 base.apk 壳代码）
i=1
while read line; do
  path=$(echo "$line" | sed 's/.*filepath://;s/ mCookie.*//')
  case "$path" in *base.apk) continue ;; esac   # 跳过壳
  adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
    --es cmd "{\"action\":\"backsmali\",\"dexpath\":\"$path\"}"
  sleep 15   # 等 backsmali 跑完（看 logcat save to）
  adb shell su -c "cp /data/data/$PKG/files/dexfile.dex /sdcard/dexfile-$i.dex"
  adb pull /sdcard/dexfile-$i.dex ./
  i=$((i+1))
done < /tmp/dexlist.txt
```

## 🕐 策略二：渐进式——边操作边 dump

DEX 延迟加载时（进某功能才解密），需要在每个关键时机 dump_dexinfo：

```mermaid
flowchart TD
    A["启动 App"] --> D1["dump_dexinfo #1<br/>拿到初始 DEX"]
    D1 --> B["进入登录页"]
    B --> D2["dump_dexinfo #2<br/>可能多出登录 DEX"]
    D2 --> C["进入主功能"]
    C --> D3["dump_dexinfo #3<br/>可能多出业务 DEX"]
    D3 --> END["对比三次清单<br/>取并集"]
```

```bash
# 每次操作后 dump，记录新出现的 mCookie
for stage in "启动" "登录" "主功能"; do
  adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
    --es cmd '{"action":"dump_dexinfo"}'
  adb shell logcat -d -s zjdroid-shell-$PKG | grep "mCookie" > "/tmp/dex-$stage.txt"
  # 手动操作 App 到下一阶段
done

# 取并集去重
cat /tmp/dex-*.txt | sort -u
```

## 💾 策略三：大 DEX 用 dump_dexfile 省 OOM

某些 DEX 太大，backsmali 跑反汇编会 OOM 崩 App。改用 `dump_dexfile`（只 memcpy 不反汇编）：

```bash
# 大 DEX：快取 odex，回 PC 反编译
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd "{\"action\":\"dump_dexfile\",\"dexpath\":\"$path\"}"
adb shell su -c "cp /data/data/$PKG/files/dexdump.odex /sdcard/"
adb pull /sdcard/dexdump.odex ./big.odex

# PC 上用 baksmali deodex 后再读
baksmali deodex big.odex -o smali_out/
```

详见 [DEX 内存 Dump](../features/dex-dump)。

## 🏷️ 避免覆盖的命名规范

| 脱法 | 产物名（覆盖） | 建议 |
|------|---------------|------|
| backsmali | `dexfile.dex` | pull 后立即改名 `dex-{序号}.dex` |
| dump_dexfile | `dexdump.odex` | pull 后立即改名 `odex-{序号}.odex` |

## 🔎 定位业务 DEX 的技巧

多个 DEX 不知哪个是业务逻辑。用 `dump_class` 看类名：

```bash
adb shell am broadcast -a com.zjdroid.invoke --ei target $PID \
  --es cmd "{\"action\":\"dump_class\",\"dexpath\":\"$path\"}"
```

| 类名特征 | 判定 |
|---------|------|
| `Lcom/example/LoginActivity;` 业务类 | ✅ 优先脱 |
| `La/a/b/c;` 混淆短名 | 可能是混淆业务，结合脱后看 |
| 壳 SDK 包名 | ❌ 跳过 |

## 📎 相关

- 基础脱壳流程 → [端到端脱壳实战走查](../features/unpacking-walkthrough)
- dump_class 用法 → [类信息枚举](../features/dump-class)
- dump_dexfile vs backsmali → [DEX 内存 Dump](../features/dex-dump)
- 日志行规约 → [日志格式规约](../reference/log-format)

## 📌 小结

| 场景 | 策略 |
|------|------|
| DEX 启动时全加载 | 快照式：一次列全逐个脱 |
| DEX 延迟加载 | 渐进式：每阶段 dump 取并集 |
| 单个 DEX 太大 | dump_dexfile 省 OOM |
| 防覆盖 | pull 后立即改名加序号 |
