"""Automatic de-slop (the auto option): the prompt hook and the stop hold.
Run: python -I tests/test_auto.py"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as T  # noqa: E402
import deslop_auto as A  # noqa: E402
import deslop_config as C  # noqa: E402
import deslop_gate as G  # noqa: E402
from test_gate import NeedsBash  # noqa: E402

SEND_ASKS = ("Write a post for the team channel about the new export",
             "draft an email to the vendor about the renewal",
             "Can you update the status for this week?",
             "Write the release notes for 2.3")
OTHER = ("What does this function return?",
         "fix the bug in export.py",
         "write a test for the parser",
         "/deslop drafts/post.md",
         "deslop this email",
         "How many rows did the export write?")

DRAFT = ("The nightly export now writes one file per table to the shared folder. It finishes in two "
         "minutes for the March data, down from nine. The finance team reads it each morning.\n")


def entry_user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def entry_tool(name, inp):
    return {"type": "assistant", "message": {"role": "assistant",
                                             "content": [{"type": "tool_use", "name": name, "input": inp}]}}


class Prompt(T.TempDir, unittest.TestCase):
    def cfg(self, **kw):
        c = C.load(str(self.store))
        c.update(kw)
        return c

    def test_send_asks_get_the_line_and_others_get_nothing(self):
        for p in SEND_ASKS:
            with self.subTest(p=p):
                out = A.hook_prompt({"prompt": p}, self.cfg(auto=True))
                self.assertIn("deslop", out["hookSpecificOutput"]["additionalContext"])
                self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        for p in OTHER:
            with self.subTest(p=p):
                self.assertIsNone(A.hook_prompt({"prompt": p}, self.cfg(auto=True)))

    def test_off_by_default(self):
        self.assertFalse(C.load(str(self.store))["auto"])
        self.assertIsNone(A.hook_prompt({"prompt": SEND_ASKS[0]}, self.cfg()))
        self.assertEqual(G.run_hook("prompt", json.dumps({"prompt": SEND_ASKS[0]}), self.cfg()), (0, None))

    def test_the_off_switch(self):
        os.environ["DESLOP_AUTO_OFF"] = "1"
        try:
            self.assertIsNone(A.hook_prompt({"prompt": SEND_ASKS[0]}, self.cfg(auto=True)))
        finally:
            del os.environ["DESLOP_AUTO_OFF"]


class Stop(T.TempDir, unittest.TestCase):
    def cfg(self, **kw):
        c = C.load(str(self.store))
        c.update(auto=True, **kw)
        return c

    def transcript(self, entries):
        p = self.tmp / "t.jsonl"
        p.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")
        return {"session_id": "s1", "transcript_path": str(p)}

    def test_a_send_ask_with_no_pass_is_held_once(self):
        pay = self.transcript([entry_user(SEND_ASKS[0])])
        out = A.auto_stop(pay, self.cfg())
        self.assertEqual(out["decision"], "block")
        self.assertIn("deslop", out["reason"])
        self.assertIsNone(A.auto_stop(dict(pay, stop_hook_active=True), self.cfg()))

    def test_the_pass_clears_it(self):
        for call in (entry_tool("Bash", {"command": "python3 scripts/deslop.py check d.md --before b.md"}),
                     entry_tool("Skill", {"skill": "pm-deslop:deslop"})):
            with self.subTest(call=call):
                self.assertIsNone(A.auto_stop(self.transcript([entry_user(SEND_ASKS[1]), call]), self.cfg()))

    def test_only_the_last_turn_counts(self):
        pay = self.transcript([entry_user(SEND_ASKS[0]), entry_user(OTHER[0])])
        self.assertIsNone(A.auto_stop(pay, self.cfg()))

    def test_a_file_under_gate_paths_needs_the_pass_after_its_write(self):
        d = self.write("drafts/post.md", DRAFT)
        glob = "*/drafts/*"
        ran = entry_tool("Bash", {"command": "py -3 deslop.py check drafts/post.md"})
        wrote = entry_tool("Write", {"file_path": d, "content": DRAFT})
        out = A.auto_stop(self.transcript([entry_user(OTHER[0]), wrote]), self.cfg(gate_paths=[glob]))
        self.assertEqual(out["decision"], "block")
        self.assertIn("post.md", out["reason"])
        self.assertIsNone(A.auto_stop(self.transcript([entry_user(OTHER[0]), wrote, ran]),
                                      self.cfg(gate_paths=[glob])))
        # A pass before the write does not count.
        self.assertIsNotNone(A.auto_stop(self.transcript([entry_user(OTHER[0]), ran, wrote]),
                                         self.cfg(gate_paths=[glob])))
        # No gate_paths: a file alone holds nothing.
        self.assertIsNone(A.auto_stop(self.transcript([entry_user(OTHER[0]), wrote]), self.cfg()))

    def test_messages_to_agents_are_not_outbound(self):
        notes = [entry_user("Send the update message to the docs stream"),
                 entry_tool("SendMessage", {"to": "stream-d", "message": DRAFT})]
        self.assertIsNone(A.auto_stop(self.transcript(notes), self.cfg()))
        brief = [entry_user("Write a status message for Dana"), entry_tool("Agent", {"prompt": DRAFT})]
        self.assertIsNone(A.auto_stop(self.transcript(brief), self.cfg()))
        self.assertFalse(A.is_send_ask("send a message to the subagent with the new brief"))
        self.assertIsNone(A.hook_prompt({"prompt": "Draft a message to the coordinator agent"}, self.cfg()))
        # A file that leaves the chat is still held, agents or not.
        d = self.write("drafts/post.md", DRAFT)
        e = [entry_user(OTHER[0]), entry_tool("SendMessage", {"message": "x"}),
             entry_tool("Write", {"file_path": d, "content": DRAFT})]
        self.assertIsNotNone(A.auto_stop(self.transcript(e), self.cfg(gate_paths=["*/drafts/*"])))

    def test_injected_notices_are_not_prompts(self):
        note = entry_user("<task-notification>Background command completed. Update the status message."
                          "</task-notification>")
        self.assertIsNone(A.auto_stop(self.transcript([entry_user(OTHER[0]), note]), self.cfg()))
        self.assertIsNone(A._prompt_text(entry_user("<system-reminder>write the post</system-reminder>")))
        self.assertIsNone(A.hook_prompt({"prompt": "<task-notification>Write the post</task-notification>"},
                                        self.cfg()))

    def test_a_slash_command_is_read_as_typed(self):
        wrapped = ("<command-message>notes</command-message>\n<command-name>/notes</command-name>\n"
                   "<command-args>taking notes. dont change the draft yet</command-args>")
        self.assertEqual(A.typed(wrapped), "/notes taking notes. dont change the draft yet")
        self.assertEqual(A.typed("plain words"), "plain words")
        self.assertIsNone(A.auto_stop(self.transcript([entry_user(wrapped)]), self.cfg()))

    def test_a_bad_transcript_holds_nothing(self):
        self.assertIsNone(A.auto_stop({"transcript_path": str(self.tmp / "none.jsonl")}, self.cfg()))
        self.assertIsNone(A.auto_stop({}, self.cfg()))


class Warnings(T.TempDir, unittest.TestCase):
    """The reply stays short, and what the skill says to tell the user still gets through."""

    def test_the_hook_and_the_skill_let_a_warning_through(self):
        cfg = dict(C.load(str(self.store)), auto=True, extensions=[".md"], gate_paths=["*/drafts/*"], min_words=20)
        ask = {"type": "user", "message": {"content": SEND_ASKS[0]}}
        path = self.write("drafts/p.md", "word " * 30)
        wrote = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Write", "input": {"file_path": path}}]}}
        said = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Here it is."}]}}
        for text in (A.SEND_LINE, A.stop_reason([ask, said], cfg), A.stop_reason([ask, wrote], cfg)):
            with self.subTest(text=text[:60]):
                self.assertIn("what the skill says to tell the user", text)
                self.assertNotIn("final text only", text)
        skill = (T.PLUGIN / "skills/deslop/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Add one line for each thing a step above says to tell the user", skill)
        self.assertNotIn("Never list a fact you left out", skill)


class Hooks(NeedsBash, T.TempDir, unittest.TestCase):
    def hook(self, event, payload, **opts):
        env = {k: v for k, v in T.ENV.items() if not k.startswith("CLAUDE_PLUGIN_OPTION_")}
        env.update(CLAUDE_PLUGIN_ROOT=str(T.PLUGIN), DESLOP_HOME=str(self.store))
        env.update({"CLAUDE_PLUGIN_OPTION_" + k.upper(): v for k, v in opts.items()})
        r = subprocess.run([self.bash, str(T.PLUGIN / "hooks" / "run.sh"), event], input=json.dumps(payload),
                           capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def test_run_sh_prompt_off_and_on(self):
        self.assertEqual(self.hook("prompt", {"prompt": SEND_ASKS[0]}), {})
        self.assertEqual(self.hook("prompt", {"prompt": SEND_ASKS[0]}, auto="false"), {})
        out = self.hook("prompt", {"prompt": SEND_ASKS[0]}, auto="true")
        self.assertIn("deslop", out["hookSpecificOutput"]["additionalContext"])
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "config.json").write_text(json.dumps({"auto": True}), encoding="utf-8")
        out = self.hook("prompt", {"prompt": SEND_ASKS[0]})
        self.assertIn("deslop", out["hookSpecificOutput"]["additionalContext"])

    def test_run_sh_stop_holds_with_auto_on(self):
        p = self.tmp / "t.jsonl"
        p.write_text(json.dumps(entry_user(SEND_ASKS[0])) + "\n", encoding="utf-8")
        pay = {"session_id": "s1", "transcript_path": str(p)}
        self.assertEqual(self.hook("stop", pay), {})
        self.assertEqual(self.hook("stop", pay, auto="true")["decision"], "block")
        self.assertEqual(self.hook("stop", dict(pay, stop_hook_active=True), auto="true"), {})


class Manifest(unittest.TestCase):
    def test_hooks_json_and_plugin_json_name_the_prompt_hook_and_option(self):
        hooks = json.loads((T.PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        cmd = hooks["UserPromptSubmit"][0]["hooks"][0]["command"]
        self.assertTrue(cmd.endswith("run.sh\" prompt"), cmd)
        uc = json.loads((T.PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["userConfig"]
        self.assertIs(uc["auto"]["default"], False)


if __name__ == "__main__":
    unittest.main()
