"""Re-record docs/images/demo.gif from the current report template.

The GIF is a visual asset that goes stale whenever the report template changes.
Run this after shipping a new template (v1.3.0 uses the r6 two-column layout).

Prerequisites::

    python3 -m pip install playwright Pillow
    playwright install chrome   # or use an existing local Chrome

Usage (start the local preview server first)::

    python3 skills/youtube-interview-digest/scripts/serve_report.py \
        --work examples/netflix-elizabeth-stone --port 8770

    python3 tools/record_demo.py --url http://127.0.0.1:8770/report.html

The local server matters: opening report.html over file:// shows the offline
cover and the "start the local preview server" hint bar, which would end up in
the GIF. Frames are captured at 1400x830 and downscaled to 700x415 (the README
asset size), 1400 ms per frame, looping forever.
"""

from __future__ import annotations

import argparse
from io import BytesIO
from typing import NamedTuple

from PIL import Image
from playwright.sync_api import sync_playwright

VIEW_W, VIEW_H = 1400, 830
GIF_W, GIF_H = 700, 415
FRAME_MS = 1400
COLORS = 128
DEFAULT_URL = "http://127.0.0.1:8770/report.html"
DEFAULT_OUT = "docs/images/demo.gif"


class Frame(NamedTuple):
    """One GIF frame: caption, right-column scrollTop, left module, window, bilingual."""

    label: str
    scroll_top: int
    module: str | None
    show_video: bool
    bilingual: bool


# Scroll the right-hand "Details" column through all chapters, interleaved with
# the left-hand module cards, then show the language switch and floating video.
STEPS = [
    Frame("全貌·思维导图", 0, "mindmap", False, False),
    Frame("全貌·思维导图", 0, "mindmap", False, False),
    Frame("章节详解·01", 380, None, False, False),
    Frame("章节详解·02", 760, None, False, False),
    Frame("左栏·金句", 760, "quotes", False, False),
    Frame("左栏·观点冲突", 760, "conflicts", False, False),
    Frame("左栏·讨论热点", 760, "hotspots", False, False),
    Frame("章节详解·03", 1140, "mindmap", False, False),
    Frame("章节详解·04", 1520, None, False, False),
    Frame("左栏·评论区", 1520, "comments", False, False),
    Frame("左栏·资源术语", 1520, "resources", False, False),
    Frame("章节详解·05", 1900, "mindmap", False, False),
    Frame("章节详解·06", 2280, None, False, False),
    Frame("章节详解·07", 2660, None, False, False),
    Frame("章节详解·08", 3083, None, False, False),
    Frame("中英对照切换", 0, "quotes", False, True),
    Frame("可拖动视频浮窗", 0, "mindmap", True, False),
    Frame("回到全貌", 0, "mindmap", False, False),
]

SET_LANGUAGE = """(bilingual) => {
    const all = [...document.querySelectorAll('select')];
    const sel = all.find(x => [...x.options].some(o => /中文/.test(o.textContent)));
    if (!sel) return;
    const opt = [...sel.options].find(o =>
        bilingual ? /双语|对照|bilingual/i.test(o.textContent)
                  : /^中文/.test(o.textContent.trim()));
    if (opt) { sel.value = opt.value; sel.dispatchEvent(new Event('change', {bubbles: true})); }
}"""


def apply_frame(page, step: Frame) -> None:
    page.eval_on_selector("#rscroll", "(e, t) => { e.scrollTop = t; }", step.scroll_top)
    if step.module:
        page.evaluate(
            """m => {
                const c = document.querySelector('#mods .mod[data-m="' + m + '"]');
                if (c && !c.classList.contains('on')) c.click();
            }""",
            step.module,
        )
    # Re-entering the mindmap fits the whole graph (19%); re-render restores the
    # readable default 67% view used in the opening frame.
    if step.module == "mindmap":
        page.evaluate("() => window.__mmRender && window.__mmRender(true)")
    page.eval_on_selector("#fwin", "(e, v) => { e.style.display = v ? 'block' : 'none'; }", step.show_video)
    page.evaluate(SET_LANGUAGE, step.bilingual)


def capture(page) -> Image.Image:
    shot = page.screenshot()
    return Image.open(BytesIO(shot)).convert("RGB").resize((GIF_W, GIF_H), Image.LANCZOS)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default=DEFAULT_URL, help="report.html served over localhost")
    ap.add_argument("--out", default=DEFAULT_OUT, help="output GIF path")
    args = ap.parse_args()

    frames: list[Image.Image] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(
            viewport={"width": VIEW_W, "height": VIEW_H}, device_scale_factor=1
        )
        page.goto(args.url, wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(1200)
        page.eval_on_selector("#fwin", "e => { e.style.display = 'none'; }")
        for idx, step in enumerate(STEPS, 1):
            apply_frame(page, step)
            page.wait_for_timeout(320)
            frames.append(capture(page))
            print(f"frame {idx:02d}/{len(STEPS)}: {step.label}")
        browser.close()

    palette = [
        im.quantize(colors=COLORS, method=Image.MEDIANCUT, dither=Image.Dither.NONE)
        for im in frames
    ]
    palette[0].save(
        args.out,
        save_all=True,
        append_images=palette[1:],
        duration=FRAME_MS,
        loop=0,
        optimize=True,
        disposal=2,
    )
    print(f"saved {args.out} ({len(frames)} frames, {len(frames) * FRAME_MS / 1000:.1f}s)")


if __name__ == "__main__":
    main()
