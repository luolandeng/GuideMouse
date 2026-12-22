# GuideMouse 4.4 验收范围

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

录制使用 tests/virtual_demo.py，参数为 --own-stage 和一个未使用过的文件名。只在专用空闲的 2560 × 1600 Windows 桌面上运行，需 FFmpeg。录制时保持通知和其他窗口关闭。仓库内的 GIF 和发布包中的 MP4 来自同一段实录。未用外部网站或付费账户作演示。
