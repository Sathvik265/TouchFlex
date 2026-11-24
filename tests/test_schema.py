import base64
import copy
import unittest

from touchflex import defaults, schema
from touchflex.schema import ValidationError, normalize_store

PNG_1x1 = base64.b64encode(bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")).decode()


def base(**over):
    p = {"id": "p", "name": "P", "matchBundleIds": ["com.x.y"], "buttons": [
        {"type": "button", "label": "x", "action": {"kind": "none"}}]}
    p.update(over)
    return {"version": 1, "profiles": [p]}


class SchemaTest(unittest.TestCase):
    def bad(self, doc, fragment):
        with self.assertRaises(ValidationError) as cm:
            normalize_store(doc)
        self.assertTrue(any(fragment in p for p in cm.exception.problems), cm.exception.problems)

    def test_defaults_are_valid(self):
        st = normalize_store(defaults.default_store(include_mine=False))
        self.assertEqual(sum(p["fallback"] for p in st["profiles"]), 1)

    def test_normalisation_is_idempotent(self):
        st = normalize_store(defaults.default_store(include_mine=False))
        self.assertEqual(normalize_store(copy.deepcopy(st)), st)

    def test_rejects_bad_ids_and_names(self):
        self.bad(base(id="Bad Id"), ".id")
        self.bad(base(name=""), ".name")
        self.bad(base(name="a\x07b"), "control characters")

    def test_rejects_bad_bundle_ids_and_regexes(self):
        self.bad(base(matchBundleIds=["com.x y"]), "not a bundle identifier")
        self.bad(base(matchBundleIds=["re:("]), "invalid regular expression")

    def test_duplicate_bundle_id_across_profiles(self):
        doc = base()
        doc["profiles"].append({"id": "q", "name": "Q", "matchBundleIds": ["com.x.y"], "buttons": []})
        self.bad(doc, "used by both")

    def test_single_fallback(self):
        doc = {"version": 1, "profiles": [
            {"id": "a", "name": "A", "fallback": True, "buttons": []},
            {"id": "b", "name": "B", "fallback": True, "buttons": []}]}
        self.bad(doc, "only one enabled fallback")
        self.bad({"version": 1, "profiles": [{"id": "a", "name": "A", "fallback": True,
                                               "matchBundleIds": ["x.y"], "buttons": []}]}, "cannot have match rules")

    def test_actions(self):
        btn = lambda a: base(buttons=[{"type": "button", "label": "x", "action": a}])
        self.bad(btn({"kind": "keyCombo", "combo": "cmd+nope"}), "unknown key")
        self.bad(btn({"kind": "media", "key": "eject"}), "unknown media key")
        self.bad(btn({"kind": "shell", "command": ""}), "must not be empty")
        self.bad(btn({"kind": "openUrl", "url": "javascript:alert(1)"}), "not allowed")
        self.bad(btn({"kind": "openUrl", "url": "https://a b"}), "scheme:target")
        self.bad(btn({"kind": "rm -rf"}), "unknown action kind")
        ok = normalize_store(btn({"kind": "keyCombo", "combo": "CMD+Shift+]"}))
        self.assertEqual(ok["profiles"][0]["buttons"][0]["action"]["combo"], "shift+cmd+]")

    def test_shell_text_kept_verbatim(self):
        cmd = "printf '%s\\n' \"$HOME\" ; echo `id` && rm -i /tmp/x # user-authored"
        st = normalize_store(base(buttons=[{"type": "button", "label": "x", "action": {"kind": "shell", "command": cmd}}]))
        self.assertEqual(st["profiles"][0]["buttons"][0]["action"]["command"], cmd)

    def test_icons(self):
        ok = lambda icon: normalize_store(base(buttons=[{"type": "button", "label": "x", "icon": icon}]))
        self.assertEqual(ok("sf:play.fill")["profiles"][0]["buttons"][0]["icon"], {"kind": "sf", "value": "play.fill"})
        self.assertEqual(ok({"kind": "png", "value": "data:image/png;base64," + PNG_1x1})["profiles"][0]["buttons"][0]["icon"]["value"], PNG_1x1)
        self.bad(base(buttons=[{"type": "button", "label": "x", "icon": "sf:Bad Name"}]), "SF Symbol")
        self.bad(base(buttons=[{"type": "button", "label": "x", "icon": {"kind": "png", "value": base64.b64encode(b"GIF89a").decode()}}]), "not a PNG")
        self.bad(base(buttons=[{"type": "button", "label": "x", "icon": {"kind": "png", "value": "!!!"}}]), "base64")

    def test_button_fields(self):
        b = lambda **kw: base(buttons=[dict({"type": "button", "label": "x"}, **kw)])
        self.bad(b(color="red"), "#RRGGBB")
        self.bad(b(width=5000), "between 10 and 1000")
        self.bad(b(width=True), "between 10 and 1000")
        self.bad(b(align="middle"), "left, center or right")
        self.bad(b(label="x" * 41), "longer than 40")
        self.bad(base(buttons=[{"type": "button", "label": ""}]), "needs a label or an icon")
        self.bad(base(buttons=[{"type": "widget", "widget": "notawidget"}]), "unknown widget")
        self.bad(base(buttons=[{"type": "nope"}]), "unknown type")
        self.bad(base(buttons=[{"type": "scriptTitle", "source": "x", "refreshInterval": 0}]), "refreshInterval")

    def test_url_patterns(self):
        self.bad(base(matchUrlPatterns=["https://youtube.com"]), "use a host")
        st = normalize_store(base(matchUrlPatterns=["YouTube.com/watch", "re:^https://x\\.org/"]))
        self.assertEqual(st["profiles"][0]["matchUrlPatterns"], ["youtube.com/watch", "re:^https://x\\.org/"])

    def test_limits_and_top_level(self):
        self.bad([], "JSON object")
        self.bad({"version": 2, "profiles": []}, "unsupported schema version")
        doc = base(buttons=[{"type": "button", "label": "x"}] * (schema.MAX_BUTTONS + 1))
        self.bad(doc, "at most")
        self.bad({"version": 1, "profiles": [], "settings": {"urlPollSeconds": 0.01}}, "urlPollSeconds")


if __name__ == "__main__":
    unittest.main()
