"""Optional browser-only MCP. Isolated local practice page, no desktop input or open ports."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from playwright.async_api import async_playwright
from pydantic import BaseModel, ConfigDict, Field


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float = Field(ge=0, le=1, allow_inf_nan=False)
    y: float = Field(ge=0, le=1, allow_inf_nan=False)
    text: str = Field(min_length=1, max_length=96, pattern=r"\S")


demo = Path(__file__).with_name("index.html").resolve().as_uri()
page = None


@asynccontextmanager
async def lifetime(server):
    global page
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=os.getenv("GUIDEMOUSE_HEADLESS") == "1",
            channel=os.getenv("GUIDEMOUSE_BROWSER") or None,
        )
        try:
            page = await browser.new_page(offline=True, viewport={"width": 1100, "height": 720})
            await page.goto(demo)
            yield {}
        finally:
            page = None
            await browser.close()


server = FastMCP("GuideMouse Web", lifespan=lifetime)


def practice():
    if page is None or page.is_closed() or page.url != demo:
        raise RuntimeError("Practice window unavailable. Reconnect this server.")
    return page


@server.tool()
async def guide(steps: Annotated[list[Point], Field(min_length=1, max_length=12)]) -> dict:
    """Show a virtual lesson in the local practice tab. Coordinates are fractions of its viewport."""
    return await practice().evaluate("steps => GuideMouse.play(steps)", [s.model_dump() for s in steps])


@server.tool()
async def transport(action: Literal["pause", "resume", "stop", "status"] = "status") -> dict:
    """Control the active visual lesson. Stop never replays a step."""
    return await practice().evaluate(
        "action => { GuideMouse[action](); return GuideMouse.status() }", action
    )


if __name__ == "__main__":
    server.run(transport="stdio")
