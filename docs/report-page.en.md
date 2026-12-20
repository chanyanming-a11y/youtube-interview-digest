# The report page

[中文](report-page.md) · [Back to README](../README.en.md)

`report.html` is a **self-contained static file**: CSS, JS and data are all inlined. Double-click it and it works — no server, no Node. Since v1.3.0 it uses a two-column layout: modules on the left, the detailed transcript on the right, and a floating video window.

## Two columns

The top bar holds the title, date, channel and keyword tags, plus a "Video" toggle, the original link and "Export" (downloads the Markdown next to the report).

The left column, "Summary & extensions", has nine module cards: mind map, quick take, structure, viewpoints, quotes, conflicts, hotspots, comments, and resources/glossary. Drag to reorder (remembered in localStorage); the first card opens by default and modules with no data are hidden. The divider is draggable and the left column can be collapsed.

The **mind map** is generated from `framework` (title → points), falling back to `tldr`. It supports ± folding, collapse all, drag-to-pan, ⌘/Ctrl + wheel zoom, fit to canvas, fullscreen, and SVG / PNG export; the "Text outline" view copies a Markdown outline in one click. Clicking a node scrolls the right column to the matching paragraph, flashes it, and seeks the player when ready.

The right column, "Details", groups the full translation by `framework` chapter (or the video's own chapters), each with a sticky heading (number + time range) and a chapter summary. Switch between **Chinese / bilingual / English original**; badges next to paragraphs (quote / viewpoint / hotspot / conflict / resource) open the matching left-hand module at that item. The bottom bar shows reading progress and previous / next chapter. With `--no-transcript`, each chapter shows its summary and key points only. Any timestamp clicked on the left scrolls the right column to the matching paragraph.

## Floating video window

The player lives in a draggable window: drag the title bar to move it, drag the bottom-right corner to resize at 16:9, or use the small / medium / large presets, reset to the top-right, collapse to audio-only, or close it and reopen from the "Video" toggle. Position and size are stored in localStorage; while dragging, the iframe stops receiving pointer events so YouTube can't swallow them. On narrow screens (≤ 900px) the layout stacks and the video pins to the top. A custom minimal bar (clickable progress seek, time, fullscreen) sits under the shield.

**Every timestamp is clickable** — click to seek to that second. Timestamps come from real caption paragraphs, not from the model: `render_report.py --strict` rejects any timestamp beyond the video length and refuses to publish the report.

## Distraction-free playback (the shield)

YouTube's embed pops its own title bar, channel row and "more videos" shelf on pause / end. Those elements live in a cross-origin iframe, so **CSS can't remove them**.

The report lays a **permanent transparent shield** over the player that swallows every pointer event, so YouTube never receives hover and never shows its chrome — **even while playing**. On pause / end the shield becomes a cover (thumbnail + play button); a toggle that appears on hover at the window's top-right restores the raw player.

## Read-aloud

The right-column toolbar has a "Read aloud" button plus a **read scope** (right column / current left module), language (Chinese / bilingual / English) and rate (0.85×–1.5×). The current block highlights and auto-scrolls. **Double-click any paragraph in either column to start reading from there**; the scope switches to that column.

Three voices, auto-selected by availability:

| Voice | Requires | Notes |
|---|---|---|
| **Microsoft Edge Xiaoxiao Neural** | `pip install edge-tts` on the machine serving the report | Free, no key, most natural — **the default** |
| **Doubao** (Volcano Engine) | copy `scripts/tts_config.example.json` to `tts_config.json` and fill in `appid` / `token` | Good quality, needs your own key |
| **browser-native TTS** | nothing | Offline fallback; robotic Chinese |

Chinese timestamps are spoken as "X分Y秒" — e.g. `07:20` becomes "零七分二十秒".

## Automatic playback and the local server

When rendering finishes, `render_report.py` **starts a local preview server** (`serve_report.py`, bound to `127.0.0.1` only) and prints a `preview_url`. Open the report through that URL and the video plays **inline** with working seeks, because the page then has a valid origin and escapes the `file://` restriction.

That same server is the **local TTS proxy**:

- Doubao keys are only forwarded through it — they never enter `report.html` or the repo;
- it listens on loopback only; static responses carry CORS and Private Network Access headers so a `file://` copy can probe it;
- `/tts` and `/tts/status` send no wildcard CORS header, and POST `/tts` enforces a same-origin check, so other web pages can't call it cross-origin.

## Offline single file

`report.html` is self-contained (only the video and thumbnails hit YouTube's CDN). Send it to anyone — no server needed.

Opened over `file://` it degrades gracefully:

- it shows a cover with a "local preview" link and a "copy preview command" button to switch to the in-page playable mode;
- read-aloud falls back to the browser-native voice, since there is no local proxy.

## Player errors 150 / 101 / 153?

| Error | Cause | Fix |
|---|---|---|
| 150 / 101 | the creator forbade embedding | timestamps automatically open `youtube.com/watch?v=…&t=…s` in a new tab, at the exact second |
| 153 | you opened the file over `file://` | open the local preview URL printed during rendering to play in-page |

None of these affect the report content — only whether playback happens in-page or in a new tab.

## No sound, or robotic Chinese?

Work down the table above: install `edge-tts` first for the most natural voice. Without a local server (i.e. opened over `file://`) only the browser-native voice is available, and its Chinese does sound robotic.
