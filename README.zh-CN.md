# makehuman-mcp

[![CI](https://github.com/Empty100527/makehuman-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Empty100527/makehuman-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](pyproject.toml)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows-lightgrey.svg)](#环境要求)

**通过 Model Context Protocol (MCP) 让 AI 直接操控 MakeHuman Community 1.3 捏 3D 角色。**
用 MakeHuman 自己的 modifier 捏脸改体型、换装、控制相机、看真实视口截图、保存 `.mhm`、导出 OBJ / FBX / GLB —— Claude Code、Codex、Cursor 或任意 stdio MCP 客户端都能驱动。

<p>
  <img src="examples/quickstart/demo_full_body.png" width="49%" alt="示例角色全身，MakeHuman 1.3 真实视口截图">
  <img src="examples/quickstart/demo_face.png" width="49%" alt="示例角色脸部特写，MakeHuman 1.3 真实视口截图">
</p>

*以上为 `examples/quickstart/run_demo.py` 在 MakeHuman Community 1.3.0 + 插件 0.2.0 下的真实视口截图，`.mhm` 源文件在 [examples/quickstart/](examples/quickstart/)。*

[English README](README.md)

## 目录

- [它做什么](#它做什么)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [注册 MCP 服务器](#注册-mcp-服务器)
- [配置](#配置)
- [工具清单（24 个）](#工具清单24-个)
- [快速上手示例](#快速上手示例)
- [MakeHuman 深度缓冲补丁](#makehuman-深度缓冲补丁)
- [排障](#排障)
- [安全说明](#安全说明)
- [开发与测试](#开发与测试)
- [项目结构](#项目结构)
- [路线图与贡献](#路线图与贡献)
- [许可](#许可)

## 它做什么

MakeHuman 没有官方的无头建模 API 或 MCP 服务器。`makehuman-mcp` 是两段式桥：

- **MCP 服务器**（`makehuman_mcp/`，Python 3.11+）：暴露 24 个 `mh_*` 工具；
- **MakeHuman 插件**（`plugin/9_ai_mcp/`，仅用 Python 3.7 标准库）：跑在 MakeHuman 进程内，所有操作经 `mh.callAsyncThread` 投递到 Qt 主线程执行。

```
MCP 客户端 (Claude Code / Codex / Cursor / ...)
        │  stdio (MCP)
        ▼
makehuman_mcp 服务器（本仓库）
        │  NDJSON over TCP 127.0.0.1:12346
        ▼
MakeHuman 内的 9_ai_mcp 插件
        │  mh.callAsyncThread → Qt 主线程
        ▼
MakeHuman: human / modelCamera / grabScreen / 导出器
```

为什么需要它：MakeHuman 的滑条是真实的 3D morph target，自带资产能自动适配体型。通过 MCP 接给 agent 后，就能形成视觉闭环——批量改 modifier → 截视口图 → 看效果 → 再调 → 导出游戏可用资产。

## 环境要求

| 组件 | 要求 | 用途 |
|---|---|---|
| 操作系统 | Windows 10/11（正式支持） | 安装器、插件、桥 |
| MakeHuman | [MakeHuman Community 1.3.0](http://www.makehumancommunity.org/) Windows 安装版（内置 Python 3.7） | 全部功能 |
| Python / [uv](https://docs.astral.sh/uv/) | uv（或 Python 3.11+ + pip） | MCP 服务器与 CLI |
| Blender | 可选，已用 Blender 5.2 验证 | 仅 `format="glb"` 导出需要（FBX/OBJ 不需要） |

MakeHuman 插件必须保持 Python 3.7 语法兼容（MakeHuman 内嵌 Python 3.7 并在进程内加载它）；MCP 服务器本身要求 Python 3.11+。

## 快速开始

```powershell
git clone https://github.com/Empty100527/makehuman-mcp.git
cd makehuman-mcp
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` 只是薄引导，等价于：

```powershell
uv run makehuman-mcp install
```

安装器可重复运行，做三件事：

1. **部署插件**：把 `plugin/9_ai_mcp/`（含自带的 FBX→GLB 转换脚本 `fbx2glb_makehuman.py`）复制到 `<MakeHuman>\makehuman\plugins\9_ai_mcp\`；
2. **修补 MakeHuman 深度缓冲 bug**：幂等地往 `<MakeHuman>\makehuman\lib\glmodule.py` 的 `drawBegin()` 补上 `glEnable(GL_DEPTH_TEST)` / `glDepthMask(GL_TRUE)`（首次改动前备份为 `glmodule.py.bak-ai-mcp`；已打过补丁的文件跳过）；
3. **生成 / 迁移 `ai_mcp.cfg`**：按探测结果写好 MakeHuman 用户数据目录下的配置，保留有效的自定义项。

常用参数：

```powershell
uv run makehuman-mcp install --dry-run                 # 只看会改什么，不写盘
uv run makehuman-mcp install --makehuman-home "D:\Software\makehuman-community"
```

MakeHuman 通常装在 `Program Files`，请用**管理员终端**运行（或用 `-MakeHumanHome` / `--makehuman-home` 指定目录）。安装目录的探测顺序：`MH_MAKEHUMAN_HOME` → Windows 卸载注册表的 `InstallLocation` → 常见安装目录。

然后**重启 MakeHuman** 让插件加载，并检查：

```powershell
uv run makehuman-mcp doctor
```

`doctor` 检查 MakeHuman 目录、已部署插件版本、深度补丁、`ai_mcp.cfg`、converter、Blender 与实时桥；有 FAIL 时退出码非 0，`--json` 输出机器可读报告，`--offline` 跳过桥的 ping。

## 注册 MCP 服务器

任意 stdio MCP 客户端都可以。JSON 风格客户端（如 Claude Code 的 `.mcp.json`）示例：

```json
{
  "mcpServers": {
    "makehuman": {
      "command": "uv",
      "args": ["--directory", "<path-to-makehuman-mcp>", "run", "makehuman-mcp"]
    }
  }
}
```

Codex CLI（`~/.codex/config.toml`）：

```toml
[mcp_servers.makehuman]
command = "uv"
args = ["--directory", "<path-to-makehuman-mcp>", "run", "makehuman-mcp"]
```

**不带参数**运行 `makehuman-mcp` 就是启动 stdio MCP 服务器，0.2.0 不改变旧客户端的配置方式。

服务器是懒连接的：第一次调用工具时才连接 MakeHuman（`127.0.0.1:12346`）。可以手动从桌面启动 MakeHuman，也可以让 agent 调 `mh_start_makehuman`。

## 配置

### 环境变量

| 变量 | 使用方 | 作用 |
|---|---|---|
| `MH_MAKEHUMAN_HOME` | MCP 服务器、CLI | MakeHuman 安装目录（覆盖自动探测） |
| `MH_MCP_BLENDER` | MCP 服务器、CLI、插件 | GLB 导出使用的 `blender.exe` 路径 |
| `MH_MCP_USER_DIR` | MCP 服务器、CLI | MakeHuman 用户数据目录（默认 `Documents\makehuman\v1py3`） |
| `MH_MCP_DOCUMENTS_DIR` | MCP 服务器、CLI | 覆盖“文档”目录（重定向 / OneDrive 场景） |
| `MH_MCP_HOST` / `MH_MCP_PORT` | MCP 服务器 | 桥的 host/port（默认 `127.0.0.1` / `12346`） |

### `ai_mcp.cfg`（位于 MakeHuman 用户数据目录）

插件与安装器共用这个 JSON 文件；缺省项回退到下列默认值。

| 键 | 默认值 | 说明 |
|---|---|---|
| `enabled` | `true` | `false` 则下次启动 MakeHuman 时不启动桥 |
| `host` / `port` | `127.0.0.1` / `12346` | 桥监听地址 |
| `max_width` | `1280` | 截图默认宽度上限 |
| `blender` | 自动探测 | 空或文件不存在 → 自动探测（常见目录 / PATH）；`MH_MCP_BLENDER` 优先 |
| `converter` | 插件自带 `fbx2glb_makehuman.py` | 空或文件不存在 → 用插件目录下自带的转换脚本 |
| `glb_out_root` | `<用户数据目录>\exports\ai_mcp` | GLB 输出根目录；实际路径为 `<root>\<name>\<tag>\<tag>.glb`（`tag` 为 `c` 或 `nc`） |

修改 `ai_mcp.cfg` 后需重启 MakeHuman（插件启动时读取）；修改 MCP 服务器环境变量只影响新启动的服务器进程。

## 工具清单（24 个）

所有工具以 `mh_` 开头。0.1.0 的工具名与签名全部不变，0.2.0 新增 `mh_doctor`。

**状态与诊断**

| 工具 | 作用 |
|---|---|
| `mh_status` | MakeHuman 版本、身高、相机、当前装扮、已加载插件、桥状态 |
| `mh_start_makehuman` | 用自动探测到的安装目录以 DETACHED 方式拉起 MakeHuman 并等桥就绪（约 10–40 秒） |
| `mh_doctor` | 只读诊断：MakeHuman 目录、插件版本、深度补丁、`ai_mcp.cfg`、converter/Blender、桥 ping |

**Modifier（脸 / 体型）**

| 工具 | 作用 |
|---|---|
| `mh_list_modifier_groups` | 列出全部 modifier 分组名 |
| `mh_list_modifiers(group, search, limit)` | 浏览滑条：名称 / 标签 / 当前值 / 范围 |
| `mh_get_modifier(name)` | 单个 modifier 详情及同组滑条名 |
| `mh_set_modifiers(values, apply)` | 批量设置 `{"group/name": 值}`；每次调用只重算一次网格；未知名称进 `errors` 不中断 |
| `mh_set_macro(gender, age, height, weight, muscle, ethnicity)` | 宏观体型（各 0..1），一次重算 |
| `mh_reset_modifiers(group, names, all)` | 重置 modifier |
| `mh_symmetry(direction)` | 脸部/体型修饰左右镜像 |

取值域：宏滑条 `0..1`（`Age`：0 = 1 岁，0.5 ≈ 25 岁，1 = 90 岁；`Gender`：0 = 女，1 = 男）；双侧滑条 `-1..1`（名字含 `-decr|incr`）；其余单侧滑条 `0..1`。完整名如 `head/head-oval`、`nose/nose-width1-decr|incr`。

**相机与截图**

| 工具 | 作用 |
|---|---|
| `mh_camera(preset, inclination, rotation, zoom, position)` | 预设 `front/back/left/right/top/bottom/face/full-body/reset`，可叠加微调 |
| `mh_get_camera` | 读当前相机参数 |
| `mh_screenshot(max_width, square, save_path)` | 截取 3D 视口并把 PNG 返回给模型（视觉闭环主力） |

`zoom` 范围 `0.25..15`（`1` = 全身）；`face` 预设基于眼球代理 / 头部几何锚点。截图时 MakeHuman 窗口必须可见（不能最小化），因为视口是 OpenGL 控件。

**资产与装扮**

| 工具 | 作用 |
|---|---|
| `mh_list_assets(type)` | 列举 `hair/clothes/eyes/eyebrows/eyelashes/teeth/tongue/skin/pose` 资产 |
| `mh_wear_asset(type, name, path)` | 按名字/唯一子串或路径穿戴；`clothes` 可叠加多件 |
| `mh_remove_asset(type, name, all)` | 脱下单件 / 清空 slot / 还原姿势 |
| `mh_get_outfit` | 读当前全套装扮 |

**模型**

| 工具 | 作用 |
|---|---|
| `mh_save_model(name)` | 把当前角色存为 `.mhm`（MakeHuman models 目录） |
| `mh_load_model(name, path)` | 加载 `.mhm`（恢复 modifier、装扮、相机） |
| `mh_list_models` | 列出 models 目录里的 `.mhm` |

**导出**

| 工具 | 作用 |
|---|---|
| `mh_export(format, name, nc, c, out_dir)` | `obj`（快）、`fbx`（binary/cm/脚落地）或 `glb`（FBX → 无头 Blender → GLB）；`nc=true` 额外出白膜（自动卸发脱衣再穿回，适合绑骨/动画），`c=true` 出带装束版 |

GLB 默认输出到 `<用户数据目录>\exports\ai_mcp\<name>\c\c.glb` 与 `...\nc\nc.glb`，`out_dir` 可覆盖根目录。`glb` 需要 Blender，约 10–60 秒/个；`obj`/`fbx` 不需要 Blender。

**插件与逃生舱**

| 工具 | 作用 |
|---|---|
| `mh_list_plugins` | 列出 MakeHuman 已加载插件 |
| `mh_load_plugin(name)` | 动态加载被 `settings.ini` 禁用的插件 |
| `mh_run_python(code, redraw)` | 在 MakeHuman 主线程执行任意 Python（预注入 `G/app/human/mh/gui3d/os/json/importlib/getpath`） |

> AI 的改动不走 MakeHuman 撤销栈（Ctrl+Z 无法回退）。先 `mh_save_model` 存检查点，或用 `mh_reset_modifiers` / `mh_load_model` 回退。

## 快速上手示例

顶部两张图来自 [examples/quickstart/run_demo.py](examples/quickstart/run_demo.py) 在 Windows + MakeHuman Community 1.3.0 上的真实可复现运行：

```powershell
# MakeHuman 已启动并加载 9_ai_mcp 插件
uv run python examples/quickstart/run_demo.py
```

脚本从零创建原创角色 “makehuman_mcp_demo”：

1. `reset_modifiers(all=true)` 回到干净的默认人形；
2. `set_macro(gender=0, age=0.38, height=0.50, weight=0.42, muscle=0.40, ethnicity={asian:0.60, caucasian:0.40, african:0.0})`；
3. `set_modifiers` 一次批量提交 7 个脸部滑条（`head/head-oval`、`head/head-age-decr|incr`、`nose/nose-width1-decr|incr`、`nose/nose-scale-vert-decr|incr`、`mouth/mouth-scale-horiz-decr|incr`、`chin/chin-width-decr|incr`、`chin/chin-height-decr|incr`）；
4. `symmetry(left)`；
5. 装扮：`young_asian_female` 皮肤、`high-poly` 眼睛、`ponytail01` 发型、`female_casualsuit01` 衣服、`shoes01`；
6. `camera_preset(face)` → `screenshot(square=true)`；`camera_preset(full-body, zoom=1.15)` → 转 22° → 截图；
7. `save_model("makehuman_mcp_demo")` → 复制到 [examples/quickstart/demo_character.mhm](examples/quickstart/demo_character.mhm)；
8. `export_model(format="glb", name="makehuman_mcp_demo", c=true)` → 用自带 converter + 默认输出根目录，**7.2 秒**得到 24.8 MB GLB。

入库的产物：[demo_character.mhm](examples/quickstart/demo_character.mhm)、[demo_face.png](examples/quickstart/demo_face.png)、[demo_full_body.png](examples/quickstart/demo_full_body.png)、[demo_manifest.json](examples/quickstart/demo_manifest.json)。24.8 MB 的 `demo_character.glb` 可用脚本复现，作为 **v0.2.0 GitHub Release** 附件发布，不塞进 git 历史。

逐步记录见 [docs/examples/quickstart.md](docs/examples/quickstart.md)。示例使用 MakeHuman 自带资产，资产许可归原作者所有。

## MakeHuman 深度缓冲补丁

MakeHuman Community 1.3.0 alpha 用 `QOpenGLWidget` 绘制 3D 视口。Qt 的 2D 绘制共享 GL 上下文，合成控件树后会把 `GL_DEPTH_TEST` / 深度写入关掉，而 MakeHuman 只在 `OnInit()` 里开过一次深度测试 → 从第二帧起整个场景没有深度测试：眼珠、牙齿、舌头、头发会盖在脸上。

修复方式是在 `drawBegin()` 每帧清屏后恢复深度状态：

```python
glEnable(GL_DEPTH_TEST)
glDepthMask(GL_TRUE)
```

`makehuman-mcp install` 会幂等打补丁并备份原文件；MakeHuman 升级/重装后重新运行安装器即可。手动步骤、检测逻辑与回退方法见 [docs/makehuman-depth-patch.md](docs/makehuman-depth-patch.md)。

## 排障

先运行 `makehuman-mcp doctor`（CLI）或调用 `mh_doctor` 工具，它会指出到底缺哪一环。

| 症状 | 处理 |
|---|---|
| 工具报连不上 MakeHuman AI 桥 | 启动 MakeHuman（或调 `mh_start_makehuman`）；缺插件就重跑 `makehuman-mcp install`；看 `makehuman.log` 里 `ai_mcp` |
| `install` 说找不到 MakeHuman | 安装 MakeHuman Community 1.3.0，设置 `MH_MAKEHUMAN_HOME`，或传 `--makehuman-home` |
| 安装器权限错误 | 用管理员终端运行（MakeHuman 通常在 `Program Files`） |
| 更新时 `uv` 报 `makehuman-mcp.exe` 被占用 | 旧 MCP 服务器还在跑：改用 `install.ps1`（复用已有环境），或先断开 MCP 客户端、跑 `uv sync` 后再试 |
| `makehuman.log` 里 `AI MCP 端口 12346 被占用` | 改 `ai_mcp.cfg` 的 `port` 并给 MCP 服务器设 `MH_MCP_PORT`，或关掉占端口的进程 |
| 截图报窗口最小化 | 恢复 MakeHuman 窗口（最小化时 OpenGL 视口不可截取） |
| 补丁缺失 / 眼珠头发透脸 | 运行 `makehuman-mcp install`（或手动按 [docs/makehuman-depth-patch.md](docs/makehuman-depth-patch.md) 打补丁），重启 MakeHuman |
| GLB 导出报找不到 Blender | 安装 Blender，设 `MH_MCP_BLENDER` 或 `ai_mcp.cfg` 的 `blender`；FBX/OBJ 不受影响 |
| 从 0.1.0 升级后 converter 失败 | 重跑 `makehuman-mcp install`；0.2.0 把 `fbx2glb_makehuman.py` 随插件自带 |
| 修改无法 Ctrl+Z 撤销 | 预期行为——AI 改动不进 MakeHuman 撤销栈；先存 `.mhm` 或用重置/重载回退 |
| 提示插件版本不匹配 | 更新仓库后重新运行 `makehuman-mcp install` |

日志位置：MakeHuman 用户数据目录下的 `makehuman.log`（搜 `ai_mcp`）。

## 安全说明

- 桥监听 `127.0.0.1:12346`，明文 TCP **无鉴权**；本机能访问该端口的进程都能操控 MakeHuman。不要把 `host` 改成 `0.0.0.0` 暴露到不可信网络。
- `mh_run_python` 会在 MakeHuman 进程内执行任意 Python，请把连上本服务器的 MCP 客户端视为完全可信。
- 安装器会修改 MakeHuman 安装目录内的文件（`plugins/9_ai_mcp/` 与 `lib/glmodule.py`，后者首次改动前备份为 `glmodule.py.bak-ai-mcp`）。
- 漏洞请通过 GitHub Security Advisories 私下报告，详见 [SECURITY.md](SECURITY.md)。

## 开发与测试

```powershell
git clone https://github.com/Empty100527/makehuman-mcp.git
cd makehuman-mcp
uv sync

# MCP 服务器 / CLI 单测（44 项；用假桥，不需要启动 MakeHuman）
uv run pytest tests -q

# 插件离线测试（39 项）——用 MakeHuman 内嵌的 Python 3.7 跑
& "<MakeHuman>\Python\python.exe" plugin\offline_test.py

# 针对运行中的 MakeHuman 的端到端检查（截图写到 --out-dir 或临时目录）
uv run python e2e_check.py --out-dir .\tmp_e2e

# 复现快速上手示例产物
uv run python examples/quickstart/run_demo.py
```

CI（`.github/workflows/ci.yml`）在 Ubuntu 与 Windows 上用 Python 3.11/3.12 跑 MCP 单测，分别用宿主 Python 与 Python 3.7 跑插件离线测试，并用 Python 3.7 编译插件以守住内嵌运行时的语法上限。本地不装 MakeHuman 也能检查 3.7 语法门禁：

```powershell
uv run pytest tests/test_plugin_syntax.py -q
```

开发时改完插件，只需 `uv run makehuman-mcp install` 再重启 MakeHuman。架构说明、编码规则和 PR 清单见 [CONTRIBUTING.md](CONTRIBUTING.md)，版本历史见 [CHANGELOG.md](CHANGELOG.md)。

## 项目结构

```
makehuman_mcp/                 MCP 服务器 + CLI（Python 3.11+）
  __init__.py                  入口：无参启动服务器 | install | doctor | --version
  tools.py                     24 个 MCP 工具（mh_*）
  client.py                    NDJSON over TCP 客户端：懒连接、超时、断线重连
  discovery.py                 MakeHuman / Blender / 用户目录探测 + 环境变量覆盖
  installer.py                 插件部署、glmodule 补丁、ai_mcp.cfg 迁移
  doctor.py                    本地 + 实时诊断（CLI doctor 与 mh_doctor 共用）
plugin/
  9_ai_mcp/                    MakeHuman 插件（仅 Python 3.7 标准库）
    __init__.py, server.py     TCP 服务线程 + 主线程投递
    ops.py                     全部 op（modifier、资产、相机、导出……）
    state.py                   配置与导出路径解析
    fbx2glb_makehuman.py       插件自带的 Blender 侧 FBX → GLB 转换脚本
  offline_test.py              插件离线测试（39 项，真实 TCP 往返）
tests/                         MCP 服务器 / CLI / 探测 / 安装器 / 诊断的 pytest 单测
examples/quickstart/           真实示例脚本 + 生成的模型/截图/清单
skills/makehuman-mcp/          Agent Skill（SKILL.md），供 Claude Code / Codex / Cursor 安装
docs/                          深度补丁说明、示例记录、路线图、发布说明
install.ps1                    Windows 一键引导脚本
```

## 路线图与贡献

见 [docs/ROADMAP.md](docs/ROADMAP.md)（近期：Windows 可靠性、安装器边缘情况、更多真实用例；远期：探索跨平台支持）。欢迎提 issue 和 PR——尤其是带 `makehuman-mcp doctor --json` 输出的可复现 bug、真实导出失败案例，以及来自实际使用的文档修正。提 PR 前请先看 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可

[MIT](LICENSE) © 2026 Empty100527
