"""Offline unit checks for serve_report.py helpers (stdlib only, no network).

The localhost proxy keeps TTS keys on the machine; these tests pin down config
loading, Edge diagnostics, proxy-route ordering and macOS voice selection
without starting a server or importing third-party packages.
"""
import importlib.util
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(REPO_ROOT, "skills", "youtube-interview-digest", "scripts")


def _load(name):
    spec = importlib.util.spec_from_file_location("yid_" + name[:-3], os.path.join(SCRIPTS, name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sr = _load("serve_report.py")


class TtsConfigTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)
        os.environ.pop("YTD_TTS_CONFIG", None)
        self.scripts = mock.patch.object(sr, "SCRIPTS_DIR", self._tmp.name)
        self.scripts.start()
        self.addCleanup(self.scripts.stop)

    def _write(self, name, payload):
        path = pathlib.Path(self._tmp.name, name)
        path.write_text(payload, encoding="utf-8")
        return str(path)

    def test_explicit_valid_config(self):
        path = self._write("cfg.json", json.dumps({"appid": "a", "token": "t", "voice_zh": "v"}))
        self.assertEqual(sr.load_tts_config(path), {"appid": "a", "token": "t", "voice_zh": "v"})

    def test_env_config_is_used(self):
        path = self._write("env.json", json.dumps({"appid": "a", "token": "t"}))
        os.environ["YTD_TTS_CONFIG"] = path
        self.assertEqual(sr.load_tts_config(), {"appid": "a", "token": "t"})

    def test_missing_credentials_returns_none(self):
        path = self._write("partial.json", json.dumps({"appid": "a"}))
        self.assertIsNone(sr.load_tts_config(path))

    def test_invalid_json_returns_none(self):
        path = self._write("broken.json", "{not json")
        self.assertIsNone(sr.load_tts_config(path))

    def test_default_location_is_checked(self):
        self._write("tts_config.json", json.dumps({"appid": "a", "token": "t"}))
        self.assertEqual(sr.load_tts_config(), {"appid": "a", "token": "t"})

    def test_no_config_returns_none(self):
        self.assertIsNone(sr.load_tts_config())


class EdgeHelpersTest(unittest.TestCase):
    def test_edge_voices_cover_zh_and_en(self):
        self.assertIn("zh-CN", sr.EDGE_VOICES["zh"])
        self.assertIn("en-US", sr.EDGE_VOICES["en"])

    def test_edge_reason_matches_availability(self):
        # CI has no edge-tts installed; a dev machine may have it. Both states
        # must be consistent so the startup banner never contradicts the page.
        if sr._edge_available():
            self.assertEqual(sr._edge_reason(), "")
        else:
            self.assertIn("edge_tts", sr._edge_reason())
            self.assertIn("pip install edge-tts", sr._edge_reason())

    def test_proxy_candidates_puts_explicit_first_and_direct_last(self):
        with mock.patch.dict(os.environ, {"YTD_TTS_PROXY": "127.0.0.1:9"}, clear=True):
            routes = sr._proxy_candidates()
        self.assertEqual(routes[0], "http://127.0.0.1:9")
        self.assertIsNone(routes[-1])
        self.assertTrue(all(r is None or r.startswith(("http://", "https://")) for r in routes))
        self.assertEqual(len(routes), len(set(routes)))

    def test_proxy_candidates_dedupes_and_skips_socks(self):
        env = {"YTD_TTS_PROXY": "http://127.0.0.1:9",
               "HTTPS_PROXY": "http://127.0.0.1:9",
               "ALL_PROXY": "socks5://127.0.0.1:1"}
        with mock.patch.dict(os.environ, env, clear=True):
            routes = sr._proxy_candidates()
        self.assertEqual(routes.count("http://127.0.0.1:9"), 1)
        self.assertNotIn("socks5://127.0.0.1:1", routes)
        self.assertIsNone(routes[-1])


class SayHelpersTest(unittest.TestCase):
    def setUp(self):
        self._old = sr._SAY["voices"]
        self.addCleanup(lambda: sr._SAY.__setitem__("voices", self._old))
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)
        os.environ.pop("YTD_SAY_ZH", None)
        os.environ.pop("YTD_SAY_EN", None)

    def test_say_list_returns_cached_voices(self):
        sr._SAY["voices"] = {"Tingting": "zh_CN", "Samantha": "en_US"}
        self.assertEqual(sr._say_list(), {"Tingting": "zh_CN", "Samantha": "en_US"})

    def test_say_pick_prefers_explicit_env(self):
        sr._SAY["voices"] = {"Tingting": "zh_CN", "Samantha": "en_US"}
        with mock.patch.dict(os.environ, {"YTD_SAY_ZH": "Tingting"}):
            pick = sr._say_pick()
        self.assertEqual(pick["zh"], "Tingting")
        self.assertEqual(pick["en"], "Samantha")

    def test_say_pick_falls_back_to_locale(self):
        sr._SAY["voices"] = {"Some Voice": "zh_CN", "Another Voice": "en_US"}
        self.assertEqual(sr._say_pick(), {"zh": "Some Voice", "en": "Another Voice"})

    def test_say_pick_with_no_voices(self):
        sr._SAY["voices"] = {}
        self.assertEqual(sr._say_pick(), {"zh": None, "en": None})

    def test_say_available_is_boolean(self):
        self.assertIsInstance(sr._say_available(), bool)


if __name__ == "__main__":
    unittest.main()
