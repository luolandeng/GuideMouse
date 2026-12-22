"""No screen or keyboard access. Headless Edge form tests with the host's field policy."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

host = Path(__file__).resolve().parents[1] / "runtime/Preview.Host.exe"
fixture = """<!doctype html><meta charset="utf-8">
<style>body{font:21px 'Microsoft YaHei';color:#183057;background:#f6f7fb;padding:18px 70px}
input{position:absolute;left:80px;top:80px;width:480px;height:50px;box-sizing:border-box;font:inherit}
#chat{top:200px} small{display:block;margin-top:84px}</style>
<label>主题 <input id="field" data-id="1" type="text"></label>
<small>聊天框</small><input id="chat" data-id="2" type="text">"""
rows = []
with sync_playwright() as pw:
    b = pw.chromium.launch(channel="msedge", headless=True)
    page = b.new_page(viewport={"width": 2560, "height": 1600}, offline=True)
    page.set_content(fixture)
    box = page.locator("#field")

    def record(name, accept=False, expected=""):
        data = page.evaluate("""()=>{
          const e=document.activeElement, r=e.getBoundingClientRect();
          return [Number(e.dataset.id),100,r.left,r.top,+(e.tagName=='INPUT'),+(e.type==='password'),
          +!e.disabled,+(r.bottom<0),+e.matches(':focus'),+e.readOnly,e.value];
        }""")
        rows.append("|".join(map(str, [name, *data, expected, int(accept)])))

    box.click()
    record("clicked", True)
    box.fill("充电桩")
    record("nonempty")
    record("verified", True, "充电桩")
    record("changed", False, "充电站")
    full = page.screenshot()
    crop = page.screenshot(clip=dict(x=64, y=50, width=532, height=240))
    print("Edge fixture PNG bytes", len(full), len(crop))
    box.fill("")
    page.locator("#chat").focus()
    record("same-window focus moved")
    page.locator("#chat").evaluate("el=>el.style.top='80px'")
    record("different edit with identical geometry")
    box.focus()
    box.evaluate("el=>el.type='password'")
    record("password")
    box.evaluate("el=>{el.type='text';el.readOnly=true}")
    record("read-only")
    box.evaluate("el=>{el.readOnly=false;el.style.left='90px'}")
    record("layout moved")
    assert page.locator("#chat").input_value() == ""
    b.close()
with TemporaryDirectory() as tmp:
    data = Path(tmp) / "fields.txt"
    log = Path(tmp) / "result.txt"
    data.write_text("\n".join(rows), encoding="utf-8")
    subprocess.run([str(host), "--fields", str(data), str(log)], timeout=15, check=True)
    msg = log.read_text(encoding="utf-8-sig")
    assert msg.startswith("PASS 9"), msg
    print(msg)
