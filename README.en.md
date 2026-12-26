# GuideMouse MCP 4.13.0 preview

[简体中文](README.md) · [Browser and emulator adapters](ADAPTERS.md) · [GPL 3.0](LICENSE) · [Dependencies](THIRD_PARTY.md)

**GuideMouse lets your AI assistant show you how to use software on your Windows desktop.**

Connect it to an MCP-compatible assistant and ask, “Show me how to draw two concentric circles in SOLIDWORKS.” A pointer shows you where to click, and captions explain each step. Pause, ask a question or review the last explanation whenever you need to.

The default virtual pointer leaves your mouse free. Authorize shared mode only when you want the assistant to click for you.

**[Download the 4.13.0 preview](https://github.com/luolandeng/GuideMouse/releases/tag/v4.13.0)** · [Windows ZIP](https://github.com/luolandeng/GuideMouse/releases/download/v4.13.0/GuideMouse-MCP-v4.13.0.zip) · [WPS recording](https://github.com/luolandeng/GuideMouse/releases/download/v4.12.0/GuideMouse-WPS.mp4) · [Test results in Chinese](docs/validation.md)

![The learner selects Review, corrects it to Insert and sees the Table button confirmed in WPS Writer](docs/wps.gif)

*Excerpt from a real WPS Writer session. A test harness switched tabs as the learner. The model chose the teaching target and wrote the tip.*

### Start with read-only guidance

On Windows x64 with 64-bit Python 3.11 or 3.12 and .NET Framework 4.8, extract the Windows ZIP to a permanent folder. The first installation downloads Python dependencies.

- With Antigravity CLI installed, double-click `Install-GuideMouse.cmd`. Reconnect the server and start a new chat. To switch an existing standard installation to this read-only version, run `.\Install-GuideMouse.cmd --upgrade`. The installer backs up the previous entry and skill first. Disabled, customized or unrecognized entries are left alone.
- For other clients, run `.\Install-GuideMouse.cmd --client json` or use `--client toml`. Merge the generated entry from the printed file into your existing configuration and reconnect.
- Use `--check` to preview registration. Add `--lite` or `--full` to explicitly choose a broader tool set. The legacy PowerShell wrapper still defaults to lite.

The seven read-only tools include `point_here` for one-call guidance on a known control in the foreground application. They cannot click or return screenshots. To try local lookup without a model, open `Teach-GuideMouse.cmd`, enter `/找 Insert`, switch to your app and press F7. General F7 questions need DeepSeek Harness with a configured `guidemouse` profile. Other MCP clients work independently of Harness.

### Find a tool and try it yourself

After upgrading in Antigravity, stop the old lesson with F9. Open **Plugins → Installed → MCP Servers**, choose **More → Restart** for `guidemouse`, and start a new chat. A successful installer check can coexist with an old live connection. Check the connected version using `status()` in full mode, `control(action="status")` in lite mode or `start()` in read-only mode. Expect `4.13.0`. Use `stop()` after a read-only check.

On a Windows PC with a configured DeepSeek Harness `guidemouse` profile, open `Teach-GuideMouse.cmd`. Enter one question, switch to your app and press F7. Try “Show me where to insert a table. Wait for me to switch tabs, then check for the Table button.” F8 pauses or resumes the lesson. F9 stops it.

The model chooses one target from a compact inventory. A virtual pointer shows where to look. If you choose the wrong tab in a supported group, the tip helps you correct it. The lesson never clicks for you. The app name, question, control labels, states and short visual hints go to your configured model. Images stay local. Avoid sensitive windows. Model usage is billed by your provider.

Use `Ask-GuideMouse.cmd` when you already know where the control is.

### Ask about a control

With a configured DeepSeek Harness `guidemouse` profile on Windows, launch `Ask-GuideMouse.cmd` and press Enter. Point at a control and press F7. You can enter a question in the dock first. F8 pauses and F9 exits. A local UI Automation check identifies the control. The model receives the app name, a small set of control labels and states, and the question. This uses your configured model quota. Avoid sensitive windows.

Local icon recognition and optional short-label OCR supplement accessibility data. The hotkey can include icon hints and locally recognized control captions in the model request. It watches supported switches, tabs and unavailable controls for a change. Confirm an uncertain icon with the application's own tooltip before using it.

For other MCP clients, use `python -X utf8 server.py --ask-only`. Call `start()`, `inspect_ui()` for the cursor or `inspect_ui(source="overview")` to locate a function, then `explain_ui` for a hint or `teach_ui` for a hands-on step. End with `stop()`. This profile exposes no screenshot or desktop input tool. Custom canvases and missing accessibility labels can prevent identification.

Try asking “Show me which icon searches the whole project. Let me try it, then check which panel opened.” The assistant can require a state change and a newly visible heading together. Only `passed=true` confirms a new result. In full and compact profiles, `click_and_verify` can perform one authorized shared-pointer click on a freshly checked UI Automation control. It never clicks based on icon geometry alone.

![Drawing two concentric circles in a SOLIDWORKS sketch with GuideMouse](docs/demo.gif)

[Watch the 4.4 SOLIDWORKS recording (30 s, MP4)](https://github.com/luolandeng/GuideMouse/releases/download/v4.4.0/GuideMouse-demo.mp4) · [Latest stable release](https://github.com/luolandeng/GuideMouse/releases/latest)

## Reopen a saved AutoCAD drawing

In an idle Simplified Chinese AutoCAD drawing, authorize shared input and ask the assistant to teach a named metric drawing with `cad_draft`. The assistant plans the geometry in whole millimetres. GuideMouse uses the ribbon and dynamic input, then checks and saves each new object. Reopen that DWG on the same Windows account and give a new session the exact lesson name. A changed file or unexpected object blocks further clicks.

## Resume teaching in another session

Give each `course` a distinct name. After reconnecting, use `list` with the exact name, restore the original pointer mode and inspect the screen. Use `check` with the course ID or a unique name to get a fresh one-use ticket. If names collide, confirm the course ID. Repeating `new` for the same name, application, window title and pointer returns the existing record without resetting it. Resolve uncertain clicks from evidence first. Use `revise` for changed layouts. A window match alone cannot verify document contents. Standard one-off calls are outside course history.

## AutoCAD toolbar lesson

On Chinese AutoCAD, open the Home ribbon and keep the command line at the bottom. Start shared mode, inspect the foreground drawing with `autocad_shaft(stage="inspect")`, then use `stage="draw"` once for a new unsaved sheet. GuideMouse presets layers and styles. It draws geometry and dimensions through toolbar clicks. The example is a training drawing. See [the reference](接口.md) for setup and interruption handling.

## Resume a shaft lesson

Keep the original unsaved sheet open in the same AutoCAD process. Reconnect in shared mode, check the foreground and finish any outstanding command safely. Call `autocad_shaft(stage="checkpoint")`. Inspect the result before using `stage="resume"` with the returned one-use `checkpoint_id` on that connection. A checkpoint cannot recover a closed drawing or replace a DWG backup. The optional `until` milestones are listed in the [reference](接口.md).

## Try it on Windows

Use Windows x64, .NET Framework 4.8 and 64-bit Python 3.11 or 3.12. Extract the Windows release to a permanent directory or clone this repository. In PowerShell run one of the following.

```powershell
.\setup.ps1                      # Antigravity CLI, 15 tools
.\setup.ps1 -Client Json         # print settings for a generic stdio client
.\setup.ps1 -Client Toml -Full   # print settings for Codex, 38 tools
```

Setup creates a local virtual environment, installs dependencies and checks the server. A source checkout also builds the Windows host. For Antigravity, add `-Agy "C:\path\agy.exe"` if needed. Use `-Check` to prepare the environment and preview registration without changing the client's settings. If a different entry or a modified skill already exists the installer stops. Choose the right mode before installing. JSON and TOML output must be merged into the client's existing configuration.

Reconnect your client and try this prompt.

> I have Windows Paint open. Use the GuideMouse virtual pointer to show me where to change brushes. Leave the clicks to me.

The Windows controls are currently in Chinese. Captions can be provided in the learner's language. In the compact profile use `start`, `run`, `screenshot`, `control`, `lesson`, `lesson_result`, `hotkey`, and `stop`. The full profile also offers local OCR, separate controls and native CAD lessons.

The dock follows the Windows app theme. Click the moon or sun to switch themes, or right-click it to follow Windows again. Use Ctrl+Alt+G when available to pause and focus the controls. Tab moves between controls. Escape returns to the application and keeps the lesson paused. The Windows renderer runs through MCP and exits if opened on its own.

## Session recovery

A long call returns `pending` after about six seconds. Collect it with `lesson_result` on the same connection. An `interruption` in status means that the action was cancelled while the dock stayed open. Check the screen before acknowledging. Acknowledging never retries input. If the renderer exits, status reports the last incident in memory and starts an idle renderer. Recheck the application before planning another action.

## Control and privacy

- Start with `pointer="virtual"`. Only use `shared` with explicit authorization. It moves the real mouse and can type into the active application. Stop does not undo input.
- Use a fresh primary-screen screenshot. Crop away private content. Returned screenshots and captions may be sent to the connected model. Never enter secrets.
- For predictable steps, use `check` after a change and `target` to confirm a label at the click point. On a timeout, inspect the returned crop. Never resend an entire batch. If a lesson is pending, collect it with `lesson_result`.
- For a browser-only demo open `web/index.html` from the source or Web archive. See the adapter guide for the optional browser MCP, Playwright and MuMu.
- To remove the Antigravity integration, run `agy mcp remove guidemouse` and remove the installed GuideMouse skill after preserving any edits. No global permission bypass is required.

## Development

Use `build.ps1 -QA` for the test host. Run tests individually. Some scripts capture the desktop, send input or create CAD files and require a dedicated practice environment. Read `开发说明.md` in the source archive before running them.

## Contributing

Short, reproducible lessons and bug reports are welcome. See the [contribution guide and offline checks](https://github.com/luolandeng/GuideMouse/blob/main/CONTRIBUTING.md).

## License

GuideMouse code in this release is licensed under the [GNU GPL, version 3 only](LICENSE) (`GPL-3.0-only`). Commercial use and paid distribution are allowed. Covered modifications must be distributed under the same license. Distributors of binaries must make the corresponding source available under the GPL.

[Complete corresponding source and build scripts](https://github.com/luolandeng/GuideMouse/releases/download/v4.13.0/GuideMouse-Source-v4.13.0.zip) · [Third-party notices](THIRD_PARTY.md)
