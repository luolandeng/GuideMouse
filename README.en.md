# GuideMouse MCP 4.5 preview

[简体中文](README.md) · [Browser and emulator adapters](ADAPTERS.md) · [Dependencies](THIRD_PARTY.md)

**GuideMouse lets your AI assistant show you how to use software on your Windows desktop.**

Connect it to an MCP-compatible assistant and ask, “Show me how to draw two concentric circles in SOLIDWORKS.” A pointer shows you where to click, and captions explain each step. Pause, ask a question or review the last explanation whenever you need to.

The default virtual pointer leaves your mouse free. Authorize shared mode only when you want the assistant to click for you.

![Drawing two concentric circles in a SOLIDWORKS sketch with GuideMouse](docs/demo.gif)

[Watch the 4.4 SOLIDWORKS recording (30 s, MP4)](https://github.com/luolandeng/GuideMouse/releases/download/v4.4.0/GuideMouse-demo.mp4) · [Download the published version](https://github.com/luolandeng/GuideMouse/releases/latest)

## Try it on Windows

Use Windows x64, .NET Framework 4.8 and 64-bit Python 3.11 or 3.12. Extract the Windows release to a permanent directory or clone this repository. In PowerShell run one of the following.

```powershell
.\setup.ps1                      # Antigravity CLI, 8 tools
.\setup.ps1 -Client Json         # print settings for a generic stdio client
.\setup.ps1 -Client Toml -Full   # print settings for Codex, 30 tools
```

Setup creates a local virtual environment, installs dependencies and checks the server. A source checkout also builds the Windows host. For Antigravity, add `-Agy "C:\path\agy.exe"` if needed. Use `-Check` to prepare the environment and preview registration without changing the client's settings. If a different entry or a modified skill already exists the installer stops. Choose the right mode before installing. JSON and TOML output must be merged into the client's existing configuration.

Reconnect your client and try this prompt.

> I have Windows Paint open. Use the GuideMouse virtual pointer to show me where to change brushes. Leave the clicks to me.

The Windows controls are currently in Chinese. Captions can be provided in the learner's language. In the compact profile use `start`, `run`, `screenshot`, `control`, `lesson`, `lesson_result`, `hotkey`, and `stop`. The full profile also offers local OCR, separate controls and native CAD lessons.

The dock follows the Windows app theme. Click the moon or sun to switch themes, or right-click it to follow Windows again. Use Ctrl+Alt+G when available to pause and focus the controls. Tab moves between controls. Escape returns to the application and keeps the lesson paused. The Windows renderer runs through MCP and exits if opened on its own.

## Control and privacy

- Start with `pointer="virtual"`. Only use `shared` with explicit authorization. It moves the real mouse and can type into the active application. Stop does not undo input.
- Use a fresh primary-screen screenshot. Crop away private content. Returned screenshots and captions may be sent to the connected model. Never enter secrets.
- For predictable steps, use `check` after a change and `target` to confirm a label at the click point. On a timeout, inspect the returned crop. Never resend an entire batch. If a lesson is pending, collect it with `lesson_result`.
- For a browser-only demo open `web/index.html` from the source or Web archive. See the adapter guide for the optional browser MCP, Playwright and MuMu.
- To remove the Antigravity integration, run `agy mcp remove guidemouse` and remove the installed GuideMouse skill after preserving any edits. No global permission bypass is required.

## Development

Use `build.ps1 -QA` for the test host. Run tests individually. Some scripts capture the desktop, send input or create CAD files and require a dedicated practice environment. See [build notes](开发说明.md) before running them.
