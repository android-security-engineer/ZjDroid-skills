# ZjDroid 端到端安装测试闭环 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: `superpowers:subagent-driven-development`
> Steps use checkbox (`- [ ]`) syntax.

**Goal:** 在本机 redroid 云手机上跑通 ZjDroid 的端到端安装闭环：Release 下载 APK → check-apk 校验 → adb install 到 redroid → 确认 `pm path com.android.reverse` 存在。沿途发现问题（签名/su 语法/脚本兼容）就修，重跑直至装上。APK 先用未签名（对齐用户"先做未签名"意图），装不上再加签名。

**Architecture:** 数据流：GitHub Release 的 `zjdroid.apk`（CI 已预构建）→ `gh release download` 到本地 → `check-apk.sh` 校验完整性 → `adb install -r -t` 推到 redroid（192.168.1.90:5555，Android 13，已 `adb root`）→ `adb shell pm path com.android.reverse` 确认安装成功 → `adb uninstall` 清理。关键组件：`scripts/e2e-test.sh`（编排上述链路，每步打印 ✓/✗，失败即停并报告）。**为何这样做**：本地 gradle distribution 下载中断（`.zip.part`）无法本地构建，但 Release 已有预构建 APK——正好验证用户设计的"Agent 下现成 Release 包"路径；redroid 完全 root 但无 Xposed 框架，e2e 聚焦"APK 能否装上"（用户原话"能不能安装成功"），模块生效属后续。

**Tech Stack:** Bash（adb install/pm path/uninstall，gh release download），redroid 13 x86_64（adb root 直接 uid=0，su 0 语法非 su -c），GitHub Release（softprops/action-gh-release 预构建 zjdroid.apk），AGP 7.4.2 release buildType 无 signingConfig（当前未签名）

**Risks:**
- 未签名 release APK 在 Android 13 redroid 上 `adb install` 可能被拒（Android 7+ 偏好 v2 签名）→ 缓解：先试未签名；若失败，给 app/build.gradle release 加 debug signingConfig，重构建发版再装
- redroid `su -c` 语法无效（实测 `su 0 cmd` 可用、`su -c` 报 invalid uid/gid）→ 缓解：T3 修正 xposed-enable.sh/verify-install.sh 的 su 调用
- redroid 无 Xposed 框架，模块装上但不注入 → 缓解：e2e 不验证注入（仅验证安装成功），记录为已知后续事项
- 本地 gradle 构建不通（distribution 下载中断）→ 缓解：e2e 用 Release 已有 APK，不依赖本地构建；若需重构建（如加签名），走 CI 而非本地

---

### Task 1: e2e-test.sh — 端到端安装测试编排脚本

**Depends on:** None
**Files:**
- Create: `scripts/e2e-test.sh`

- [ ] **Step 1: 创建 scripts/e2e-test.sh — 编排 下载→校验→安装→确认→清理 全链路**

```bash
#!/usr/bin/env bash
# scripts/e2e-test.sh — ZjDroid 端到端安装测试
# 链路: 下载Release APK → check-apk校验 → adb install → pm path确认 → uninstall清理
# 用法: bash scripts/e2e-test.sh
# 退出码: 0=安装成功, 1=任一环节失败
set -uo pipefail
REPO="android-security-engineer/ZjDroid-skills"
PKG="com.android.reverse"
DLDIR="${DLDIR:-/tmp/zjdroid-e2e}"
APK="$DLDIR/zjdroid.apk"

mkdir -p "$DLDIR"
echo "=== ZjDroid 端到端安装测试 ==="

echo "[1/5] 下载 Release APK..."
if ! gh release download --repo "$REPO" --pattern "zjdroid.apk" --dir "$DLDIR" --clobber; then
  echo "  ✗ 下载失败（Release 无产物？）"; exit 1
fi
echo "  ✓ 已下载: $APK ($(stat -c%s "$APK" 2>/dev/null || stat -f%z "$APK") bytes)"

echo "[2/5] 校验 APK 产物..."
if ! bash scripts/check-apk.sh "$APK"; then
  echo "  ✗ 产物校验失败"; exit 1
fi
echo "  ✓ 产物校验通过"

echo "[3/5] 检测 adb 设备..."
DEVICE=$(adb devices | awk 'NR>1 && $2=="device"{print $1; exit}')
if [[ -z "$DEVICE" ]]; then echo "  ✗ 无在线设备"; exit 1; fi
echo "  ✓ 设备: $DEVICE"

echo "[4/5] 安装 APK 到设备..."
adb uninstall "$PKG" >/dev/null 2>&1 || true   # 先清理旧装
if adb install -r -t "$APK" 2>&1 | tee /tmp/zjdroid-install.log | tail -3; then
  echo "  ✓ install 命令退出 0"
else
  echo "  ✗ install 失败，日志见 /tmp/zjdroid-install.log"; exit 1
fi

echo "[5/5] 确认安装成功（pm path）..."
INSTALLED=$(adb shell pm path "$PKG" 2>/dev/null | head -1)
if [[ -n "$INSTALLED" ]]; then
  echo "  ✓ 安装成功: $INSTALLED"
  echo ""
  echo "=== E2E 结果: SUCCESS ==="
  # 清理（保留卸载可选，默认卸载以保持设备干净）
  adb uninstall "$PKG" >/dev/null 2>&1 && echo "(已卸载清理 $PKG)"
  exit 0
else
  echo "  ✗ pm path 未找到 $PKG，安装未生效"
  echo "=== E2E 结果: FAILED ==="
  exit 1
fi
```

- [ ] **Step 2: 赋权 + 语法验证**
Run: `chmod +x scripts/e2e-test.sh && bash -n scripts/e2e-test.sh && echo "syntax OK"`
Expected:
  - Exit code: 0
  - Output contains: "syntax OK"

- [ ] **Step 3: 提交**
Run: `git add scripts/e2e-test.sh && git commit -m "feat(e2e): add e2e-test.sh end-to-end install test orchestration"`

---

### Task 2: 首次跑 e2e — 用未签名 Release APK 试装 redroid

**Depends on:** Task 1
**Files:** None（仅运行验证）

- [ ] **Step 1: 确保 adb root（redroid 需 root 装 system 修改类 App）**
Run: `adb root && adb wait-for-device && adb shell id`
Expected:
  - Exit code: 0
  - Output contains: "uid=0(root)"

- [ ] **Step 2: 跑 e2e-test.sh — 首次尝试未签名 APK 安装**
Run: `bash scripts/e2e-test.sh; echo "e2e exit=$?"`
Expected:
  - Exit code: 0 或 1（首次预期可能失败，记录失败点）
  - Output contains: "=== ZjDroid 端到端安装测试 ==="
  - 若失败：记录 [4/5] install 的错误日志（Failure [INSTALL_PARSE_FAILED_*] 或 Failure [INSTALL_FAILED_*]）

- [ ] **Step 3: 若 Step 2 失败，查看 install 错误详情**
Run: `cat /tmp/zjdroid-install.log 2>/dev/null; echo "---"; adb shell pm path com.android.reverse 2>&1`
Expected:
  - 输出 install 的具体错误（如 `Failure [INSTALL_PARSE_FAILED_NO_CERTIFICATES]` 表示未签名被拒）
  - 记录错误码用于 Task 3 修复决策

---

### Task 3: 修复 e2e 暴露的问题（签名 / su 语法）

**Depends on:** Task 2
**Files:**
- Modify: `app/build.gradle`（仅当未签名被拒时，给 release 加 debug signingConfig）
- Modify: `scripts/xposed-enable.sh`（su -c → 兼容 redroid）
- Modify: `scripts/verify-install.sh`（su -c → 兼容 redroid）

**说明：** 本 Task 的具体步骤取决于 Task 2 暴露的实际问题。以下覆盖最可能的两类问题。执行时根据 Task 2 的实际错误码只执行相关 Step。

- [ ] **Step 1（条件）: 若未签名 APK 被拒（INSTALL_PARSE_FAILED_NO_CERTIFICATES）— 给 release 加 debug 签名**

文件: `app/build.gradle`（替换 buildTypes 区块，第 34-39 行）

```gradle
    buildTypes {
        release {
            minifyEnabled false
            proguardFiles getDefaultProguardFile('proguard-android.txt'), '../proguard-project.txt'
            // 未签名 APK 在 Android 7+ 装不上，release 复用 debug 签名让产物可直接 adb install。
            // 正式发布时替换为专用 release keystore。
            signingConfig signingConfigs.debug
        }
    }
```

需在 `android {}` 块内确保有 debug signingConfig（AGP 默认隐式提供 `signingConfigs.debug`，无需额外声明）。

- [ ] **Step 2（条件）: 若签名改动后需重构建发版 — 触发 CI 并等待新 Release**
Run: `gh workflow run build-apk.yml --repo android-security-engineer/ZjDroid-skills -f tag=e2e-test-v1 && bash scripts/wait-release.sh`
Expected:
  - Exit code: 0（wait-release 轮询到新 APK）
  - Output contains: "APK 就绪"

- [ ] **Step 3: 修正 xposed-enable.sh 的 su 语法 — 兼容 redroid（su 0 而非 su -c）**

文件: `scripts/xposed-enable.sh`（替换 su -c 调用为兼容写法）

```bash
#!/usr/bin/env bash
# scripts/xposed-enable.sh — 把指定包名注册为 Xposed 模块
set -euo pipefail
PKG="$1"

# 兼容多设备: 优先 adb root 后直跑(root shell), 回退 su 0(redroid/Magisk), 再回退 su -c(经典)
_sh() { adb shell "$1" 2>/dev/null; }
_su() {
  # 已 adb root 时 shell 即 root; 否则试 su 0 / su -c
  if adb shell id 2>/dev/null | grep -q 'uid=0'; then adb shell "$1" 2>/dev/null;
  elif adb shell "su 0 $1" 2>/dev/null | grep -q .; then :;
  else adb shell "su -c '$1'" 2>/dev/null; fi
}

# 路径1: LSPosed（管理端 scope）
LSPOSED_DB=/data/adb/lspd/config/modules_config.db
if _su "test -f $LSPOSED_DB"; then
  echo "  检测到 LSPosed，写入 scope..."
  _su "sqlite3 $LSPOSED_DB \"INSERT OR REPLACE INTO modules(module_pkg_name,enabled) VALUES('$PKG',1);\"" \
    || echo "  WARN: LSPosed 自动注册失败，请用 LSPosed Manager 手动勾选 $PKG"
  exit 0
fi

# 路径2: 经典 Xposed（写 modules.list）
ML=/data/data/de.robv.android.xposed.installer/conf/modules.list
if _su "test -d $(dirname $ML)"; then
  echo "  检测到经典 Xposed，追加 modules.list..."
  APK_PATH=$(adb shell pm path "$PKG" | head -1 | sed 's/package://')
  _su "grep -q '$PKG' $ML 2>/dev/null || echo '$APK_PATH' >> $ML"
  exit 0
fi

echo "  WARN: 未检测到已知 Xposed 框架。请手动在 Xposed Manager 中启用 $PKG。"
```

- [ ] **Step 4: 修正 verify-install.sh 的 su 语法 — 同样兼容**

文件: `scripts/verify-install.sh`（替换 `[3/4] Xposed 模块已注册` 区块的 su 调用）

```bash
echo "[3/4] Xposed 模块已注册..."
# 兼容: adb root 后 shell 即 root, 否则 su 0 / su -c
if adb shell id 2>/dev/null | grep -q 'uid=0'; then SU_PREFIX=""; else SU_PREFIX="su 0 "; fi
REG=0
adb shell "${SU_PREFIX}test -f /data/adb/lspd/config/modules_config.db" 2>/dev/null && \
  adb shell "${SU_PREFIX}sqlite3 /data/adb/lspd/config/modules_config.db \"SELECT enabled FROM modules WHERE module_pkg_name='$PKG';\"" 2>/dev/null | grep -q 1 && { echo "  ✓ LSPosed 已启用"; REG=1; }
adb shell "${SU_PREFIX}grep -q $PKG /data/data/de.robv.android.xposed.installer/conf/modules.list" 2>/dev/null && { echo "  ✓ 经典 Xposed modules.list 已含"; REG=1; }
[[ $REG -eq 0 ]] && echo "  ⚠ 无法自动确认模块启用（设备可能无 Xposed 框架），请用 Xposed Manager 核对 $PKG 已勾选"
```

- [ ] **Step 5: 语法验证修改后的脚本**
Run: `bash -n scripts/xposed-enable.sh && bash -n scripts/verify-install.sh && bash -n scripts/e2e-test.sh && echo "all syntax OK"`
Expected:
  - Exit code: 0
  - Output contains: "all syntax OK"

- [ ] **Step 6: 提交**
Run: `git add app/build.gradle scripts/xposed-enable.sh scripts/verify-install.sh && git commit -m "fix(e2e): debug-sign release APK + redroid-compatible su syntax in scripts

- release 复用 debug 签名(未签名 APK 在 Android 7+ 装不上)
- xposed-enable.sh/verify-install.sh 的 su -c 改为兼容 redroid(adb root 直跑/su 0/su -c 回退)"`

---

### Task 4: 重跑 e2e 直至全绿 + 沉淀结论到 AGENTS.md

**Depends on:** Task 3
**Files:**
- Modify: `AGENTS.md`（新增"端到端测试"小节，记录 redroid 验证结论）

- [ ] **Step 1: 重跑 e2e-test.sh — 验证修复后流程跑通**
Run: `bash scripts/e2e-test.sh; echo "e2e exit=$?"`
Expected:
  - Exit code: 0
  - Output contains: "=== E2E 结果: SUCCESS ===" 和 "安装成功"

- [ ] **Step 2: 若仍失败，回到 Task 3 针对新错误修复，再重跑（最多 3 轮）**
Run: `bash scripts/e2e-test.sh; echo "retry exit=$?"`
Expected:
  - 每轮记录失败点；3 轮内达到 exit 0

- [ ] **Step 3: 修改 AGENTS.md — 新增"端到端测试"小节记录 redroid 验证结论**

文件: `AGENTS.md`（在 `## 排障决策树` 之前插入新小节）

```markdown
## 端到端测试（redroid 验证）

在本机 redroid 云手机（Android 13, x86_64, 已 root）上验证完整安装闭环：

```bash
bash scripts/e2e-test.sh
```

该脚本编排：下载 Release APK → `check-apk.sh` 校验 → `adb install` → `pm path` 确认 → 卸载清理。退出码 0 = 安装成功。

已验证结论：
- redroid 通过 `adb root` 即可获得 root shell（uid=0），无需 `su -c`（redroid 的 su 用 `su 0` 语法）。
- release APK 复用 debug 签名（未签名在 Android 7+ 装不上），`adb install -r -t` 可直接装。
- redroid 默认未装 Xposed 框架：APK 能装上但模块不注入。要真正用 ZjDroid，需先在 redroid 装 LSPosed/EdXposed。
```

- [ ] **Step 4: 验证 AGENTS.md 含端到端小节**
Run: `grep -q "端到端测试" AGENTS.md && grep -q "redroid" AGENTS.md && echo "AGENTS.md e2e section OK"`
Expected:
  - Exit code: 0
  - Output contains: "AGENTS.md e2e section OK"

- [ ] **Step 5: 提交**
Run: `git add AGENTS.md && git commit -m "docs(agents): document e2e test on redroid + verified conclusions"`

---

## 方案总览（不执行，供回顾）

本 Plan 共 4 个 Task，聚焦"跑通端到端安装闭环"而非堆代码：

1. **Task 1 e2e-test.sh**：编排 下载→check-apk→install→pm path 确认→清理，每步 ✓/✗，失败即停报告。
2. **Task 2 首次跑 e2e**：用未签名 Release APK 试装 redroid，记录失败点（预期可能因未签名/su 语法失败）。
3. **Task 3 修复**：覆盖两类最可能问题——未签名被拒（加 debug 签名 + 重发版）、su -c 不兼容 redroid（改 su 0/adb root）。按 Task 2 实际错误只做相关修复。
4. **Task 4 重跑至全绿 + 沉淀**：重跑 e2e 直至 SUCCESS，结论写入 AGENTS.md（含 redroid 无 Xposed 框架的已知后续事项）。

**为何这样设计**：用户要"跑通流程，发现问题就修，重跑直到通"。本 Plan 以 e2e-test.sh 为核心驱动，先跑暴露问题，再针对性修，再重跑验证——正是用户要的迭代闭环。环境已探明：redroid 完全 root（adb root 直达）、本地 gradle 构建不通但 Release 有预构建 APK（验证下载路径）、redroid 无 Xposed 框架（e2e 聚焦"装上"而非"生效"，对齐用户"能不能安装成功"原话）。APK 先未签名，装不上再加 debug 签名——渐进式对齐用户"先做未签名"意图。
