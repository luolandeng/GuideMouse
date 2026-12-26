# 参与 GuideMouse

第一次参与可以从一个真实的软件操作开始。选一件初学者容易做错的事，写清楚起点、期望结果和一个常见错误。报告识别问题或改进讲解文案同样有帮助。

## 提交短课或问题

可以直接在 [Issues](https://github.com/luolandeng/GuideMouse/issues) 写下这些信息。

| 信息 | 示例 |
| --- | --- |
| 使用环境 | WPS 文字，中文界面，Windows，主屏 150% 缩放 |
| 起点与目标 | 打开空白文档，停在「开始」，想找到表格入口 |
| 用户会怎么问 | 教我切到对应的选项卡，等我自己操作 |
| 怎样判断成功 | 「插入」已选中，工具栏出现「表格」 |
| 常见偏差 | 误点「审阅」时应指出区别，不能提前说完成 |

请用能公开的练习文件。录屏只保留必要区域，避开用户名、客户资料、通知、密钥和其他窗口。请勿附上完整的客户端配置或会话日志。

发现故障时，请注明 GuideMouse 版本、运行模式、软件版本、复现步骤和实际结果。描述速度问题时，分开记录第一条气泡出现和整轮结束所用时间。

## 提交代码

尽量让一次改动解决一个问题。较大的引擎或接口变更，建议先用一个真实例子讨论对旧课程、暂停、停止和输入权限的影响。

首次检查可以在 Windows x64 的源码根目录运行以下命令。需要 Python 3.11 或 3.12。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt ruff
.\.venv\Scripts\python.exe -X utf8 tests/offline_checks.py
```

这组检查不打开 WPS 或 CAD，不调用在线模型。涉及指针、气泡、热键、缩放或真实输入的改动，请另行记录实机验证范围。构建和测试注意事项见[开发说明](开发说明.md)。

## Contributing in English

A useful first contribution is a small lesson or a reproducible bug report. Include the app version, UI language, display scaling, starting state, learner question, expected evidence of success and one common mistake. Use a practice document and remove private content from recordings.

Run the Windows checks above before submitting changes. For larger changes to the engine or tool contract, consider discussing a concrete use case first. Report desktop testing separately from offline checks.

GuideMouse uses [GPL-3.0-only](LICENSE). Include attribution and applicable notices for any third-party material you may redistribute.
