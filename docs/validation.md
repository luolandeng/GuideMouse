# GuideMouse 验收记录

## 4.5 本地预览

在 Windows 画图的真实窗口中，通过 MCP 的独立指针指向画笔下拉按钮，检查了浅色、深色、暂停和折叠状态。屏幕为 2560 × 1600，缩放 150%。未在画布落笔。以下数字来自指定颜色对和布局输入，不代表所有屏幕都经过人工检查。

| 控件 | 浅色前景 / 背景 | 对比度 | 深色前景 / 背景 | 对比度 |
|---|---|---:|---|---:|
| 正文 | #1D1D1F / #FAFAFB | 16.13 | #F5F5F7 / #242426 | 14.23 |
| 提示 | #56565B / #ECECEE | 6.18 | #C7C7CC / #363639 | 7.15 |
| 暂停或继续 | #FFFFFF / #235EAB | 6.44 | #142842 / #A2C5F2 | 8.36 |
| 系统鼠标提示 | #824605 / #FAFAFB | 7.12 | #E7C291 / #242426 | 9.24 |

工具栏让学习者一眼看到谁在控制鼠标、怎样暂停。展开时首行依次显示指针状态、模式、速度和播放控制。第二行放提问、外观、回看和逐步确认。折叠时从 776 × 156 缩至 518 × 102 个逻辑像素，保留指针状态、暂停或继续、停止和展开。中文使用微软雅黑 UI，气泡正文可选 15、17、21 个逻辑像素，快捷键和倍速使用 Segoe UI。

参考 Apple 的[颜色](https://developer.apple.com/design/human-interface-guidelines/color/)和[材质](https://developer.apple.com/design/human-interface-guidelines/materials)建议。工具图标以单色为主，按钮用符号和文字区分。为避免底下的图纸线条透进文字，WPF 气泡和控制条使用不透明底色。只在已知多步进度时显示进度环。

- 离线布局检查覆盖 16,848 种位置、缩放和控件组合，越界、盖住指针、盖住控制台均为 0，228 例自动缩放。
- 两种 MCP 配置已验证切换配色和动效。回归覆盖暂停、停止、手动确认、续接、窗口保护和浏览器版。Antigravity 安装检查使用临时配置。
- 本轮没有在 AutoCAD 或 SOLIDWORKS 内执行实际绘图。下方是历史记录。

## 4.4 验收范围

| 检查 | 实际观察 |
|---|---|
| Windows 练习 | MCP 虚拟指针完成三步，两个圆的半径为 133.83 和 67.21 练习单位，圆心偏差 0 |
| 桌面布局 | 16,848 例，气泡越界、覆盖指针、覆盖控制台均为 0，228 例自动缩放 |
| 协议 | 8 工具及 30 工具，手动确认、暂停、停止、提问后接续、无重复输入 |
| 页面检查 | 局部变化、OCR 命中、错位目标、超时、暂停后恢复和停止 |
| 浏览器 | Windows Edge，离线练习页、页面按钮及 stdio 控制均已测试 |
| MuMu | 预览坐标换算和越界拒绝。没有自动游戏策略 |
| CAD | 状态保护测试。未在本次构建中重跑真实 CAD 绘图 |

## 复核命令

在项目根目录安装 tests/requirements.txt，执行 build.ps1 和 build.ps1 -QA 后，按需单独运行以下脚本。浏览器测试需要安装 Chromium，也可以设置 GUIDEMOUSE_BROWSER 为 msedge。

```powershell
python -X utf8 tests/protocol.py
python -X utf8 tests/compact.py
python -X utf8 tests/continuation.py
python -X utf8 tests/cad_guards.py
python -X utf8 tests/observe.py
python -X utf8 tests/web.py
python -X utf8 tests/antigravity_install.py
```

README 的动图截自此前录制的 SOLIDWORKS 操作视频。完整 MP4 展示从选择前视基准面到退出圆工具的过程。它用于展示操作方式，本次 4.4 的验收范围见上表。

要另行录制独立练习画布，请在空闲的 2560 × 1600 Windows 桌面上运行 tests/virtual_demo.py，参数为 --own-stage 和一个未用过的文件名。需安装 FFmpeg，并关闭通知和其他窗口。
