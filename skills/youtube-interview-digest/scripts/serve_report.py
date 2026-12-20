#!/usr/bin/env python3
"""
Serve a report work-dir over localhost so the embedded YouTube player can play
in-page, and (optionally) act as a local proxy for 字节火山引擎「语音合成」
(豆包音色) TTS and 微软在线语音 (Edge TTS / 晓晓 Neural 音色) — keeping any
API secret on the server instead of in the page. Edge TTS is free, needs no
key, and is auto-preferred when `edge-tts` is installed; 豆包 needs appid/token.

Why: YouTube rejects embedding from a `file://` page (player error 153). Opening
the same report.html over http://127.0.0.1 gives the iframe API a proper origin
so the video plays inline and timecode clicks seek instead of opening a tab.

The TTS proxy (`POST /tts`, `GET /tts/status`) only responds on 127.0.0.1, so the
appid/token never leaves this machine and is never embedded in the HTML.

Usage:
  python serve_report.py --work ./yt_VIDEOID            # prints the URL and serves
  python serve_report.py --work ./yt_VIDEOID --open     # also opens the browser
  python serve_report.py --work ./yt_VIDEOID --port 9000
  python serve_report.py --work ./yt_VIDEOID --tts-config /path/to/tts_config.json

TTS config (JSON) is searched in this order: --tts-config, $YTD_TTS_CONFIG, then
<this script dir>/tts_config.json. With no config, /tts returns 501 and the
report page silently keeps using the browser's native speech synthesis.
"""
import argparse
import asyncio
import base64
import functools
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

REQUIRED = "report.html"
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))


def load_tts_config(explicit=None):
    candidates = []
    if explicit:
        candidates.append(explicit)
    if os.environ.get("YTD_TTS_CONFIG"):
        candidates.append(os.environ["YTD_TTS_CONFIG"])
    candidates.append(os.path.join(SCRIPTS_DIR, "tts_config.json"))
    for path in candidates:
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    cfg = json.load(f)
                if cfg.get("appid") and cfg.get("token"):
                    return cfg
            except Exception:
                return None
    return None


# ---------------------------------------------------------------- Edge TTS (微软 在线语音, 免费无需密钥)
# 这是目前最热门、最自然的免费中文 TTS（晓晓 / XiaoxiaoNeural 等 Neural 语音）。
# 需要本地装了 edge-tts 库（`pip install edge-tts`）且可联网；否则自动降级。
EDGE_VOICES = {"zh": "zh-CN-XiaoxiaoNeural", "en": "en-US-AriaNeural"}


def _edge_available():
    try:
        import edge_tts  # noqa: F401
        return True
    except Exception:
        return False


def _edge_reason():
    """Human-readable reason Edge TTS is unavailable, for diagnostics/banners.

    The page and the startup banner use this so the user is never left guessing
    why only the browser-native fallback shows up.
    """
    try:
        import edge_tts  # noqa: F401
        return ""
    except Exception as e:
        ver = ".".join(str(x) for x in sys.version_info[:3])
        return (f"当前 Python {ver} 未能导入 edge_tts（{type(e).__name__}）；"
                f" 请在该 Python 下执行：pip install edge-tts")


def _find_edge_python():
    """Find a Python interpreter (other than this one) that can import edge_tts.

    The report auto-starts this server via sys.executable; if that happened to be
    a Python without edge-tts installed (e.g. the system /usr/bin/python3 3.9.6),
    Edge would silently fall back to browser-native. Re-execing under a Python that
    DOES have it makes "run serve_report.py" reliably enable Edge regardless of caller.
    """
    import shutil as _shutil
    raw = [
        "/Users/chensherday/.workbuddy/binaries/python/envs/default/bin/python",
        "/Users/chensherday/.workbuddy/binaries/python/versions/3.13.12/bin/python3",
        "python3",
        "python",
    ]
    seen = set()
    for c in raw:
        if not c or c in seen:
            continue
        seen.add(c)
        exe = c if (os.path.sep in c) else (_shutil.which(c) or "")
        if not exe or not os.path.exists(exe):
            continue
        try:
            r = subprocess.run([exe, "-c", "import edge_tts"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=20)
        except Exception:
            continue
        if r.returncode == 0:
            return exe
    return None


def _proxy_candidates():
    """Routes to try for speech.platform.bing.com, best first.

    The Edge TTS websocket is often reset when the server was started from an
    environment without the user's proxy (sandboxed agent shell, launchd, a
    double-clicked script). So we try: explicit YTD_TTS_PROXY → HTTPS/ALL proxy
    env vars → the OS proxy settings (macOS System Settings / Windows registry,
    via urllib) → direct. The first route that works is cached for the process.
    """
    import urllib.request
    seen, out = set(), []
    def add(p):
        p = (p or "").strip()
        if p and not p.startswith(("http://", "https://")):
            p = "http://" + p
        key = p or None
        if key in seen:
            return
        seen.add(key)
        out.append(key)
    add(os.environ.get("YTD_TTS_PROXY"))
    for k in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy"):
        v = os.environ.get(k)
        if v and not v.startswith("socks"):
            add(v)
    try:
        sysp = urllib.request.getproxies()
        for k in ("https", "http"):
            if sysp.get(k) and not sysp[k].startswith("socks"):
                add(sysp[k])
    except Exception:
        pass
    add(None)  # direct
    return out


_EDGE_ROUTE = {"proxy": "unset"}


def _edge_tts_bytes(text, lang, rate):
    import edge_tts
    voice = EDGE_VOICES.get("en" if str(lang).lower().startswith("en") else "zh", EDGE_VOICES["zh"])
    pct = int(round((float(rate) - 1.0) * 100))
    rate_str = ("+" if pct >= 0 else "") + str(pct) + "%"

    async def _run(proxy):
        kw = {"rate": rate_str}
        if proxy:
            kw["proxy"] = proxy
        comm = edge_tts.Communicate(text, voice, **kw)
        buf = b""
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                buf += chunk["data"]
        if not buf:
            raise RuntimeError("edge tts returned no audio")
        return buf

    routes = _proxy_candidates()
    if _EDGE_ROUTE["proxy"] != "unset":            # last known-good route first
        routes = [_EDGE_ROUTE["proxy"]] + [r for r in routes if r != _EDGE_ROUTE["proxy"]]
    errors = []
    for proxy in routes:
        for _attempt in range(2):                  # one quick retry per route (transient resets)
            try:
                audio = asyncio.run(asyncio.wait_for(_run(proxy), 12))
                _EDGE_ROUTE["proxy"] = proxy
                return audio
            except Exception as e:
                errors.append(f"{proxy or 'direct'}: {type(e).__name__}: {str(e)[:120]}")
    raise RuntimeError("all routes failed — " + " | ".join(errors[-4:]))


# ---- edge reachability (background probe, so the page never defaults to a dead voice) ----
_EDGE_NET = {"ok": None, "detail": ""}


def _edge_probe_loop(interval=300):
    import time
    while True:
        try:
            _edge_tts_bytes("测试", "zh-CN", 1.0)
            _EDGE_NET.update(ok=True, detail="")
        except Exception as e:
            _EDGE_NET.update(ok=False, detail=str(e)[:240])
        time.sleep(interval if _EDGE_NET["ok"] else 60)


# ---- 本机语音: macOS `say` (offline, no key, works inside sandboxed preview panes) ----
_SAY = {"voices": None}
SAY_PREF = {
    "zh": ["Lili (Premium)", "Lilian (Premium)", "Tingting (Premium)", "Tingting (Enhanced)", "Tingting",
           "Flo (中文（中国大陆）)", "Shelley (中文（中国大陆）)", "Sandy (中文（中国大陆）)"],
    "en": ["Ava (Premium)", "Zoe (Premium)", "Samantha (Enhanced)", "Samantha", "Alex",
           "Flo (英语（美国）)", "Shelley (英语（美国）)"],
}


def _say_available():
    return sys.platform == "darwin" and bool(shutil.which("say"))


def _say_list():
    if _SAY["voices"] is None:
        import re
        out = {}
        try:
            txt = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=8).stdout
            for line in txt.splitlines():
                m = re.match(r"^(.+?)\s+([a-z]{2,3}_[A-Z]{2})\s+#", line)
                if m:
                    out[m.group(1).strip()] = m.group(2)
        except Exception:
            pass
        _SAY["voices"] = out
    return _SAY["voices"]


def _say_pick():
    vs = _say_list()
    pick = {}
    for key, loc in (("zh", "zh_CN"), ("en", "en_US")):
        env = os.environ.get("YTD_SAY_" + key.upper())
        if env and env in vs:
            pick[key] = env
            continue
        pick[key] = next((v for v in SAY_PREF[key] if v in vs), None) or \
            next((v for v, voice_loc in vs.items() if voice_loc == loc), None)
    return pick


def _say_bytes(text, lang, rate):
    import tempfile
    key = "en" if str(lang).lower().startswith("en") else "zh"
    voice = _say_pick().get(key)
    wpm = int(round((185 if key == "zh" else 175) * max(0.5, min(2.0, float(rate)))))
    fd, path = tempfile.mkstemp(suffix=".wav", prefix="ytd_say_")
    os.close(fd)
    try:
        cmd = ["say", "-r", str(wpm), "-o", path, "--data-format=LEI16@24000"]
        if voice:
            cmd[1:1] = ["-v", voice]
        cmd.append(text)
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip() or f"say exited {r.returncode}")
        with open(path, "rb") as f:
            data = f.read()
        if len(data) < 100:
            raise RuntimeError("say produced no audio")
        return data
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # The report body is rendered client-side from embedded JSON, so a cached
        # old report.html would keep running stale JS (e.g. an older read-aloud).
        # Never let the browser / preview panel serve a stale copy.
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        # A file:// copy of the report probes the static report.html before
        # auto-switching to the playable localhost page. Chrome treats
        # file:// -> 127.0.0.1 as a Private Network Access request, so CORS +
        # PNA headers (and the OPTIONS handler below) are needed on that static
        # response. /tts* responses must NOT get a wildcard CORS header: keep
        # the paid-TTS proxy same-origin, with _origin_allowed() still guarding
        # POST /tts against localhost CSRF from an arbitrary web page.
        path = urllib.parse.urlsplit(self.path or "/").path
        if not path.startswith("/tts"):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Private-Network", "true")
        super().end_headers()

    def do_OPTIONS(self):
        """Answer Chrome's Private Network Access preflight for file:// probes."""
        self.send_response(204)
        self.send_header("Allow", "GET, HEAD, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _json(self, code, payload):
        """The only place that writes a JSON response body.

        Routing every JSON reply through here keeps Content-Length honest — a
        hand-written length that disagrees with the body makes the browser sit
        waiting for bytes that never arrive.
        """
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _deny(self, code=405, msg="method not allowed"):
        self._json(code, {"error": msg})

    def _origin_allowed(self):
        """Only serve /tts* to a page on this same loopback server.

        The proxy exists so the 豆包 appid/token never reach the page. Without this
        check any web page the user happens to have open could POST to
        http://127.0.0.1:<port>/tts and burn their paid quota (localhost CSRF).
        Requests with no Origin/Referer (curl, or a top-level navigation) pass.
        """
        origin = self.headers.get("Origin") or self.headers.get("Referer")
        if not origin:
            return True
        try:
            host = urllib.parse.urlsplit(origin).hostname or ""
        except ValueError:
            return False
        return host in ("127.0.0.1", "localhost", "::1")

    def _tts_status(self):
        cfg = getattr(self.server, "tts_cfg", None)
        doubao = bool(cfg and cfg.get("appid") and cfg.get("token"))
        edge = _edge_available()
        edge_reason = _edge_reason() if not edge else ""
        available = doubao or edge or _say_available()
        voices = {
            "doubao_zh": cfg.get("voice_zh") if doubao else None,
            "doubao_en": cfg.get("voice_en") if doubao else None,
            "edge": EDGE_VOICES if edge else None,
        }
        self._json(200, {"available": available, "doubao": doubao, "edge": edge,
                         # edge_net: True/False once the background probe has reached / failed to reach
                         # speech.platform.bing.com (None = still probing). The page only defaults to
                         # 微软语音 when it is not known-unreachable.
                         "edge_net": _EDGE_NET["ok"] if edge else None,
                         "edge_net_detail": _EDGE_NET["detail"] if edge else "",
                         "system": _say_available(),
                         "system_voices": _say_pick() if _say_available() else None,
                         "edge_reason": edge_reason, "voices": voices,
                         # lets render_report.py find & reuse a server already serving this work dir
                         "app": "youtube-interview-digest",
                         "work": os.path.abspath(getattr(self, "directory", "") or "")})

    def _tts_synth(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            payload = {}
        source = (payload.get("source") or "doubao").strip().lower()
        text = (payload.get("text") or "").strip()
        lang = (payload.get("lang") or "zh-CN")
        try:
            rate = float(payload.get("rate") or 1.0)
        except Exception:
            rate = 1.0
        # guard: avoid absurd requests / abuse of the local proxy
        if not text or len(text) > 600:
            self._json(400, {"error": "bad request text"})
            return

        if source == "edge":
            self._edge_synth(text, lang, rate)
            return
        if source == "system":
            self._system_synth(text, lang, rate)
            return

        # default: 豆包 (火山引擎) via config
        cfg = getattr(self.server, "tts_cfg", None)
        if not (cfg and cfg.get("appid") and cfg.get("token")):
            self._json(501, {"error": "doubao tts not configured"})
            return

        voice = cfg.get("voice_en") if str(lang).lower().startswith("en") else cfg.get("voice_zh")
        body = {
            "app": {
                "appid": cfg["appid"],
                "token": cfg["token"],
                "cluster": cfg.get("cluster", "volcano_tts"),
            },
            "user": {"uid": "ytd-report"},
            "audio": {
                "voice_type": voice or cfg.get("voice_zh"),
                "encoding": cfg.get("encoding", "mp3"),
                "speed_ratio": max(0.5, min(2.0, rate)),
            },
            "request": {
                "reqid": os.urandom(8).hex(),
                "text": text,
                "operation": "query",
            },
        }
        endpoint = cfg.get("endpoint", "https://openspeech.bytedance.com/api/v1/tts")
        auth_tpl = cfg.get("auth_header_template", "Bearer; {token}")
        headers = {
            "Content-Type": "application/json",
            "Authorization": auth_tpl.replace("{token}", cfg["token"]),
        }
        req = urllib.request.Request(
            endpoint, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            self.send_response(502)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "upstream", "status": e.code}).encode("utf-8"))
            return
        except Exception as e:  # network / DNS / timeout
            self.send_response(502)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "upstream", "detail": str(e)}).encode("utf-8"))
            return

        try:
            j = json.loads(raw)
            if j.get("code") != 3000 or not j.get("data"):
                self.send_response(502)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(
                    {"error": "upstream", "message": j.get("message")}).encode("utf-8"))
                return
            audio = base64.b64decode(j["data"])
        except Exception:
            audio = raw  # some deployments return raw audio bytes directly

        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)

    def _system_synth(self, text, lang, rate):
        if not _say_available():
            self._json(501, {"error": "system voice unavailable (macOS `say` not found)"})
            return
        try:
            audio = _say_bytes(text, lang, rate)
        except Exception as e:
            self._json(502, {"error": "system voice failed", "detail": str(e)[:300]})
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)

    def _edge_synth(self, text, lang, rate):
        if not _edge_available():
            self.send_response(501)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(b'{"error":"edge tts not installed (pip install edge-tts)"}')
            return
        try:
            audio = _edge_tts_bytes(text, lang, rate)
        except Exception as e:  # network / DNS / auth
            self.send_response(502)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "edge upstream", "detail": str(e)}).encode("utf-8"))
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)

    def do_GET(self):
        if self.path.startswith("/tts"):
            if not self._origin_allowed():
                self._deny(403, "cross-origin request blocked")
                return
            if self.path == "/tts/status":
                self._tts_status()
                return
            self._deny(405)
            return
        super().do_GET()

    def do_POST(self):
        if self.path == "/tts":
            if not self._origin_allowed():
                self._deny(403, "cross-origin request blocked")
                return
            self._tts_synth()
            return
        if self.path == "/tts/status":
            if not self._origin_allowed():
                self._deny(403, "cross-origin request blocked")
                return
            self._tts_status()
            return
        self._deny(405)

    def log_message(self, *args):
        pass  # keep the server quiet


class _Server(socketserver.ThreadingTCPServer):
    """Localhost-only server that can be restarted immediately.

    SO_REUSEADDR has to be a class attribute (or set before __init__ binds):
    assigning it on an already-constructed instance is a no-op, which made a
    quick restart collide with the previous socket in TIME_WAIT and silently
    hop to the next free port.
    """

    allow_reuse_address = True
    daemon_threads = True


def main():
    # If this interpreter can't import edge_tts but another available Python can,
    # re-exec under that interpreter so the localhost TTS proxy actually serves Edge.
    if not _edge_available():
        alt = _find_edge_python()
        if alt and os.path.abspath(alt) != os.path.abspath(sys.executable):
            try:
                os.execv(alt, [alt] + sys.argv)
            except Exception:
                pass
    ap = argparse.ArgumentParser(
        description="Serve a report over localhost for inline playback + optional 豆包 TTS proxy.")
    ap.add_argument("--work", required=True, help="work dir containing report.html")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the URL in the default browser")
    ap.add_argument("--tts-config", default=None, help="path to tts_config.json (appid/token)")
    args = ap.parse_args()

    work = os.path.abspath(args.work)
    target = os.path.join(work, REQUIRED)
    if not os.path.exists(target):
        sys.exit(f"{REQUIRED} not found in {work} — run render_report.py first.")

    handler = functools.partial(Handler, directory=work)

    httpd = None
    for port in range(args.port, args.port + 20):          # find a free port
        try:
            httpd = _Server(("127.0.0.1", port), handler)
            break
        except OSError:
            continue
    if httpd is None:
        sys.exit(f"no free port in {args.port}-{args.port + 19}")

    httpd.tts_cfg = load_tts_config(args.tts_config)

    if _edge_available():
        print("✅ 微软语音 (Edge TTS / 晓晓 Neural) 已启用 —— 后台检测 speech.platform.bing.com 连通性，"
              "连不上时报告自动改用本机语音", flush=True)
        threading.Thread(target=_edge_probe_loop, daemon=True).start()
    else:
        print("⚠️  微软语音未启用：本地服务可用，但本报告朗读将降级为本机语音 / 浏览器原生。", flush=True)
        print("    原因：" + _edge_reason(), flush=True)
        print("    修复：在该 Python 下执行  pip install edge-tts  后重启本服务。", flush=True)
    if _say_available():
        p = _say_pick()
        print(f"✅ 本机语音 (macOS say，离线) 已启用：中文 {p.get('zh')} / 英文 {p.get('en')}", flush=True)

    url = f"http://127.0.0.1:{port}/{REQUIRED}"
    print(url, flush=True)
    if args.open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
