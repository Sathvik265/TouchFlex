"""Text suggestions widget and "type text" actions."""
import json
import os
import shlex
import sys
import tempfile
import threading
import time
import unittest

import test_api
from helpers import SandboxTest, rb
from touchflex import compiler, macos, schema, server, text

FAKE = r'''#!PY
import json, sys
typed = []
for line in sys.stdin:
    r = json.loads(line)
    op = r.get("op")
    if op == "suggest":
        out = {"ok": True, "out": "\n".join(["the", "they", "there"][: r.get("limit", 3)])}
    elif op == "axTrusted":
        out = {"ok": True, "out": "yes"}
    elif op in ("accept", "type"):
        with open(sys.argv[1], "a") as f:
            f.write(op + ":" + r["text"] + "\n")
        out = {"ok": True, "out": ""}
    else:
        out = {"ok": True, "out": ""}
    sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()
'''


def store_with(*buttons):
    return schema.normalize_store({"version": 1, "profiles": [
        {"id": "a", "name": "A", "matchBundleIds": ["com.a"], "buttons": list(buttons)}]})


class CompileTest(unittest.TestCase):
    def test_suggestion_slots(self):
        items = compiler.compile_items(store_with({"type": "widget", "widget": "textSuggest", "params": {"slots": 4}}))
        self.assertEqual(len(items), 4)
        for i, it in enumerate(items):
            self.assertEqual(it["type"], "appleScriptTitledButton")
            self.assertIn(f"item {i + 1} of ls", it["source"]["inline"])
            cmd = shlex.split(it["actions"][0]["shellArguments"][1])
            self.assertEqual(json.loads(cmd[cmd.index("-d") + 1]), {"slot": i})
            self.assertTrue(cmd[cmd.index("-d") + 2].endswith("/api/text/accept"))

    def test_type_text_is_shell_quoted(self):
        tricky = "it's \"$(rm -rf ~)\" 😂"
        b = {"type": "button", "label": "x", "action": {"kind": "typeText", "text": tricky}}
        it = compiler.compile_items(store_with(b))[0]
        cmd = shlex.split(it["actions"][0]["shellArguments"][1])
        self.assertEqual(json.loads(cmd[cmd.index("-d") + 1]), {"text": tricky})
        self.assertEqual(compiler.type_texts(store_with(b)), {tricky})

    def test_type_text_validation(self):
        for bad in ("", "a\x07b", "x" * 201):
            with self.assertRaises(schema.ValidationError):
                store_with({"type": "button", "label": "x", "action": {"kind": "typeText", "text": bad}})


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class HelperBase(SandboxTest):
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.tmp, "typed.log")
        exe = os.path.join(self.tmp, "helper")
        with open(exe, "w") as f:
            f.write(FAKE.replace("#!PY", "#!" + sys.executable))
        os.chmod(exe, 0o755)
        wrapper = os.path.join(self.tmp, "helper.sh")
        with open(wrapper, "w") as f:
            f.write(f'#!/bin/sh\nexec "{exe}" "{self.log}"\n')
        os.chmod(wrapper, 0o755)
        self.old = os.environ.get("TOUCHFLEX_HELPER")
        os.environ["TOUCHFLEX_HELPER"] = wrapper
        macos._helper = None
        self.s = text.Suggester()

    def tearDown(self):
        h = macos.helper()
        if h:
            with h.lock:
                h._kill()
        macos._helper = None
        if self.old is None:
            os.environ.pop("TOUCHFLEX_HELPER", None)
        else:
            os.environ["TOUCHFLEX_HELPER"] = self.old
        super().tearDown()

    def typed(self):
        return read(self.log).splitlines() if os.path.exists(self.log) else []


class HelperTextTest(HelperBase):
    def test_suggestions_written_and_accepted(self):
        self.s.slots = 2
        self.s.refresh()
        self.assertEqual(read(text.suggest_file()), "the\nthey\n")
        self.assertTrue(self.s.accept(1))
        self.assertEqual(self.typed(), ["accept:they"])
        self.assertEqual(read(text.suggest_file()), "\n")  # cleared until the next poll
        self.assertFalse(self.s.accept(5))

    def test_hidden_widget_clears_suggestions(self):
        self.s.slots = 3
        self.s.refresh()
        self.s.slots = 0
        self.s.refresh()
        self.assertEqual(self.s.current, [])

    def test_status_and_type(self):
        st = text.status()
        self.assertEqual((st["helper"], st["trusted"]), (True, True))
        text.type_text("👍")
        self.assertEqual(self.typed(), ["type:👍"])


class TypeEndpointTest(HelperBase):
    def setUp(self):
        super().setUp()
        self.write_original()
        self.srv = server.make_server(0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = test_api.ApiTest.req

    def test_only_configured_texts_are_typed(self):
        st = {"version": 1, "profiles": [{"id": "a", "name": "A", "matchBundleIds": ["com.a"], "buttons": [
            {"type": "button", "label": "x", "action": {"kind": "typeText", "text": "😂"}}]}]}
        self.assertEqual(self.req("PUT", "/api/profiles", body=st)[0], 200)
        self.assertEqual(self.req("POST", "/api/text/type", body={"text": "😂"})[0], 200)
        self.assertEqual(self.req("POST", "/api/text/type", body={"text": "rm -rf ~\n"})[0], 403)
        self.assertEqual(self.typed(), ["type:😂"])


if __name__ == "__main__":
    unittest.main()
