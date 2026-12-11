# ZjDroid Agent 自动化安装与调用方案 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: `superpowers:subagent-driven-development`
> Steps use checkbox (`- [ ]` syntax.

**Goal:** 让 AI Agent 无需人工介入即可：① 直接从 GitHub Release 下载**预编译**的 ZjDroid APK（由 CI 提前构建，无需 Agent 本地配 JDK/Android SDK）；② 在已 root + Xposed 框架的设备上安装并启用模块；③ 通过一套可编程 SDK（Python）发送命令、轮询 logcat、解析结果，完成"脱壳 / dump / API 监控"全流程。

**Architecture:** 构建在 CI 侧一次性完成：push/tag 触发 `.github/workflows/build-apk.yml` → 用 `android-actions/setup-android` 装 SDK platform 18 + AGP 7.4 编译旧 Eclipse/Ant 源码 → `actions/upload-release-action` 把 `zjdroid-release.apk` 发到 GitHub Release（按 tag 版本）。Agent 运行时只做 `gh release download` 拿预编译 APK，不再本地构建。安装层 `install.sh` 优先 `gh release download`，失败才 fallback 到本地 `./gradlew`（开发场景）。调用层：Agent PC 调 Python SDK → SDK 拼 `adb shell am broadcast -a com.zjdroid.invoke --ei target <PID> --es cmd '<JSON>'` → 目标进程 `CommandBroadcastReceiver`（`src/com/android/reverse/mod/CommandBroadcastReceiver.java`）匹配 PID 后交 `CommandHandlerParser` 路由 → 结果走 logcat（`zjdroid-shell-{pkg}`）→ SDK 后台流式读取+过滤返回。

**Tech Stack:** GitHub Actions（ubuntu-22.04, android-actions/setup-android@v3, AGP 7.4.2/Gradle 7.5.1, actions/upload-release-action@v4）, Python 3.10+, gh CLI 2.x, Xposed Framework (LSPosed/EdXposed), adb platform-tools 34, pytest 7

**Risks:**
- 现有工程是 Eclipse Ant 结构（`src/` 平铺、无 `build.gradle`），CI 环境也需 Gradle 配置才能编译 → 缓解：Task 1 先补 `build.gradle` 体系，CI 直接复用；本地与 CI 用同一套 Gradle wrapper
- `lib/full_framework_15.jar`（9.2MB）与 `XposedBridgeApi-54.jar` 是编译期依赖，误入 runtime 会 duplicate class → 缓解：`app/build.gradle` 用 `compileOnly`，运行期框架由设备系统/Xposed 框架提供
- CI 装 Android SDK platform 18 老版本可能下架 → 缓解：`setup-android` 默认装最新 cmdline-tools，再用 `sdkmanager "platforms;android-18"` 精确补；若 18 真下架，build.gradle 的 `compileSdk` 改用 `compileSdk 34` 但 `minSdk 8` 不变（仅编译期）
- Release 首次构建前无 APK 可下载，Agent 会拿到 404 → 缓解：Task 4 的 `install.sh` 检测到 Release 无产物时自动触发 `gh workflow run build-apk.yml` 并轮询等产物
- `am broadcast --ei target <PID>` 在某些 ROM 对 long 截断 → 缓解：SDK 先 `pidof` 取 PID，PID 超 Int32 时记录告警（实战 PID 极少超限）
- logcat 结果可能晚到或被截断 → 缓解：SDK 独立线程 `adb logcat -v threadtime` 持续读 + 按 action 关键字超时轮询（默认 30s）

---

### Task 1: Gradle 构建脚手架 — 把 Eclipse/Ant 工程转为可复现 AGP 构建（CI 与本地共用）

**Depends on:** None
**Files:**
- Create: `build.gradle`
- Create: `settings.gradle`
- Create: `gradle.properties`
- Create: `gradle/wrapper/gradle-wrapper.properties`
- Create: `app/build.gradle`
- Modify: `.gitignore`（追加 gradle 忽略项，文件末尾）

- [ ] **Step 1: 创建根 settings.gradle — 声明单模块工程**

```gradle
// settings.gradle
rootProject.name = "zjdroid"
include ":app"
```

- [ ] **Step 2: 创建根 build.gradle — 声明 AGP 7.4.2 与仓库**

```gradle
// build.gradle
buildscript {
    repositories {
        google()
        mavenCentral()
    }
    dependencies {
        classpath 'com.android.tools.build:gradle:7.4.2'
    }
}

allprojects {
    repositories {
        google()
        mavenCentral()
    }
}

tasks.register('clean', Delete) {
    delete rootProject.buildDir
}
```

- [ ] **Step 3: 创建 gradle.properties — 配置 JVM 内存与 AndroidX 关闭**

```properties
# gradle.properties
org.gradle.jvmargs=-Xmx2048m
org.gradle.parallel=true
android.useAndroidX=false
android.enableJetifier=false
```

- [ ] **Step 4: 创建 gradle-wrapper.properties — 固定 Gradle 7.5.1（CI 与本地一致）**

```properties
# gradle/wrapper/gradle-wrapper.properties
distributionBase=GRADLE_USER_HOME
distributionPath=wrapper/dists
distributionUrl=https\://services.gradle.org/distributions/gradle-7.5.1-bin.zip
zipStoreBase=GRADLE_USER_HOME
zipStorePath=wrapper/dists
```

- [ ] **Step 5: 创建 app/build.gradle — 显式 sourceSets 指向旧 src/，框架 jar 用 compileOnly，产物名固定**

```gradle
// app/build.gradle
plugins {
    id 'com.android.application'
}

android {
    namespace 'com.android.reverse'
    compileSdk 18

    defaultConfig {
        applicationId "com.android.reverse"
        minSdk 8
        targetSdk 18
        versionCode 1
        versionName "1.0"
    }

    sourceSets {
        main {
            manifest.srcFile '../AndroidManifest.xml'
            java.srcDirs = ['../src']
            res.srcDirs = ['../res']
            assets.srcDirs = ['../assets']
        }
    }

    buildTypes {
        release {
            minifyEnabled false
            proguardFiles getDefaultProguardFile('proguard-android.txt'), '../proguard-project.txt'
        }
    }

    android.applicationVariants.all { variant ->
        variant.outputs.all {
            outputFileName = "zjdroid-${variant.buildType.name}.apk"
        }
    }
}

dependencies {
    // Eclipse 工程遗留：libs/ 下是运行时 jar（support-v4、antlr、guava、commons-cli）
    implementation fileTree(dir: '../libs', include: ['*.jar'])
    // 编译期框架占位，不能打进 APK，否则 duplicate class
    compileOnly files('../lib/full_framework_15.jar')
    // Xposed 框架 API：编译期提供，运行期由设备 Xposed 框架注入
    compileOnly files('../XposedBridgeApi-54.jar')
}
```

- [ ] **Step 6: 追加 .gitignore 忽略 Gradle 构建产物**
文件: `.gitignore`（在文件末尾追加）

```text

# Gradle (Task 1 新增)
.gradle/
build/
app/build/
local.properties
*.iml
```

- [ ] **Step 7: 本地生成 Gradle Wrapper（一次性，生成后提交进仓库，CI 即可复用）**
Run: `gradle wrapper --gradle-version 7.5.1 2>/dev/null || (echo "本地无 gradle，CI 用 setup-android 提供，跳过；或手动下载 gradle-7.5.1 生成") ; ls gradlew gradle/wrapper/gradle-wrapper.jar 2>/dev/null`
Expected:
  - Exit code: 0
  - 若本地有 gradle：生成 `gradlew`、`gradlew.bat`、`gradle/wrapper/gradle-wrapper.jar`
  - 若无：输出 fallback 提示，CI 侧 Task 2 会处理

- [ ] **Step 8: 验证可编译出 APK（跳过 lint，本地有 JDK 11 时）**
Run: `./gradlew :app:assembleRelease -x lint 2>&1 | tail -5`
Expected:
  - Exit code: 0（或本地缺 SDK 时跳过，以 CI Task 2 为准）
  - 成功时 Output contains: "BUILD SUCCESSFUL"，生成 `app/build/outputs/apk/release/zjdroid-release.apk`

- [ ] **Step 9: 提交**
Run: `git add build.gradle settings.gradle gradle.properties app/build.gradle gradle/ gradlew gradlew.bat .gitignore && git commit -m "build(gradle): add AGP 7.4 build scaffold for legacy Eclipse/Ant project"`

---

### Task 2: GitHub Actions 构建+发布工作流 — CI 提前把 APK 发到 Release

**Depends on:** Task 1
**Files:**
- Create: `.github/workflows/build-apk.yml`

- [ ] **Step 1: 创建 build-apk.yml — push 到 master 或打 tag 时构建 APK 并发布 Release**

```yaml
# .github/workflows/build-apk.yml
# 构建 ZjDroid APK 并发布到 GitHub Release，供 AI Agent 直接下载
name: Build and Release APK

on:
  push:
    branches: [master]
    paths:
      - 'src/**'
      - 'res/**'
      - 'assets/**'
      - 'AndroidManifest.xml'
      - 'build.gradle'
      - 'settings.gradle'
      - 'app/build.gradle'
      - 'libs/**'
      - 'lib/**'
      - '.github/workflows/build-apk.yml'
  workflow_dispatch:
    inputs:
      tag:
        description: 'Release tag (e.g. v1.0.0)'
        required: false

permissions:
  contents: write   # 发布 Release 需要写权限

concurrency:
  group: build-apk
  cancel-in-progress: true

jobs:
  build:
    runs-on: ubuntu-22.04
    steps:
      - name: Checkout
        uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Setup JDK 11
        uses: actions/setup-java@v4
        with:
          distribution: 'temurin'
          java-version: '11'

      - name: Setup Android SDK
        uses: android-actions/setup-android@v3
        with:
          packages: 'platforms;android-18'

      - name: Setup Gradle
        uses: gradle/gradle-build-action@v2
        with:
          gradle-version: 7.5.1

      - name: Build release APK
        run: gradle :app:assembleRelease -x lint

      - name: Rename artifact
        run: mv app/build/outputs/apk/release/zjdroid-release.apk zjdroid.apk

      - name: Compute version
        id: ver
        run: |
          if [ -n "${{ github.event.inputs.tag }}" ]; then
            echo "tag=${{ github.event.inputs.tag }}" >> $GITHUB_OUTPUT
          else
            echo "tag=v1.0.$(git rev-list --count HEAD)-$(git rev-parse --short HEAD)" >> $GITHUB_OUTPUT
          fi

      - name: Create Release and Upload APK
        uses: softprops/action-gh-release@v2
        with:
          tag_name: ${{ steps.ver.outputs.tag }}
          name: ZjDroid ${{ steps.ver.outputs.tag }}
          files: zjdroid.apk
          generate_release_notes: true
          prerelease: false
```

- [ ] **Step 2: 验证 workflow YAML 语法**
Run: `python -c "import yaml,sys; yaml.safe_load(open('.github/workflows/build-apk.yml')); print('YAML OK')"`
Expected:
  - Exit code: 0
  - Output contains: "YAML OK"

- [ ] **Step 3: 验证 GitHub Actions 权限与触发路径不与 deploy.yml 冲突**
Run: `grep -n "paths:" .github/workflows/build-apk.yml && echo "---deploy paths---" && grep -A8 "paths:" .github/workflows/deploy.yml`
Expected:
  - Exit code: 0
  - build-apk.yml 关注 `src/`/`build.gradle` 等源码路径；deploy.yml 关注 `website/`，两者不重叠

- [ ] **Step 4: 推送触发首次构建并确认 Release 产物生成**
Run: `git push origin master && sleep 5 && gh run list --workflow=build-apk.yml --limit 1 && echo "等待构建（约 3-5 分钟），可用: gh run watch" `
Expected:
  - Exit code: 0
  - `gh run list` 输出含一条 queued/in_progress 的 build-apk 运行
  - 构建完成后 `gh release list` 至少 1 个 Release，`gh release download --pattern zjdroid.apk` 成功

- [ ] **Step 5: 提交**
Run: `git add .github/workflows/build-apk.yml && git commit -m "ci: add build-apk workflow to publish prebuilt APK to GitHub Release"`

---

### Task 3: 一键安装脚本 install.sh — 下载预编译 APK + Xposed 模块注册 + 生效

**Depends on:** Task 2
**Files:**
- Create: `install.sh`
- Create: `scripts/xposed-enable.sh`

- [ ] **Step 1: 创建 install.sh — 优先 gh release 下载，fallback 本地构建**

```bash
#!/usr/bin/env bash
# install.sh — ZjDroid 一键安装到已连接的 root + Xposed 设备
# Agent 默认路径: 从 GitHub Release 下载预编译 APK（CI 已构建好）
# 开发 fallback: 若想本地构建，传 --build，则调用 ./gradlew
# 用法: ./install.sh [--build]
set -euo pipefail

PKG="com.android.reverse"
REPO="android-security-engineer/ZjDroid-skills"
LOCAL_APK="${LOCAL_APK:-app/build/outputs/apk/release/zjdroid-release.apk}"
DLDIR="${DLDIR:-/tmp/zjdroid-apk}"

APK=""
if [[ "${1:-}" == "--build" ]]; then
  echo "[1/5] 本地构建 APK..."
  ./gradlew :app:assembleRelease -x lint
  APK="$LOCAL_APK"
else
  echo "[1/5] 从 GitHub Release 下载预编译 APK..."
  mkdir -p "$DLDIR"
  if gh release download --repo "$REPO" --pattern "zjdroid.apk" --dir "$DLDIR" 2>/dev/null; then
    APK="$DLDIR/zjdroid.apk"
  else
    echo "  Release 无产物，触发 CI 构建并等待..."
    gh workflow run build-apk.yml --repo "$REPO" || true
    echo "  请等待 CI 完成（约 3-5 分钟）后重跑本脚本，或用 --build 本地构建。"
    exit 2
  fi
fi
[[ -f "$APK" ]] || { echo "ERROR: APK 不存在: $APK"; exit 1; }

echo "[2/5] 检测 adb 设备..."
DEVICE=$(adb devices | awk 'NR>1 && $2=="device"{print $1; exit}')
[[ -z "$DEVICE" ]] && { echo "ERROR: 未检测到在线设备。"; exit 1; }
echo "  device=$DEVICE  apk=$APK"

echo "[3/5] 安装 APK..."
adb install -r -t "$APK"

echo "[4/5] 注册为 Xposed 模块..."
bash scripts/xposed-enable.sh "$PKG"

echo "[5/5] 重启 Zygote 使模块生效..."
adb root 2>/dev/null || true
adb shell su -c 'stop; start' 2>/dev/null || adb shell setprop ctl.restart zygote
echo "完成。设备重启后目标 App 重新拉起即被注入。"
```

- [ ] **Step 2: 创建 scripts/xposed-enable.sh — 兼容 LSPosed/EdXposed/经典 Xposed 三种注册路径**

```bash
#!/usr/bin/env bash
# scripts/xposed-enable.sh — 把指定包名注册为 Xposed 模块
set -euo pipefail
PKG="$1"

# 路径1: LSPosed（管理端 scope）
LSPOSED_DB=/data/adb/lspd/config/modules_config.db
if adb shell su -c "test -f $LSPOSED_DB" 2>/dev/null; then
  echo "  检测到 LSPosed，写入 scope..."
  adb shell su -c "sqlite3 $LSPOSED_DB \"INSERT OR REPLACE INTO modules(module_pkg_name,enabled) VALUES('$PKG',1);\"" 2>/dev/null || \
    echo "  WARN: LSPosed 自动注册失败，请用 LSPosed Manager 手动勾选 $PKG"
  exit 0
fi

# 路径2: 经典 Xposed（写 modules.list）
ML=/data/data/de.robv.android.xposed.installer/conf/modules.list
if adb shell su -c "test -d $(dirname $ML)" 2>/dev/null; then
  echo "  检测到经典 Xposed，追加 modules.list..."
  APK_PATH=$(adb shell pm path "$PKG" | head -1 | sed 's/package://')
  adb shell su -c "grep -q '$PKG' $ML 2>/dev/null || echo '$APK_PATH' >> $ML"
  exit 0
fi

echo "  WARN: 未检测到已知 Xposed 框架。请手动在 Xposed Manager 中启用 $PKG。"
```

- [ ] **Step 3: 赋予脚本可执行权限**
Run: `chmod +x install.sh scripts/xposed-enable.sh`
Expected:
  - Exit code: 0
  - `ls -l install.sh scripts/xposed-enable.sh` 含 `x` 权限位

- [ ] **Step 4: 验证脚本语法**
Run: `bash -n install.sh && bash -n scripts/xposed-enable.sh && echo "syntax OK"`
Expected:
  - Exit code: 0
  - Output contains: "syntax OK"

- [ ] **Step 5: 提交**
Run: `git add install.sh scripts/xposed-enable.sh && git commit -m "feat(install): one-shot download prebuilt APK from Release + Xposed module registration"`

---

### Task 4: Python SDK 核心 — 命令拼装与结果轮询

**Depends on:** Task 3
**Files:**
- Create: `sdk/zjdroid_agent/__init__.py`
- Create: `sdk/zjdroid_agent/commands.py`
- Create: `sdk/zjdroid_agent/logcat.py`
- Create: `sdk/zjdroid_agent/client.py`
- Create: `sdk/pyproject.toml`

- [ ] **Step 1: 创建 sdk/pyproject.toml — 包元数据与依赖**

```toml
# sdk/pyproject.toml
[project]
name = "zjdroid-agent"
version = "0.1.0"
description = "Programmatic SDK for AI agents to install and invoke ZjDroid"
requires-python = ">=3.10"
dependencies = []

[project.optional-dependencies]
dev = ["pytest>=7"]

[build-system]
requires = ["setuptools>=64"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["."]
include = ["zjdroid_agent*"]
```

- [ ] **Step 2: 创建 commands.py — 把 7 个 action 封装为类型安全的命令对象**

```python
# sdk/zjdroid_agent/commands.py
"""ZjDroid 命令对象。每个命令 = 一个 action JSON。"""
from __future__ import annotations
from dataclasses import dataclass, asdict
import json

@dataclass
class Command:
    """基类：所有命令最终产出 {'action': ..., ...} JSON。"""
    action: str
    def to_json(self) -> str:
        d = {k: v for k, v in asdict(self).items() if v is not None}
        d['action'] = self.action
        return json.dumps(d, separators=(',', ':'), ensure_ascii=False)

@dataclass
class DumpDexInfo(Command):
    action: str = 'dump_dexinfo'

@dataclass
class DumpClass(Command):
    dexpath: str
    action: str = 'dump_class'

@dataclass
class BackSmali(Command):
    dexpath: str
    action: str = 'backsmali'

@dataclass
class DumpDex(Command):
    dexpath: str
    action: str = 'dump_dexfile'

@dataclass
class DumpMem(Command):
    start: int
    length: int
    action: str = 'dump_mem'

@dataclass
class DumpHeap(Command):
    action: str = 'dump_heap'

@dataclass
class InvokeLua(Command):
    filepath: str
    action: str = 'invoke'
```

- [ ] **Step 3: 创建 logcat.py — 后台流式读取并按 tag/内容过滤**

```python
# sdk/zjdroid_agent/logcat.py
"""后台 adb logcat 读取器：持续流 + 按需查询最近匹配行。"""
from __future__ import annotations
import subprocess, threading, time
from collections import deque
from typing import Iterable

class LogcatStream:
    def __init__(self, device: str | None, tags: Iterable[str]):
        self._buf: deque[str] = deque(maxlen=20000)
        self._stop = threading.Event()
        self._tags = tuple(tags)
        self._proc: subprocess.Popen | None = None
        self._device = device

    def start(self) -> None:
        cmd = ['adb']
        if self._device:
            cmd += ['-s', self._device]
        cmd += ['logcat', '-v', 'threadtime'] + [f'-s{t}' for t in self._tags]
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True,
                                      bufsize=1)
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        assert self._proc and self._proc.stdout
        for line in self._proc.stdout:
            self._buf.append(line.rstrip('\n'))
            if self._stop.is_set():
                self._proc.terminate(); break

    def wait_for(self, predicate, timeout: float = 30.0, since_idx: int = 0) -> list[str]:
        """阻塞直到 predicate(line) 为真或超时，返回匹配行。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            snapshot = list(self._buf)
            matched = [ln for ln in snapshot[since_idx:] if predicate(ln)]
            if matched:
                return matched
            time.sleep(0.2)
        return []

    @property
    def index(self) -> int:
        return len(self._buf)

    def stop(self) -> None:
        self._stop.set()
```

- [ ] **Step 4: 创建 client.py — ZjDroidClient：拼装 am broadcast + 轮询结果**

```python
# sdk/zjdroid_agent/client.py
"""Agent 调用入口：发命令、取结果。"""
from __future__ import annotations
import subprocess
from .commands import Command
from .logcat import LogcatStream

class ZjDroidClient:
    def __init__(self, package: str, device: str | None = None):
        self.package = package
        self.device = device
        shell_tag = f'zjdroid-shell-{package}'
        api_tag = f'zjdroid-apimonitor-{package}'
        self.stream = LogcatStream(device, [shell_tag, api_tag])
        self.stream.start()

    def _adb(self, *args: str) -> str:
        cmd = ['adb'] + (['-s', self.device] if self.device else []) + list(args)
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout

    def pidof(self) -> int | None:
        out = self._adb('shell', 'pidof', self.package).strip()
        return int(out) if out.isdigit() else None

    def invoke(self, cmd: Command, timeout: float = 30.0) -> list[str]:
        """发送命令并返回 logcat 中本次命令产生的输出行。"""
        pid = self.pidof()
        if pid is None:
            raise RuntimeError(f'目标进程未运行: {self.package}')
        from_idx = self.stream.index
        # 转义 JSON 中的单引号，避免破坏 shell 引用
        cmd_json = cmd.to_json().replace("'", r"'\''")
        self._adb('shell', 'am', 'broadcast', '-a', 'com.zjdroid.invoke',
                  '--ei', 'target', str(pid),
                  '--es', 'cmd', f"'{cmd_json}'")
        action = cmd.action
        lines = self.stream.wait_for(
            lambda ln: action in ln or 'dump' in ln.lower() or 'backsmali' in ln.lower(),
            timeout=timeout, since_idx=from_idx)
        return lines if lines else ['(timeout) no output for action=' + action]

    def close(self) -> None:
        self.stream.stop()
```

- [ ] **Step 5: 创建 __init__.py — 暴露公共 API**

```python
# sdk/zjdroid_agent/__init__.py
"""ZjDroid Agent SDK：AI Agent 自动化安装与调用 ZjDroid 的入口。"""
from .client import ZjDroidClient
from .commands import (Command, DumpDexInfo, DumpClass, BackSmali,
                       DumpDex, DumpMem, DumpHeap, InvokeLua)

__all__ = ['ZjDroidClient', 'Command', 'DumpDexInfo', 'DumpClass',
           'BackSmali', 'DumpDex', 'DumpMem', 'DumpHeap', 'InvokeLua']
```

- [ ] **Step 6: 验证 SDK 可导入且命令 JSON 正确**
Run: `cd sdk && python -c "from zjdroid_agent import DumpDexInfo, DumpMem; print(DumpDexInfo().to_json()); print(DumpMem(start=4096,length=128).to_json())"`
Expected:
  - Exit code: 0
  - Output contains: `{"action":"dump_dexinfo"}`
  - Output contains: `{"start":4096,"length":128,"action":"dump_mem"}`

- [ ] **Step 7: 提交**
Run: `git add sdk/ && git commit -m "feat(sdk): add Python agent SDK for command assembly + logcat polling"`

---

### Task 5: SDK 单元测试 — 覆盖命令拼装与 logcat 过滤

**Depends on:** Task 4
**Files:**
- Create: `sdk/tests/test_commands.py`
- Create: `sdk/tests/test_logcat.py`

- [ ] **Step 1: 创建 test_commands.py — 验证 7 个命令的 JSON 结构**

```python
# sdk/tests/test_commands.py
import json
from zjdroid_agent.commands import (DumpDexInfo, DumpClass, BackSmali,
                                    DumpDex, DumpMem, DumpHeap, InvokeLua)

def parse(cmd):
    return json.loads(cmd.to_json())

def test_dump_dexinfo_has_action():
    assert parse(DumpDexInfo()) == {"action": "dump_dexinfo"}

def test_dump_class_carries_dexpath():
    assert parse(DumpClass(dexpath="/data/x.dex"))["dexpath"] == "/data/x.dex"

def test_backsmali_action_field():
    assert parse(BackSmali(dexpath="/x.dex"))["action"] == "backsmali"

def test_dump_dex_no_extra_fields():
    d = parse(DumpDex(dexpath="/y.dex"))
    assert d == {"dexpath": "/y.dex", "action": "dump_dexfile"}

def test_dump_mem_types():
    d = parse(DumpMem(start=100, length=10))
    assert isinstance(d["start"], int) and d["length"] == 10

def test_dump_heap_minimal():
    assert parse(DumpHeap()) == {"action": "dump_heap"}

def test_invoke_lua_filepath():
    assert parse(InvokeLua(filepath="/sdcard/a.lua"))["filepath"] == "/sdcard/a.lua"

def test_json_is_compact_no_spaces():
    assert " " not in DumpDexInfo().to_json()
```

- [ ] **Step 2: 创建 test_logcat.py — 验证 wait_for 命中与超时（不打真实 adb）**

```python
# sdk/tests/test_logcat.py
from zjdroid_agent.logcat import LogcatStream

def _fake_stream():
    s = LogcatStream(device=None, tags=['zjdroid-shell-com.example'])
    for ln in ['xxx unrelated', 'zjdroid-shell the cmd = backsmali', 'done']:
        s._buf.append(ln)
    return s

def test_wait_for_matches():
    s = _fake_stream()
    res = s.wait_for(lambda ln: 'backsmali' in ln, timeout=1.0)
    assert any('backsmali' in r for r in res)

def test_wait_for_timeout_returns_empty():
    s = _fake_stream()
    res = s.wait_for(lambda ln: 'never-here' in ln, timeout=0.5)
    assert res == []
```

- [ ] **Step 3: 验证测试通过**
Run: `cd sdk && pip install -e . -q && python -m pytest tests/ -q`
Expected:
  - Exit code: 0
  - Output contains: "10 passed"

- [ ] **Step 4: 提交**
Run: `git add sdk/tests/ && git commit -m "test(sdk): cover command JSON assembly and logcat polling"`

---

### Task 6: 端到端示例 demo.py — Agent 脱壳完整流程

**Depends on:** Task 5
**Files:**
- Create: `sdk/examples/demo_unpack.py`

- [ ] **Step 1: 创建 demo_unpack.py — 脱壳全流程：取 dexinfo → 选 dex → backsmali → 拉取产物**

```python
# sdk/examples/demo_unpack.py
"""端到端示例：Agent 用 SDK 对加固 App 脱壳。
用法: python demo_unpack.py com.example.target /sdcard/zjdroid-out/
"""
import sys, re
from zjdroid_agent import ZjDroidClient, DumpDexInfo, BackSmali

def main(pkg: str, outdir: str):
    client = ZjDroidClient(package=pkg)
    print('[1] 取已加载 DEX 信息...')
    lines = client.invoke(DumpDexInfo(), timeout=60)
    # ZjDroid 输出形如 "... dexpath=/data/app/.../base.apk classes=N ..."
    dex_paths = re.findall(r'dexpath=([^\s,]+)', '\n'.join(lines))
    if not dex_paths:
        print('未发现 dex，可能目标未运行或未注入。原始输出:'); print('\n'.join(lines)); return 1

    print(f'[2] 发现 {len(dex_paths)} 个 dex，逐个 backsmali...')
    for dp in dex_paths:
        print(f'  -> {dp}')
        client.invoke(BackSmali(dexpath=dp), timeout=120)

    print('[3] 拉取产物到', outdir)
    client._adb('shell', 'mkdir', '-p', outdir)
    files = client._adb('shell', f'ls /data/data/{pkg}/files/ 2>/dev/null').split()
    for f in files:
        client._adb('pull', f'/data/data/{pkg}/files/{f}', outdir)
    print('完成。')
    client.close()
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
```

- [ ] **Step 2: 验证 demo 可被 Python 解析**
Run: `cd sdk && python -c "import ast; ast.parse(open('examples/demo_unpack.py').read()); print('parse OK')"`
Expected:
  - Exit code: 0
  - Output contains: "parse OK"

- [ ] **Step 3: 提交**
Run: `git add sdk/examples/demo_unpack.py && git commit -m "docs(sdk): add end-to-end unpack demo for agents"`

---

### Task 7: Agent 集成清单 AGENTS.md — 让任意 AI Agent 自助完成全部步骤

**Depends on:** Task 6
**Files:**
- Create: `AGENTS.md`

- [ ] **Step 1: 创建 AGENTS.md — Agent 自助操作手册（下载→安装→调用→排障）**

```markdown
# AGENTS.md — 给 AI Agent 的 ZjDroid 自动化操作手册

本文件让任何 AI Agent 无需人类介入即可完成 ZjDroid 的安装、调用。

## 前置环境（Agent 自行检测，缺什么装什么）
- **宿主**: Python ≥3.10, gh CLI（已认证）, adb(platform-tools)
- **设备**: 已 root 的 Android（真机或模拟器），已装 Xposed 框架（LSPosed/EdXposed/经典 Xposed 之一）
- `adb devices` 必须能看到目标设备

## Step 1: 获取 APK（无需本地构建）
APK 已由 GitHub Actions 预编译并发布到 Release。Agent 直接下载：
```bash
gh release download --repo android-security-engineer/ZjDroid-skills --pattern zjdroid.apk --dir /tmp/zjdroid
```
或直接用 `./install.sh`（脚本内部自动下载）。仅当 Release 无产物时才需本地 `./install.sh --build`。

## Step 2: 安装并启用模块
```bash
./install.sh
```
脚本会：下载预编译 APK → 装 APK → 注册 Xposed 模块 → 重启 Zygote。

## Step 3: 调用（Python SDK）
```python
from zjdroid_agent import ZjDroidClient, DumpDexInfo, BackSmali
c = ZjDroidClient(package='com.example.target')
print(c.invoke(DumpDexInfo()))
print(c.invoke(BackSmali('/data/app/.../base.apk')))
c.close()
```
完整脱壳示例见 `sdk/examples/demo_unpack.py`。

## 排障
| 现象 | 原因 | 处理 |
|------|------|------|
| gh release download 404 | Release 尚无产物 | `gh workflow run build-apk.yml` 触发 CI，等 3-5 分钟 |
| invoke 返回 (timeout) | 进程未注入 | 目标 App 拉起后再调用；模块未启用 |
| logcat 无 zjdroid-* tag | Xposed 未加载模块 | 重启设备 / 检查 modules.list |
| CI build 报 platform-18 not found | SDK 18 下架 | app/build.gradle 的 compileSdk 改 34（minSdk 不变） |
```

- [ ] **Step 2: 验证 AGENTS.md 存在且非空**
Run: `test -s AGENTS.md && wc -l AGENTS.md`
Expected:
  - Exit code: 0
  - Output contains: 行数 > 10

- [ ] **Step 3: 提交**
Run: `git add AGENTS.md && git commit -m "docs: add AGENTS.md for fully autonomous agent download+install+invoke"`

---

## 方案总览（不执行，供回顾）

本 Plan 共 7 个 Task，核心改动是把原"Agent 本地现构建"重构为"**CI 预构建 + Release 下载**"：

1. **Task 1 Gradle 脚手架**：把 Eclipse/Ant 工程接入 AGP 7.4，CI 与本地共用同一 wrapper，产物 `zjdroid-release.apk`。框架 jar 一律 `compileOnly` 防 duplicate class。
2. **Task 2 CI 构建发布**：`.github/workflows/build-apk.yml`，push master 或打 tag 触发，用 `setup-android`+`setup-java`+`gradle-build-action` 构建，`softprops/action-gh-release` 发到 Release。**Agent 永不本地构建**，除非走 `--build` fallback。
3. **Task 3 install.sh**：默认 `gh release download` 拿预编译 APK；无产物则自动触发 CI 并提示重试；仅 `--build` 才本地 gradle。
4. **Task 4-6 Python SDK + 测试 + demo**：命令对象、logcat 流式读取、client 拼广播轮询、单测、脱壳端到端示例。
5. **Task 7 AGENTS.md**：Agent 自助手册，强调"下载预编译 APK"而非"本地构建"。

**为何这样改**：原方案让 Agent 在每次执行时本地跑 Gradle，要求宿主装 JDK 11 + Android SDK + platform-18，构建耗时数分钟、环境易错；CI 预构建后 Agent 只需 `gh release download`，秒级拿 APK、零环境依赖，真正符合"完全自动化"目标。CI 与本地共用同一套 Gradle 配置（Task 1），保证可复现。
