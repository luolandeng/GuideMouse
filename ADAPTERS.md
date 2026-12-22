# Optional integrations · 可选扩展

## Browser / 浏览器

Open `web/index.html` locally and press **播放指针讲解**. This offline example needs no Python. The pointer lives inside the page, uses viewport fractions and sends no real input. The host can still perform its own authorized actions.

在自己控制的网页中加载 `web/guide.js`，也可以用 Playwright 将它接入已有流程。下例只展示教学指针。页面移动、缩放、跳转后重新取位置，不要拿旧坐标点击。

```js
await page.addScriptTag({ path: "web/guide.js" });
const button = page.getByRole("button", { name: "播放指针讲解" });
const point = await button.evaluate(el => {
  const r = el.getBoundingClientRect();
  return { x: (r.left+r.width/2)/innerWidth, y: (r.top+r.height/2)/innerHeight };
});
const result = await page.evaluate(p => GuideMouse.play([{...p, text:"从这里开始练习"}]), point);
// Respect a stopped lesson. Never infer permission to click from this result.
```

`GuideMouse.play` accepts 1–12 points and returns a promise with `state` and `completed`. The controller exposes `pause()`, `resume()`, `status()` and `stop()`. Captions use textContent. No external page is visited by the optional MCP server.

To run the browser MCP in a separate isolated Chromium window, install Python 3.11+ and run these commands in a virtual environment.

```sh
python -m pip install -r web/requirements.txt
python -m playwright install chromium
python web/server.py
```

Register the absolute paths of the interpreter and `web/server.py` as a separate stdio server. Use `guide(steps=[{"x":0.5,"y":0.5,"text":"圆心"}])` and `transport(action="stop")`. This server opens only the bundled local example. Set GUIDEMOUSE_BROWSER=msedge to use a supported installed Edge instead. Windows Edge tested. Native macOS and Linux desktop input is outside this build.

## MuMu and other computer-use clients

Use `adapters/coordinates.py` to translate a fresh preview into a virtual GuideMouse move. Pass the observed physical bounds of the image on the Windows primary display. Exclude toolbars, letterboxes and borders.

```python
from adapters.coordinates import hint

step = hint((400, 225), (800, 450), (0, 75, 2560, 1515), "确认画面中心")
# {"op":"move", "x":1280, "y":795, "text":"确认画面中心"}
```

在 MuMu 的最新画面上取点。先确认实例、包名、方向和窗口位置。用虚拟模式调用 `demonstrate(steps=[step])`。由原来的 MuMu 客户端持有画面编号、验证目标和执行获准的操作。不要让两个客户端重复发送输入。超过 1% 的宽高比偏差或越界坐标会被拒绝。代码只转换坐标，不连接设备，不自动运行游戏。
