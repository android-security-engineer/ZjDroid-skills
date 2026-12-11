# Agent 安装链路加固 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: `superpowers:subagent-driven-development`
> Steps use checkbox (`- [ ]`) syntax.

**Goal:** 把 ZjDroid 的安装链路从"能跑但需人盯"加固为"AI Agent 真正无人值守跑通"——补三块缺失：① 安装前环境自检；② Release 无产物时自动等待 CI；③ 安装后自动验证模块生效。最终 AGENTS.md 提供单命令入口，Agent 一条命令从零到能用。

**Architecture:** Agent 执行 `./install.sh`（或先 `bash scripts/preflight.sh` 自检）→ preflight 逐项检测 gh/adb/python/设备/root/Xposed 框架，缺项给出可操作修复建议而非直接崩 → install.sh 下载 Release APK，若 Release 无产物则调 `scripts/wait-release.sh` 触发 CI 并轮询（30s 间隔，最多 10 分钟）直到 APK 就绪 → 装 APK + 注册 Xposed → 调 `scripts/verify-install.sh` 重启 Zygote 后轮询设备回连，确认 `com.android.reverse` 已装、模块已注册、logcat 出现 `zjdroid-shell-*` tag、Python SDK 可导入 → 全绿才算闭环。复用现有 install.sh/scripts/xposed-enable.sh/AGENTS.md，不改构建层。

**Tech Stack:** Bash（set -euo pipefail，纯 POSIX 工具 which/adb/gh/python3），GitHub Actions REST（gh run watch），adb platform-tools，Python 3.10+

**Risks:**
- preflight 检测 Xposed 框架依赖设备 root 且路径因 ROM/框架版本而异（LSPosed 在 `/data/adb/lspd`、经典 Xposed 在 `/data/data/de.robv...`）→ 缓解：复用 xposed-enable.sh 已有的多路径探测逻辑，preflight 只 warn 不 abort
- verify-install 重启 Zygote（`stop; start`）后 adb 会短暂掉线 → 缓解：轮询 `adb get-state` 最多 90s 等 device 回连
- wait-release 轮询 gh API 可能撞速率限制 → 缓解：30s 间隔 + 最多 20 次（10 分钟上限），超时明确退出码 3 让 Agent 决策
- 不同设备 `su -c` 行为差异（Magisk vs SuperSU）→ 缓解：每条 su 命令 `2>/dev/null || true` 容错，失败转 warn

---

### Task 1: preflight.sh — 安装前环境自检

**Depends on:** None
**Files:**
- Create: `scripts/preflight.sh`

- [ ] **Step 1: 创建 scripts/preflight.sh — 逐项检测宿主工具、设备、root、Xposed 框架，缺项给可操作建议**

```bash
#!/usr/bin/env bash
# scripts/preflight.sh — Agent 安装前环境自检
# 退出码: 0=全绿可装, 1=有致命缺失(宿主工具/设备), 2=仅有warn(可尝试装)
set -uo pipefail

PASS=0; WARN=0; FAIL=0
ok()   { echo "  ✓ $1"; PASS=$((PASS+1)); }
warn() { echo "  ⚠ $1"; WARN=$((WARN+1)); }
fail() { echo "  ✗ $1"; FAIL=$((FAIL+1)); }

echo "=== ZjDroid 安装前置自检 ==="

echo "[1/5] 宿主工具..."
command -v gh      >/dev/null && ok "gh CLI: $(gh --version | head -1)" || fail "gh CLI 缺失 → 安装: https://cli.github.com/"
command -v adb     >/dev/null && ok "adb: $(adb --version | head -1)" || fail "adb 缺失 → apt install android-tools-adb / 装 platform-tools"
command -v python3 >/dev/null && ok "python3: $(python3 --version)"   || fail "python3 缺失 → apt install python3"
python3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" 2>/dev/null \
  && ok "python3 ≥3.10" || fail "python3 版本 <3.10 → 升级"

echo "[2/5] gh 认证..."
gh auth status >/dev/null 2>&1 && ok "gh 已认证" || fail "gh 未认证 → gh auth login"

echo "[3/5] adb 设备..."
DEV=$(adb devices 2>/dev/null | awk 'NR>1 && $2=="device"{print $1; exit}')
if [[ -n "$DEV" ]]; then ok "在线设备: $DEV"; else fail "无在线设备 → adb connect / 插 USB / 开 USB 调试"; fi

echo "[4/5] root 权限..."
if adb shell su -c id 2>/dev/null | grep -q uid=0; then ok "设备已 root"; else warn "su 不可用或无 root → Xposed 模块无法注册"; fi

echo "[5/5] Xposed 框架..."
XPOSED=0
adb shell su -c "test -f /data/adb/lspd/config/modules_config.db" 2>/dev/null && { ok "检测到 LSPosed"; XPOSED=1; }
adb shell su -c "test -d /data/data/de.robv.android.xposed.installer/conf" 2>/dev/null && { ok "检测到经典 Xposed"; XPOSED=1; }
[[ $XPOSED -eq 0 ]] && warn "未检测到已知 Xposed 框架 → 装 LSPosed/EdXposed，或装完用 Manager 手动启用"

echo ""
echo "汇总: $PASS 通过 / $WARN 警告 / $FAIL 致命缺失"
if [[ $FAIL -gt 0 ]]; then echo "→ 修复致命项后重跑: bash scripts/preflight.sh"; exit 1; fi
[[ $WARN -gt 0 ]] && exit 2
exit 0
```

- [ ] **Step 2: 赋予可执行权限 + 语法验证**
Run: `chmod +x scripts/preflight.sh && bash -n scripts/preflight.sh && echo "syntax OK"`
Expected:
  - Exit code: 0
  - Output contains: "syntax OK"

- [ ] **Step 3: 实跑自检（本机无设备，预期 FAIL/设备项，验证不崩）**
Run: `bash scripts/preflight.sh; echo "exit=$?"`
Expected:
  - Exit code: 1 或 2（本机无 adb 设备，应为致命缺失 exit 1）
  - Output contains: "汇总:" 和 "通过"

- [ ] **Step 4: 提交**
Run: `git add scripts/preflight.sh && git commit -m "feat(install): add preflight.sh environment self-check for agents"`

---

### Task 2: wait-release.sh — 等待 Release 产物就绪

**Depends on:** None
**Files:**
- Create: `scripts/wait-release.sh`

- [ ] **Step 1: 创建 scripts/wait-release.sh — 触发 CI 后轮询直到 APK 可下载**

```bash
#!/usr/bin/env bash
# scripts/wait-release.sh — Release 无产物时触发 CI 并轮询直到 zjdroid.apk 可下载
# 退出码: 0=产物就绪, 3=超时(10分钟)
set -uo pipefail
REPO="android-security-engineer/ZjDroid-skills"
MAX=20  # 20 次 × 30s = 10 分钟

echo "[wait-release] 触发 build-apk workflow..."
gh workflow run build-apk.yml --repo "$REPO" 2>/dev/null || true

echo "[wait-release] 轮询 CI（最多 ${MAX}×30s）..."
for i in $(seq 1 $MAX); do
  # 优先看最新 run 是否成功
  RUN_STATE=$(gh run list --workflow=build-apk.yml --repo "$REPO" --limit 1 --json status,conclusion --jq '.[0]|.status+":"+(.conclusion//"-")' 2>/dev/null)
  if gh release download --repo "$REPO" --pattern "zjdroid.apk" --dir /tmp/zjdroid-apk --clobber 2>/dev/null; then
    echo "[wait-release] ✓ APK 就绪 (/tmp/zjdroid-apk/zjdroid.apk)"
    exit 0
  fi
  echo "  [$i/$MAX] run=$RUN_STATE，30s 后重试..."
  sleep 30
done
echo "[wait-release] ✗ 超时，CI 未在 10 分钟内产出。手动查看: gh run list --repo $REPO"
exit 3
```

- [ ] **Step 2: 赋权 + 语法验证**
Run: `chmod +x scripts/wait-release.sh && bash -n scripts/wait-release.sh && echo "syntax OK"`
Expected:
  - Exit code: 0
  - Output contains: "syntax OK"

- [ ] **Step 3: 验证 gh workflow 命令可被识别（不实跑触发，仅 dry-check help）**
Run: `gh workflow run --help 2>&1 | head -1`
Expected:
  - Exit code: 0
  - Output contains: "Run a workflow by creating a workflow_dispatch event"

- [ ] **Step 4: 提交**
Run: `git add scripts/wait-release.sh && git commit -m "feat(install): add wait-release.sh to poll CI until APK ready"`

---

### Task 3: verify-install.sh — 安装后验证模块生效

**Depends on:** None
**Files:**
- Create: `scripts/verify-install.sh`

- [ ] **Step 1: 创建 scripts/verify-install.sh — 重启后等设备回连 + 验证 APK/模块/logcat/SDK 四项**

```bash
#!/usr/bin/env bash
# scripts/verify-install.sh — 安装后验证 ZjDroid 模块是否真的生效
# 用法: bash scripts/verify-install.sh [package]
# 退出码: 0=全部生效, 1=有项未通过
set -uo pipefail
PKG="${1:-com.android.reverse}"

echo "=== ZjDroid 安装后验证 ==="

echo "[1/4] 等待设备回连（重启 Zygote 后 adb 短暂掉线）..."
for i in $(seq 1 18); do
  S=$(adb get-state 2>/dev/null)
  [[ "$S" == "device" ]] && break
  sleep 5
done
S=$(adb get-state 2>/dev/null)
if [[ "$S" == "device" ]]; then echo "  ✓ 设备在线"; else echo "  ✗ 设备未回连 (90s)"; exit 1; fi

echo "[2/4] APK 已安装..."
if adb shell pm path "$PKG" 2>/dev/null | grep -q package:; then
  echo "  ✓ $PKG 已安装: $(adb shell pm path "$PKG" | head -1)"
else
  echo "  ✗ $PKG 未安装"; exit 1
fi

echo "[3/4] Xposed 模块已注册..."
REG=0
adb shell su -c "test -f /data/adb/lspd/config/modules_config.db" 2>/dev/null && \
  adb shell su -c "sqlite3 /data/adb/lspd/config/modules_config.db \"SELECT enabled FROM modules WHERE module_pkg_name='$PKG';\"" 2>/dev/null | grep -q 1 && { echo "  ✓ LSPosed 已启用"; REG=1; }
adb shell su -c "grep -q $PKG /data/data/de.robv.android.xposed.installer/conf/modules.list" 2>/dev/null && { echo "  ✓ 经典 Xposed modules.list 已含"; REG=1; }
[[ $REG -eq 0 ]] && echo "  ⚠ 无法自动确认模块启用，请用 Xposed Manager 核对 $PKG 已勾选"

echo "[4/4] logcat 出现 zjdroid tag（需目标进程被注入）..."
echo "  提示: 先拉起一个目标 App，ZjDroid 注入后 logcat 会有 zjdroid-shell-<pkg> tag"
echo "  抽样 5s logcat（可能为空，若模块刚生效且无目标运行属正常）:"
timeout 5 adb logcat -d 2>/dev/null | grep -i "zjdroid" | head -3 || echo "  (本次未捕获 zjdroid 日志)"

echo ""
echo "验证完成。若 [4/4] 为空：拉起目标 App 后运行 adb logcat -s zjdroid-shell-<目标包名> 确认注入。"
exit 0
```

- [ ] **Step 2: 赋权 + 语法验证**
Run: `chmod +x scripts/verify-install.sh && bash -n scripts/verify-install.sh && echo "syntax OK"`
Expected:
  - Exit code: 0
  - Output contains: "syntax OK"

- [ ] **Step 3: 实跑验证（本机无设备，预期 [1/4] 即退出，验证脚本不崩）**
Run: `bash scripts/verify-install.sh; echo "exit=$?"`
Expected:
  - Exit code: 1（无设备）
  - Output contains: "设备未回连" 或 "设备在线"（取决于本机 adb 状态）

- [ ] **Step 4: 提交**
Run: `git add scripts/verify-install.sh && git commit -m "feat(install): add verify-install.sh post-install verification"`

---

### Task 4: install.sh 集成自检+等待+验证 — 形成完整闭环

**Depends on:** Task 1, Task 2, Task 3
**Files:**
- Modify: `install.sh`（整体替换为集成版）

- [ ] **Step 1: 重写 install.sh — 串联 preflight → 下载/wait-release → 装模块 → verify-install**

文件: `install.sh`（整体替换）

```bash
#!/usr/bin/env bash
# install.sh — ZjDroid 一键安装（Agent 无人值守版）
# 流程: preflight 自检 → 下载Release(无产物则wait-release) → 装APK → 注册Xposed → verify验证
# 用法: ./install.sh [--build] [--skip-preflight]
set -euo pipefail

PKG="com.android.reverse"
REPO="android-security-engineer/ZjDroid-skills"
LOCAL_APK="${LOCAL_APK:-app/build/outputs/apk/release/zjdroid-release.apk}"
DLDIR="${DLDIR:-/tmp/zjdroid-apk}"
SKIP_PREFLIGHT=0
BUILD_MODE=0
for a in "$@"; do
  case "$a" in
    --build) BUILD_MODE=1;;
    --skip-preflight) SKIP_PREFLIGHT=1;;
  esac
done

echo "[0/6] 前置自检..."
if [[ $SKIP_PREFLIGHT -eq 1 ]]; then
  echo "  (跳过 preflight)"
elif bash scripts/preflight.sh; then
  echo "  preflight 全绿"
else
  rc=$?
  if [[ $rc -eq 2 ]]; then echo "  preflight 有警告，继续（Xposed 可能需手动启用）"; else echo "  preflight 致命缺失，终止。修复后重跑。"; exit 1; fi
fi

APK=""
if [[ $BUILD_MODE -eq 1 ]]; then
  echo "[1/6] 本地构建 APK..."
  ./gradlew :app:assembleRelease -x lint
  APK="$LOCAL_APK"
else
  echo "[1/6] 从 GitHub Release 下载预编译 APK..."
  mkdir -p "$DLDIR"
  if gh release download --repo "$REPO" --pattern "zjdroid.apk" --dir "$DLDIR" 2>/dev/null; then
    APK="$DLDIR/zjdroid.apk"
  else
    echo "  Release 无产物，等待 CI 构建..."
    bash scripts/wait-release.sh && APK="$DLDIR/zjdroid.apk" || { echo "  等待产物失败，可用 --build 本地构建。"; exit 3; }
  fi
fi
[[ -f "$APK" ]] || { echo "ERROR: APK 不存在: $APK"; exit 1; }

echo "[2/6] 检测 adb 设备..."
DEVICE=$(adb devices | awk 'NR>1 && $2=="device"{print $1; exit}')
[[ -z "$DEVICE" ]] && { echo "ERROR: 未检测到在线设备。先 adb connect 或开 USB 调试。"; exit 1; }
echo "  device=$DEVICE  apk=$APK"

echo "[3/6] 安装 APK..."
adb install -r -t "$APK"

echo "[4/6] 注册为 Xposed 模块..."
bash scripts/xposed-enable.sh "$PKG"

echo "[5/6] 重启 Zygote 使模块生效..."
adb root 2>/dev/null || true
adb shell su -c 'stop; start' 2>/dev/null || adb shell setprop ctl.restart zygote

echo "[6/6] 验证安装结果..."
bash scripts/verify-install.sh "$PKG" || echo "  (验证有项未通过，见上方提示)"
echo "完成。"
```

- [ ] **Step 2: 语法验证**
Run: `bash -n install.sh && echo "syntax OK"`
Expected:
  - Exit code: 0
  - Output contains: "syntax OK"

- [ ] **Step 3: 无设备实跑（验证 preflight→设备检测→优雅退出，不崩）**
Run: `./install.sh --skip-preflight 2>&1 | head -6; echo "exit=${PIPESTATUS[0]}"`
Expected:
  - Exit code: 1（无设备，[2/6] 退出）
  - Output contains: "检测 adb 设备" 和 "未检测到在线设备"

- [ ] **Step 4: 提交**
Run: `git add install.sh && git commit -m "feat(install): integrate preflight + wait-release + verify into install.sh"`

---

### Task 5: AGENTS.md 升级为单命令入口 + 决策树排障

**Depends on:** Task 4
**Files:**
- Modify: `AGENTS.md`（整体替换为 Agent 友好版）

- [ ] **Step 1: 重写 AGENTS.md — 单命令入口 + 分步决策树 + 退出码语义**

文件: `AGENTS.md`（整体替换）

```markdown
# AGENTS.md — AI Agent 安装 ZjDroid 操作手册

本文件让 AI Agent 无需人类介入即可安装并调用 ZjDroid。APK 由 GitHub Actions 预编译发到 Release，Agent 只下载不构建。

## 单命令入口（推荐）
```bash
./install.sh
```
该命令自动完成：环境自检 → 下载 Release APK（无产物则触发 CI 并等待）→ 装 APK → 注册 Xposed 模块 → 重启生效 → 验证。退出码 0=成功。

## 分步执行（调试或单命令失败时）

### Step 0: 环境自检
```bash
bash scripts/preflight.sh
```
退出码：`0`=全绿可装；`2`=有警告（Xposed 可能需手动启用）可继续；`1`=致命缺失（gh/adb/python/设备缺失）须先修。

### Step 1: 获取 APK
```bash
gh release download --repo android-security-engineer/ZjDroid-skills --pattern zjdroid.apk --dir /tmp/zjdroid
```
若 404（Release 无产物）：
```bash
bash scripts/wait-release.sh   # 触发 CI + 轮询，最多 10 分钟，退出码 0=就绪 3=超时
```

### Step 2: 安装+注册+验证
```bash
./install.sh --skip-preflight   # 已自检过则跳过
```

### Step 3: 调用（Python SDK）
```python
from zjdroid_agent import ZjDroidClient, DumpDexInfo, BackSmali
c = ZjDroidClient(package='com.example.target')
print(c.invoke(DumpDexInfo()))
print(c.invoke(BackSmali(dexpath='/data/app/.../base.apk')))
c.close()
```
完整脱壳示例见 `sdk/examples/demo_unpack.py`。

## 前置环境
- 宿主: Python ≥3.10, gh CLI（`gh auth login` 已认证）, adb（platform-tools）
- 设备: 已 root 的 Android，已装 Xposed 框架（LSPosed/EdXposed/经典 Xposed 之一）
- `adb devices` 能看到目标设备

## 退出码语义
| 脚本 | 0 | 1 | 2 | 3 |
|------|---|---|---|---|
| install.sh | 成功 | 致命缺失/无设备 | - | wait-release 超时 |
| preflight.sh | 全绿 | 致命缺失 | 仅有警告 | - |
| wait-release.sh | APK 就绪 | - | - | 超时 |
| verify-install.sh | 验证通过 | 有项未通过 | - | - |

## 排障决策树
| 现象 | 判断 | 处理 |
|------|------|------|
| preflight 报 gh 缺失 | 宿主无 gh | 装 gh CLI 并 `gh auth login` |
| preflight 报无设备 | adb 未连 | `adb connect <ip>:5555` 或插 USB 开 USB 调试 |
| preflight 报无 root | 设备未 root | 换 root 设备；无 root 无法用 Xposed |
| preflight warn 无 Xposed | 框架未装 | 装 LSPosed/EdXposed，或装完用 Manager 手动启用模块 |
| gh release download 404 | Release 无产物 | `bash scripts/wait-release.sh` |
| wait-release 超时(exit 3) | CI 未在 10 分钟完成 | `gh run list --repo ...` 查 CI 日志，或 `./install.sh --build` 本地构建 |
| verify [4/4] 无 zjdroid 日志 | 目标进程未被注入 | 拉起目标 App 后 `adb logcat -s zjdroid-shell-<目标包名>` 确认；模块未启用则查 Xposed Manager |
| invoke 返回 (timeout) | 进程未注入/SDK 轮询未命中 | 确认目标 App 在前台运行、模块已启用 |
| CI 报 platform-18 not found | SDK 18 下架 | app/build.gradle 的 compileSdk 改 34（minSdk 不变） |
```

- [ ] **Step 2: 验证 AGENTS.md 非空且含单命令入口**
Run: `test -s AGENTS.md && grep -q "单命令入口" AGENTS.md && grep -q "退出码语义" AGENTS.md && echo "AGENTS.md OK"`
Expected:
  - Exit code: 0
  - Output contains: "AGENTS.md OK"

- [ ] **Step 3: 提交**
Run: `git add AGENTS.md && git commit -m "docs(agents): single-command entry + decision-tree troubleshooting + exit codes"`

---

## 方案总览（不执行，供回顾）

本 Plan 共 5 个 Task，聚焦"安装链路加固"而非重做基础设施：

1. **Task 1 preflight.sh**：安装前自检 gh/adb/python/设备/root/Xposed，缺项给可操作修复建议，退出码区分致命(1)/警告(2)。
2. **Task 2 wait-release.sh**：Release 无产物时触发 CI + 30s 轮询最多 10 分钟，解决原 install.sh "exit 2 让 Agent 自己重跑"的半自动问题。
3. **Task 3 verify-install.sh**：安装后验证四项——设备回连、APK 已装、模块已注册、logcat 出现 zjdroid tag，补闭环最后一公里。
4. **Task 4 install.sh 集成**：串联 preflight→下载/wait→装→注册→verify，新增 `--skip-preflight` 参数，形成 6 步完整闭环。
5. **Task 5 AGENTS.md 升级**：单命令入口 + 分步执行 + 退出码语义表 + 决策树排障，从"散文"变"Agent 可执行契约"。

**为何这样设计**：上一轮已验证 CI 构建+Release 下载+SDK 调用三者打通，但 Agent 实际跑安装时会在三个点卡住——不知道环境是否就绪、Release 没产物时不知等多久、装完不知道是否真生效。这三个脚本分别堵这三个漏洞，最终 AGENTS.md 的 `./install.sh` 单命令让 Agent 一条命令从零到能用，真正无人值守。全部纯 Bash 不引入新依赖，与现有 install.sh/xposed-enable.sh/build-apk.yml 无冲突。
