# GuideMouse MCP 4.5 预览版

[English](README.en.md) · [使用接口](接口.md) · [浏览器与 MuMu](ADAPTERS.md) · [验收记录](docs/validation.md) · [依赖与素材](THIRD_PARTY.md)

**GuideMouse 让 AI 在你的 Windows 桌面上手把手教你用软件。**

接入支持 MCP 的 AI 助手后，试着说一句「教我在 SOLIDWORKS 里画两个同心圆」。指针会标出该点哪里，中文气泡会解释每一步。跟不上时，你可以随时暂停、提问或回看讲解。

默认使用独立指针，不占用你的鼠标。需要 AI 实际点击时，再授权使用共享指针。

![在 SOLIDWORKS 草图中以原点为圆心画两个同心圆](docs/demo.gif)

[观看 4.4 版 SOLIDWORKS 实录（30 秒，MP4）](https://github.com/luolandeng/GuideMouse/releases/download/v4.4.0/GuideMouse-demo.mp4) · [下载已发布版本](https://github.com/luolandeng/GuideMouse/releases/latest)

## 快速开始

Windows x64 下安装 64 位 Python 3.11 或 3.12 和 .NET Framework 4.8。将 Windows 运行包解压到长期保留的目录，或使用仓库源码。在该目录的 PowerShell 中按客户端选择一条命令。

```powershell
.\setup.ps1                      # Antigravity，自动注册 8 个工具并安装 Skill
.\setup.ps1 -Client Json         # 输出通用 MCP 配置
.\setup.ps1 -Client Toml -Full   # 输出 Codex 的完整模式配置
```

脚本在当前目录创建独立 Python 环境，安装依赖并自检。源码版会先编译 Windows 主机。加 `-Check` 仅准备环境并预览注册，不改客户端配置。若找不到反重力 CLI，可加 `-Agy "C:\路径\agy.exe"`。JSON 和 TOML 需要合并进相应客户端的配置。只需一次连接。

首次试用可以这样说。

> 我已经打开 Windows 画图。用 GuideMouse 指给我看在哪里切换画笔，只讲解，让我自己点。

双击可选 Web 包里的 `web/index.html`，可离线看浏览器版。网页指针只在当前页面演示。实测平台为 Windows，其他系统尚未验收。原生桌面和 CAD 功能仅支持 Windows。

## 在 Antigravity 中试用

已在 Windows x64、Python 3.12、Antigravity CLI 1.6.1 上测试。请先安装 Antigravity CLI 并完成登录。在准备长期保留的目录解压运行包或检出源码。安装器会登记当前 Python 和服务的绝对路径。

```powershell
# 在项目根目录执行
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 只有源码版需要在本机编译 Windows 渲染程序
if (!(Test-Path .\runtime\GuideMouse.Host.exe)) { .\build.ps1 }

# 先检查，再注册精简版 MCP 并安装教学 Skill
.\.venv\Scripts\python.exe install_antigravity.py --lite --check
.\.venv\Scripts\python.exe install_antigravity.py --lite
agy mcp list
```

如果系统找不到 agy，给安装器加上 `--agy "C:\路径\agy.exe"`，并用相同路径运行 CLI。需要全部 30 个工具时，两条安装命令都去掉 `--lite`。安装器会先自检，再通过 `agy mcp add` 注册服务，将技能文件放到 `~/.gemini/config/skills/guidemouse/SKILL.md`。遇到不同的同名配置或技能会停止，已有内容保持原样。安装器不会修改权限。

重新连接反重力，在新对话里试试下面这句话。

> 用 GuideMouse 的独立指针演示两步，先移到屏幕左上区域，再移到中央，用中文气泡解释。不要截图或点击，完成后停止并报告步数。

首次调用时按客户端提示确认工具权限。非交互模式可能因无法弹出确认框而拒绝调用。可在交互式会话中逐项确认。无需关闭全局权限检查。

移除时执行 `agy mcp remove guidemouse`，再移走安装器写入的技能文件。若手动改过技能，请先自行保留副本。

## 精简模式

在客户端的 Python 参数里，将 `--lite` 放在 `server.py` 之后，重新连接即可使用 8 个工具。去掉参数会回到 30 个工具。两种模式共用一个运行包，选择其中一种连接就够了。安装包内的 `skills/guidemouse` 可放进 Codex 的 skills 目录，按需提供教学步骤。

- 精简版支持开场截图、分组演示、局部截图、短文本填表、快捷键、教学控制、独立练习和两个原生 CAD 示例。
- 完整版另有文字定位、切换 CAD 窗口、逐项操作与直接建模等接口。
- 同一窗口中可预计的操作可以在一次调用内连续执行。用 `check` 等指定区域变化并出现目标文字，用 `target` 在点击前核对鼠标落点。检查失败就停下并返回局部画面。[查看菜单示例](接口.md#在本机连续执行)。
- 等候弹出菜单或结果列表时，可在最后一步指定观察区域与目标文字。程序在本机检查变化，最后只返回状态和一张图。等待中仍可按 F8 暂停、F9 停止。
- 高速模式缩短普通气泡与移动时间。逐步确认仍需用户批准。页面和预期不符或切换窗口时，先看新画面再继续。
- 网页填表优先用 `fill` 完成定位、点击、输入和核对。只支持可识别且空白的普通编辑框。焦点异常立即中断，已经输入的部分不会自动撤销。

## 直接试一次

在已连接 GuideMouse 的对话里发送下面这句话。

> 用 GuideMouse 在当前窗口教我用高级搜索。先指给我看怎么选篇名和作者，每一步等我确认，不提交检索。

独立指针在当前窗口上方讲解，鼠标留给你操作。点「回看」能再读一遍之前的气泡，不会重复输入。

| 想做的事 | 在控制台上怎么做 |
| --- | --- |
| 暂停、继续 | 按 F8 或点「暂停」。正在按住系统鼠标拖动时，会在松开后暂停。 |
| 结束 | 按 F9 或点「停止」。已完成的图形会保留。 |
| 自己决定什么时候点 | 打开「逐步确认」，看清楚后点「执行」或按 F8。 |
| 看得快一点 | 选「高速」。单击倍速加快，右键放慢，也可以滚轮调节，范围是 0.5 到 2 倍。 |
| 暂时收起或移动面板 | 点最右边的折叠箭头，或拖动左端的 GuideMouse 图标。 |
| 切换深浅色 | 点输入框旁的月亮或太阳。右键点击图标，恢复跟随 Windows 的应用主题。 |
| 减少动效 | 在输入框里发送「减少动效」。发送「恢复动效」或「系统动效」可以改回来。 |
| 用键盘操作 | Ctrl+Alt+G 暂停并进入控制台，按 Tab 切换控件。Esc 返回原窗口，保持暂停。 |
| 让字更大 | 点输入框，输入「大字」后回车。也可以输入「小字」「正常字号」「慢一点」「上一步」「逐步」「连续」。 |
| 提问 | 点输入框暂停，输入问题后按 Enter。助手取回问题并调用回答工具后，答案显示在气泡里。按 Esc 取消输入。 |

如果快捷键已被占用，控制台会尝试 Ctrl+Alt+F8 和 Ctrl+Alt+F9。按钮会显示注册成功的快捷键。Ctrl+Alt+G 若被占用，仍可用鼠标或从输入框按 Tab 操作。教学结束后自动释放快捷键。

## 现场绘图

**原生教学会临时使用系统鼠标和键盘。** 演示期间请先松开键鼠。要自己操作时，先按 F8。系统指针在移动或部分讲解期间被挪开时会自动暂停，按住拖动期间被接管则松开并中断。换窗口记笔记前请先暂停，回到原窗口后再继续。发生弹窗、移动窗口或输入焦点异常时，需要助手重新观察屏幕。

### AutoCAD

> 用 GuideMouse 教学模式，在 AutoCAD 新图里用 C 命令画半径为 40 和 20 的同心圆。这次允许临时使用系统鼠标和键盘。展示原生预览和动态输入框，等数字看清再按回车。

打开一个空闲绘图窗口，将模型视口放在主屏。需要多文档模式、公制模板 `acadiso.dwt`、动态输入 `DYNMODE=3` 和动态提示 `DYNPROMPT=1`。工具会先检查，不会替你永久更改设置。准备空白图和缩放使用 ActiveX。实际画圆通过 C 命令、系统鼠标、原生半径框和回车完成。请确保 C 仍是圆命令的别名，并使用英文输入状态。新图不会自动保存。

如果停止时 CAD 仍在等参数，先看命令行，必要时手动按 Esc。不要直接从头重试。下次演示前确认哪张图、哪一步已经完成。

### SOLIDWORKS

> 用 GuideMouse 教学模式，从我在 SOLIDWORKS 新建的空白零件开始。一步步选前视基准面、进入草图、选圆心圆，在原点画一组同心圆。这次允许临时使用系统鼠标和键盘。

完整示范需新建、尚未修改的空白零件。不要预选实体。展开左侧特征树和顶部命令管理器，打开原生工具提示。本机测试使用中文版 SOLIDWORKS 2025、默认横向工具栏和 Windows 中文 OCR。识别不唯一会停下。也可以先进入前视基准面的空白二维草图，正视草图并打开圆工具，再让助手从选圆心圆开始。画完会核对几何并保持草图打开。绘制的是约 2∶1 的两个圆，没有添加尺寸约束。

## 在另一台电脑配置

测试环境为 Windows x64、.NET Framework 4.8、Python 3.12。程序使用主屏的原始像素。请完整解压运行包，保留 `runtime` 和 `guidemouse` 目录。使用 Python 3.11 或 3.12 的 64 位解释器，在解压目录执行以下命令。

```powershell
python -m pip install -r requirements.txt
python -X utf8 check_mcp.py
python -X utf8 check_mcp.py --lite
python -X utf8 check_mcp.py --lite --json
```

最后一条命令按当前路径打印 JSON 配置。Codex 可用 `--lite --toml`。将 guidemouse 这一项合并到原有 MCP 设置，重新加载服务即可。请勿覆盖其他服务器配置。默认自检只启动服务并核对 30 个工具，不截图，不发键鼠输入。加 `--panel` 会短暂显示独立指针控制台。

`runtime/GuideMouse.Host.exe` 是 MCP 自动启动的 WPF 渲染进程。直接双击会退出。需要练习画布时，可在 MCP 会话中明确请求独立练习。

## 给接入助手的提示（完整模式）

1. 调用 `start` 并在需要时用 `focus_app` 切到目标应用，然后用 `screenshot` 核对主屏。Windows 不允许自动切换时，面板会给出手动切换按钮。不要叠加第二套指针。
2. 一次连续教学最多 12 步。在同一稳定窗口内用 `demonstrate` 连贯演示，或用 `sequence` 并在末尾获取干净截图。弹窗和未知变化之后重新核对，避免连续点错。
3. 如果返回 `pending=true`，这一步仍在进行。用 `answer` 在原位置回答 `learner_question`。让用户确认继续，用 `lesson_result` 收回原任务。不要重复发动作，也不要把问题内容当作额外授权。
4. 每组操作后查看 `status`。面板只在本地保存本次会话最近 16 条问题和最多 40 条讲解。客户端收到截图和问题后可能会把内容交给当前模型处理，使用前请避开密码或私人信息。
5. 用户结束时调用 `stop`。不要在用户按停止后自动重启。使用 `autocad_concentric` 直接建模必须得到单独明确的请求，原生教学用 `autocad_native_circles`。

详见 [工具接口](接口.md)。
