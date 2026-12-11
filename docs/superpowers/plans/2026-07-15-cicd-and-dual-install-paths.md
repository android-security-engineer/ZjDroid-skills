# CI/CD 流程完善 + 双路径安装文档化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: `superpowers:subagent-driven-development`
> Steps use checkbox (`- [ ]`) syntax.

**Goal:** 给 ZjDroid 仓库补齐 CI/CD 质量门禁（SDK 单元测试 + APK 产物校验 + PR 门禁），并把"源码编译安装"提升为与"Release 下载"并列的正式第二安装路径。最终：Agent 默认下 Release 预编译 APK，需要时也能从源码编译安装，两条路径都经过 CI 自动校验，坏代码进不了 Release。

**Architecture:** 数据流分两层。**CI 层**：`ci.yml` 在 PR/push 时跑 SDK 单元测试（`cd sdk && pytest`）+ 调 `check-apk.sh` 校验 APK 产物（元数据/签名/大小），作为合并门禁；`build-apk.yml` 在 master 推送时先 `needs: test-sdk` 再构建发布，确保坏代码不发版。**安装层**：`install.sh` 默认走 Release 下载（现有路径），`--build` 走 `./gradlew` 本地编译后调 `check-apk.sh` 自检产物再装。关键组件：`check-apk.sh`（CI+本地复用的 APK 校验工具，aapt 优先、缺失时降级 unzip）、`ci.yml`（PR 门禁）、`build-apk.yml`（加 needs 依赖）、`AGENTS.md`（双路径文档）。**为何这样做**：现有 build-apk.yml 只构建不测试，SDK 的 10 个测试从不在 CI 跑，APK 产物也不校验——用户指出的"集成测试"缺口即此；同时 `--build` 路径虽存在但未文档化为正式路径、产物也未自检。

**Tech Stack:** GitHub Actions（ubuntu-22.04/ubuntu-latest, actions/checkout@v4, setup-java@v4 JDK17, setup-python@v4, setup-android@v3, gradle/actions/setup-gradle@v3, softprops/action-gh-release@v2）, Python 3.10+ pytest 8.4.2, Bash（aapt/apksigner/unzip 降级链）, AGP 7.4.2/Gradle 7.5.1

**Risks:**
- CI 跑 SDK 测试需先安装包依赖 → 缓解：ci.yml 用 `pip install -e sdk[dev]` 显式装 pytest+本地包
- `check-apk.sh` 依赖 `aapt`/`apksigner`，CI runner 有 build-tools 但本地 Agent 不一定有 → 缓解：探测工具存在性，缺失时降级为 `unzip -l` + 文件大小校验，不阻断
- build-apk.yml 加 `needs: test-sdk` 后测试失败会阻断 Release → 期望行为（坏代码不发版），现有 10 测试全过，风险低
- 修改 build-apk.yml 可能影响现有 Release 流程 → 缓解：不删现有触发器/产物，仅新增 test-sdk job + needs 依赖
- `install.sh --build` 路径本地需要 JDK17+Android SDK18，Agent 环境未必具备 → 缓解：AGENTS.md 明确列前置，preflight.sh 已检测（本轮扩展检测 java）

---

### Task 1: check-apk.sh — APK 产物校验工具（CI+本地复用）

**Depends on:** None
**Files:**
- Create: `scripts/check-apk.sh`

- [ ] **Step 1: 创建 scripts/check-apk.sh — 校验 APK 文件存在/大小/xposedmodule 元数据/签名，工具缺失时降级**

```bash
#!/usr/bin/env bash
# scripts/check-apk.sh — 校验 ZjDroid APK 产物完整性
# 用法: bash scripts/check-apk.sh <apk-path>
# 退出码: 0=校验通过, 1=校验失败, 2=用法错误
set -uo pipefail
APK="${1:-}"
if [[ -z "$APK" ]]; then echo "用法: bash scripts/check-apk.sh <apk-path>"; exit 2; fi
if [[ ! -f "$APK" ]]; then echo "✗ APK 不存在: $APK"; exit 1; fi

PASS=0; FAIL=0
ok()   { echo "  ✓ $1"; PASS=$((PASS+1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL+1)); }

echo "=== APK 产物校验: $APK ==="

# [1/4] 文件大小（>100KB，空/坏包通常极小）
SIZE=$(stat -c%s "$APK" 2>/dev/null || stat -f%z "$APK" 2>/dev/null)
if [[ -n "$SIZE" && "$SIZE" -gt 102400 ]]; then ok "大小: ${SIZE} bytes"; else fail "大小异常: ${SIZE:-0} bytes（应 >100KB）"; fi

# [2/4] 是有效 zip/APK
if unzip -l "$APK" >/dev/null 2>&1; then ok "是有效 zip"; else fail "不是有效 zip/APK"; fi

# [3/4] 含 AndroidManifest.xml + classes.dex（APK 必备）
if unzip -l "$APK" 2>/dev/null | grep -q "AndroidManifest.xml"; then ok "含 AndroidManifest.xml"; else fail "缺 AndroidManifest.xml"; fi
if unzip -l "$APK" 2>/dev/null | grep -q "classes.dex"; then ok "含 classes.dex"; else fail "缺 classes.dex"; fi

# [4/4] xposedmodule 元数据（用 aapt 若有，否则降级跳过）
if command -v aapt >/dev/null 2>&1; then
  if aapt dump xmltree "$APK" AndroidManifest.xml 2>/dev/null | grep -q "xposedmodule"; then
    ok "含 xposedmodule 元数据（Xposed 模块注册）"
  else
    fail "缺 xposedmodule 元数据（非 Xposed 模块？）"
  fi
  # 签名校验（release 应已签名，debug 用默认 debug key）
  if command -v apksigner >/dev/null 2>&1; then
    if apksigner verify --print-certs "$APK" >/dev/null 2>&1; then ok "签名有效"; else fail "签名无效或未签名"; fi
  fi
else
  echo "  ⚠ 无 aapt，跳过元数据/签名深度校验（已做基础 zip+大小校验）"
fi

echo ""
echo "汇总: $PASS 通过 / $FAIL 失败"
[[ $FAIL -gt 0 ]] && exit 1
exit 0
```

- [ ] **Step 2: 赋权 + 语法验证**
Run: `chmod +x scripts/check-apk.sh && bash -n scripts/check-apk.sh && echo "syntax OK"`
Expected:
  - Exit code: 0
  - Output contains: "syntax OK"

- [ ] **Step 3: 用法错误路径验证（无参数应 exit 2）**
Run: `bash scripts/check-apk.sh; echo "exit=$?"`
Expected:
  - Exit code: 2
  - Output contains: "用法:"

- [ ] **Step 4: 提交**
Run: `git add scripts/check-apk.sh && git commit -m "feat(ci): add check-apk.sh to verify APK artifact integrity"`

---

### Task 2: ci.yml — PR/push 质量门禁（SDK 测试 + APK 产物校验）

**Depends on:** Task 1
**Files:**
- Create: `.github/workflows/ci.yml`

- [ ] **Step 1: 创建 .github/workflows/ci.yml — PR 和 push 时跑 SDK 单元测试 + 构建并校验 APK（不发布）**

```yaml
# .github/workflows/ci.yml
# 质量门禁：PR 和 push 时跑 SDK 单元测试 + 构建并校验 APK 产物
# 不发布 Release（发布由 build-apk.yml 负责），仅做合并门禁
name: CI

on:
  pull_request:
    branches: [master]
  push:
    branches: [master]
    paths:
      - 'src/**'
      - 'res/**'
      - 'assets/**'
      - 'AndroidManifest.xml'
      - 'app/**'
      - 'sdk/**'
      - 'build.gradle'
      - 'settings.gradle'
      - 'gradle.properties'
      - '.github/workflows/ci.yml'

permissions:
  contents: read
  actions: read

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

jobs:
  test-sdk:
    name: SDK unit tests
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.10'

      - name: Install SDK package + pytest
        run: |
          python -m pip install --upgrade pip
          pip install -e sdk[dev]

      - name: Run pytest
        run: |
          cd sdk
          pytest -v

  build-and-verify-apk:
    name: Build & verify APK
    runs-on: ubuntu-22.04
    steps:
      - name: Checkout
        uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Setup JDK 17
        uses: actions/setup-java@v4
        with:
          distribution: 'temurin'
          java-version: '17'

      - name: Setup Android SDK
        uses: android-actions/setup-android@v3
        with:
          packages: 'platforms;android-18'

      - name: Setup Gradle
        uses: gradle/actions/setup-gradle@v3
        with:
          gradle-version: 7.5.1

      - name: Build release APK
        run: gradle :app:assembleRelease -x lint

      - name: Verify APK artifact
        run: bash scripts/check-apk.sh app/build/outputs/apk/release/zjdroid-release.apk
```

- [ ] **Step 2: YAML 合法性验证（用 python 解析）**
Run: `python3 -c "import yaml,sys; yaml.safe_load(open('.github/workflows/ci.yml')); print('yaml OK')"`
Expected:
  - Exit code: 0
  - Output contains: "yaml OK"

- [ ] **Step 3: 验证 ci.yml 含两个 job 且触发器正确**
Run: `python3 -c "import yaml; d=yaml.safe_load(open('.github/workflows/ci.yml')); assert 'test-sdk' in d['jobs']; assert 'build-and-verify-apk' in d['jobs']; assert 'pull_request' in d['on']; print('jobs OK')"`
Expected:
  - Exit code: 0
  - Output contains: "jobs OK"

- [ ] **Step 4: 提交**
Run: `git add .github/workflows/ci.yml && git commit -m "ci: add ci.yml gate — SDK tests + APK artifact verification on PR/push"`

---

### Task 3: build-apk.yml — 构建前加 SDK 测试门禁，构建后校验产物

**Depends on:** Task 1, Task 2
**Files:**
- Modify: `.github/workflows/build-apk.yml`（整体替换 jobs 区块，新增 test-sdk job + verify step）

- [ ] **Step 1: 重写 .github/workflows/build-apk.yml — 新增 test-sdk job，build job 依赖它，构建后调 check-apk.sh**

文件: `.github/workflows/build-apk.yml`（整体替换为下方内容）

```yaml
# .github/workflows/build-apk.yml
# 构建 ZjDroid APK 并发布到 GitHub Release，供 AI Agent 直接下载
# 流程: SDK 单元测试 → 构建 APK → 校验产物 → 发 Release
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
      - 'sdk/**'
      - '.github/workflows/build-apk.yml'
  workflow_dispatch:
    inputs:
      tag:
        description: 'Release tag (e.g. v1.0.0)'
        required: false

permissions:
  contents: write   # 发布 Release 需要写权限
  actions: read     # setup-gradle 缓存需要

concurrency:
  group: build-apk
  cancel-in-progress: true

jobs:
  test-sdk:
    name: SDK unit tests (gate)
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.10'

      - name: Install SDK package + pytest
        run: |
          python -m pip install --upgrade pip
          pip install -e sdk[dev]

      - name: Run pytest
        run: |
          cd sdk
          pytest -v

  build:
    name: Build, verify & release APK
    runs-on: ubuntu-22.04
    needs: test-sdk
    steps:
      - name: Checkout
        uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Setup JDK 17
        uses: actions/setup-java@v4
        with:
          distribution: 'temurin'
          java-version: '17'

      - name: Setup Android SDK
        uses: android-actions/setup-android@v3
        with:
          packages: 'platforms;android-18'

      - name: Setup Gradle
        uses: gradle/actions/setup-gradle@v3
        with:
          gradle-version: 7.5.1

      - name: Build release APK
        run: gradle :app:assembleRelease -x lint

      - name: Rename artifact
        run: mv app/build/outputs/apk/release/zjdroid-release.apk zjdroid.apk

      - name: Verify APK artifact
        run: bash scripts/check-apk.sh zjdroid.apk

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

- [ ] **Step 2: YAML 合法性验证**
Run: `python3 -c "import yaml; d=yaml.safe_load(open('.github/workflows/build-apk.yml')); assert 'test-sdk' in d['jobs']; assert d['jobs']['build']['needs']=='test-sdk'; print('yaml+deps OK')"`
Expected:
  - Exit code: 0
  - Output contains: "yaml+deps OK"

- [ ] **Step 3: 验证 verify step 存在**
Run: `grep -q "Verify APK artifact" .github/workflows/build-apk.yml && grep -q "check-apk.sh zjdroid.apk" .github/workflows/build-apk.yml && echo "verify step OK"`
Expected:
  - Exit code: 0
  - Output contains: "verify step OK"

- [ ] **Step 4: 提交**
Run: `git add .github/workflows/build-apk.yml && git commit -m "ci(build-apk): gate release on SDK tests + verify APK artifact before publish"`

---

### Task 4: install.sh — 源码编译路径加产物自检

**Depends on:** Task 1
**Files:**
- Modify: `install.sh`（`--build` 分支构建后调 check-apk.sh 校验）

- [ ] **Step 1: 修改 install.sh — 在 --build 分支 gradlew 构建后增加 check-apk.sh 校验**

文件: `install.sh`（替换 `--build` 分支的构建区块，约第 38-42 行的 `if [[ $BUILD_MODE -eq 1 ]]` 块）

```bash
if [[ $BUILD_MODE -eq 1 ]]; then
  echo "[1/6] 本地构建 APK..."
  ./gradlew :app:assembleRelease -x lint
  APK="$LOCAL_APK"
  echo "  校验本地构建产物..."
  bash scripts/check-apk.sh "$APK" || { echo "ERROR: 本地构建产物校验失败，终止。"; exit 1; }
else
  echo "[1/6] 从 GitHub Release 下载预编译 APK..."
  mkdir -p "$DLDIR"
  if gh release download --repo "$REPO" --pattern "zjdroid.apk" --dir "$DLDIR" 2>/dev/null; then
    APK="$DLDIR/zjdroid.apk"
    echo "  校验下载产物..."
    bash scripts/check-apk.sh "$APK" || { echo "ERROR: 下载产物校验失败，终止。"; exit 1; }
  else
    echo "  Release 无产物，等待 CI 构建..."
    bash scripts/wait-release.sh && APK="$DLDIR/zjdroid.apk" || { echo "  等待产物失败，可用 --build 本地构建。"; exit 3; }
    bash scripts/check-apk.sh "$APK" || { echo "ERROR: 产物校验失败，终止。"; exit 1; }
  fi
fi
```

- [ ] **Step 2: 语法验证**
Run: `bash -n install.sh && echo "syntax OK"`
Expected:
  - Exit code: 0
  - Output contains: "syntax OK"

- [ ] **Step 3: 验证 --build 分支含 check-apk 调用**
Run: `grep -c "check-apk.sh" install.sh`
Expected:
  - Exit code: 0
  - Output contains: "3"（三个分支各一次）

- [ ] **Step 4: 提交**
Run: `git add install.sh && git commit -m "feat(install): verify APK artifact via check-apk.sh on both build and download paths"`

---

### Task 5: AGENTS.md — 双路径安装文档化 + preflight 扩展

**Depends on:** Task 4
**Files:**
- Modify: `AGENTS.md`（新增"源码编译安装"独立小节 + 前置环境补 java）
- Modify: `scripts/preflight.sh`（`--build` 场景下检测 java，可选）

- [ ] **Step 1: 修改 AGENTS.md — 在"分步执行"后新增"源码编译安装（第二路径）"独立小节**

文件: `AGENTS.md`（在 `### Step 3: 调用（Python SDK）` 之前插入新小节）

```markdown
### 路径 B：源码编译安装（当 Release 不可用或需自定义时）

默认走 Release 下载（路径 A）。若需从源码编译（如修改了源码、Release 无产物且不想等 CI）：

前置环境（在路径 A 基础上额外需要）：
- JDK 17（`java -version` 确认）
- Android SDK platform 18（CI 自动装，本地需手动 `sdkmanager "platforms;android-18"`）

```bash
./install.sh --build          # 调 ./gradlew 本地编译 → 自检产物 → 装 → 注册 → 验证
```

或单独只构建不安装：
```bash
./gradlew :app:assembleRelease -x lint
# 产物: app/build/outputs/apk/release/zjdroid-release.apk
bash scripts/check-apk.sh app/build/outputs/apk/release/zjdroid-release.apk   # 校验
```

`--build` 与 Release 下载一样会跑 `check-apk.sh` 校验产物完整性后再安装。
```

- [ ] **Step 2: 修改 AGENTS.md 前置环境 — 补充源码编译所需工具说明**

文件: `AGENTS.md`（替换 `## 前置环境` 区块）

```markdown
## 前置环境
- 宿主（路径 A 必需）: Python ≥3.10, gh CLI（`gh auth login` 已认证）, adb（platform-tools）
- 宿主（路径 B 额外）: JDK 17, Android SDK platform 18
- 设备: 已 root 的 Android，已装 Xposed 框架（LSPosed/EdXposed/经典 Xposed 之一）
- `adb devices` 能看到目标设备

## 安装形式
ZjDroid 是标准 Xposed 模块（`AndroidManifest.xml` 含 `xposedmodule` 元数据），安装形式即 **APK**：
`adb install` → Xposed 框架加载模块 → 目标进程被注入。两条路径最终都产出同一 `zjdroid.apk`。
```

- [ ] **Step 3: 修改 scripts/preflight.sh — 检测 java（信息性，仅提示路径 B 需要）**

文件: `scripts/preflight.sh`（在 `[1/5] 宿主工具` 区块末尾，python3 检测后追加）

```bash
command -v java >/dev/null && ok "java: $(java -version 2>&1 | head -1)" || warn "java 缺失 → 仅路径 B（源码编译）需要，路径 A（Release 下载）不需要"
```

- [ ] **Step 4: 验证 AGENTS.md 含双路径 + 安装形式说明**
Run: `grep -q "路径 B：源码编译安装" AGENTS.md && grep -q "安装形式" AGENTS.md && grep -q "JDK 17" AGENTS.md && echo "AGENTS.md dual-path OK"`
Expected:
  - Exit code: 0
  - Output contains: "AGENTS.md dual-path OK"

- [ ] **Step 5: 验证 preflight.sh 语法 + 含 java 检测**
Run: `bash -n scripts/preflight.sh && grep -q "java" scripts/preflight.sh && echo "preflight OK"`
Expected:
  - Exit code: 0
  - Output contains: "preflight OK"

- [ ] **Step 6: 提交**
Run: `git add AGENTS.md scripts/preflight.sh && git commit -m "docs(agents): document source-build as second install path + detect java in preflight"`

---

## 方案总览（不执行，供回顾）

本 Plan 共 5 个 Task，聚焦"CI/CD 质量门禁 + 双路径安装正式化"，回答用户的三个问题：

1. **安装形式 = APK**：ZjDroid 是 Xposed 模块（`xposedmodule` 元数据），安装形式就是 APK，AGENTS.md 新增"安装形式"小节明确说明。
2. **CI/CD 流程**：补三块——`ci.yml`（PR 门禁：SDK 测试 + APK 校验）、`build-apk.yml` 加 `needs: test-sdk`（坏代码不发版）、`check-apk.sh`（CI+本地复用的产物校验）。现有 SDK 10 测试终于进 CI。
3. **双路径**：路径 A（Release 下载，默认）+ 路径 B（源码编译 `--build`），两条路径都跑 `check-apk.sh` 校验产物。

**为何这样设计**：用户问"是不是该有集成测试、集成部署"——现状 build-apk.yml 只构建发布、从不测试，SDK 测试虽存在但 CI 不跑，APK 产物也不校验。本 Plan 把测试前置为发版门禁（test-sdk job）、给产物加校验（check-apk.sh）、给 PR 加门禁（ci.yml），同时把已存在但未正式化的 `--build` 源码编译路径文档化并加产物自检。不改安装形态（仍是 APK），不改 Xposed 机制，只补质量门禁与路径文档。全部复用现有 AGP/Gradle/pytest 栈，无新依赖。
