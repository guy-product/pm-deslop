"""More shapes of a copy, a send and a write that the gate reads, and what must still pass.
Run: python -I tests/test_gate_shapes.py

Nothing here runs a clipboard command: each one is only handed to the hook as text."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as T  # noqa: E402
import deslop_auto as A  # noqa: E402
import deslop_config as C  # noqa: E402
import deslop_gate as G  # noqa: E402
from test_gate import GOOD, UNCHECKED, GateOn, NeedsBash  # noqa: E402

OK = GOOD.strip()
UN = UNCHECKED


class Copies(GateOn, T.TempDir, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.write("un.md", UN + "\n")
        self.write("ok.md", GOOD)
        self.write("docs/ok.md", GOOD)
        self.write("docs/un2.md", UN + "\n")
        self.write("x.txt", "one two\n")
        G.run_check(GOOD, self.cfg(), store=str(self.store))

    def why(self, cmd, tool="Bash", **kw):
        out = G.hook_pre({"tool_name": tool, "cwd": str(self.tmp), "tool_input": {"command": cmd}}, self.cfg(**kw))
        return out["hookSpecificOutput"]["permissionDecisionReason"] if out else ""

    def held(self, *cmds, tool="Bash"):
        for cmd in cmds:
            with self.subTest(held=cmd):
                self.assertTrue(self.why(cmd, tool))

    def passes(self, *cmds, tool="Bash"):
        for cmd in cmds:
            with self.subTest(passes=cmd):
                self.assertEqual(self.why(cmd, tool), "")

    def test_a_file_read_in_a_quoted_substitution(self):
        shapes = ('echo "$(cat F)" | clip', 'wl-copy "$(cat F)"', 'pbcopy <<< "$(cat F)"',
                  "printf '%s' \"$(cat F)\" | pbcopy", 'echo "$(cat "F")" | clip', 'echo "`cat F`" | clip',
                  't="$(cat F)"; echo "$t" | clip', "clip <<END\n$(cat F)\nEND",
                  'echo "$(cd docs && cat ../F)" | clip')
        self.held(*(s.replace("F", "un.md") for s in shapes))
        self.passes(*(s.replace("F", "ok.md") for s in shapes))
        ps = ('Set-Clipboard -Value "$(Get-Content F -Raw)"', '@"\n$(Get-Content F -Raw)\n"@ | Set-Clipboard')
        self.held(*(s.replace("F", "un.md") for s in ps), tool="PowerShell")
        self.passes(*(s.replace("F", "ok.md") for s in ps), tool="PowerShell")
        self.held('echo "$(sed s/two/five/ ok.md)" | clip', 'echo "$(cat un.md | clip)"',
                  'echo "$(date) ' + OK + '" | clip')
        self.passes('echo "$(git log -1)" | clip', 'echo "$(wc -w un.md)" | clip', "echo 'cost: $(5' | clip",
                    'git commit -m "$(cat <<\'EOF\'\nit\'s "clip < un.md" now\nEOF\n)"',
                    'git commit -m "costs $(5"', 'echo "\\$(cat un.md)" | clip')

    def test_an_unclosed_substitution_is_read_fast(self):
        import time  # noqa: PLC0415
        for cmd in ('echo "' + "$(" * 20000 + '" | clip', 'echo "' + "$(a " * 20000, "a\n" * 50000 + "clip",
                    "(" * 20000 + "clip", "clip <<A\n" + "$(" * 20000 + "\nA", "a | \n" * 5000 + "clip",
                    "powershell " + "-a b " * 5000 + "| clip", "A=b " * 5000 + "clip",
                    "{ " * 20000 + "clip x"):
            t = time.perf_counter()
            self.why(cmd)
            self.assertLess(time.perf_counter() - t, 5, cmd[:30])

    def test_a_nested_shell_with_flags_or_piped_text(self):
        for f, check in (("un.md", self.held), ("ok.md", self.passes)):
            check(f'powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-Content {f} | Set-Clipboard"',
                  f'pwsh -NoProfile -w hidden -c "Get-Content {f} | Set-Clipboard"',
                  f'powershell "Get-Content {f} | Set-Clipboard"',
                  f'bash -lc "pbcopy < {f}"', f'cmd.exe //c "type {f} | clip"',
                  f"cat {f} | powershell -NoProfile -Command '$input | Set-Clipboard'",
                  f"cat {f} | bash -c 'clip'", f"bash -c 'clip' < {f}", f'cd docs && bash -c "clip < ../{f}"')
        self.held("cat ok.md | powershell -c '$input -replace \"two\",\"five\" | Set-Clipboard'",
                  "cat ok.md | sed s/two/five/ | bash -c 'clip'")
        self.passes('powershell -ExecutionPolicy Bypass -Command "Get-Content un.md"', "bash -lc 'cat un.md'",
                    "cat un.md | bash -c 'wc -w'")

    def test_a_clipboard_command_after_a_keyword_a_variable_or_a_brace(self):
        for f, check in (("un.md", self.held), ("ok.md", self.passes)):
            check(f"if command -v pbcopy; then pbcopy < {f}; fi", f"LANG=en_US.UTF-8 pbcopy < {f}",
                  f"for f in 1; do clip < {f}; done", f'A="x" B=2 clip < {f}', f"if true; then cat {f} | clip; fi",
                  f"env LANG=C pbcopy < {f}")
            check(f"if (Test-Path {f}) {{ Set-Clipboard -Value (Get-Content {f} -Raw) }}",
                  f"if (Test-Path {f}) {{ Get-Content {f} -Raw | Set-Clipboard }}",
                  f"try {{ Set-Clipboard (Get-Content {f} -Raw) }} catch {{ }}", tool="PowerShell")
        self.held(f'a="{UN}" b="x"; echo "$a" | clip')
        self.passes("echo then clip < un.md", "awk 'BEGIN { clip }' un.md", "echo {clip,un.md}", "echo ${clip} un.md")

    def test_text_in_several_strings_is_judged_as_a_whole(self):
        words = UN.replace(",", "").rstrip(".").split()
        a, b, c = " ".join(words[:9]), " ".join(words[9:18]), " ".join(words[18:])
        self.held(f"printf '%s\\n' \"{a}\" \"{b}\" \"{c}\" | clip", f'(echo "{a}"; echo "{b}"; echo "{c}") | clip',
                  'printf "%s\\n" "Wire money now" "$(cat ok.md)" | clip')
        self.held("Set-Clipboard 'The team''s plan moves every customer to the new region, it''s done by the end "
                  "of the month and we''ll email each owner first'", tool="PowerShell")
        self.passes(f"printf '%s\\n' \"{a}\" | clip", "printf '%s %s\\n' \"$(cat ok.md)\" | clip",
                    't="$(cat ok.md)"; u=x; echo "$t $u" | clip', 'cat ok.md | tee "My Out.txt" | clip',
                    'cat ok.md | clip && echo "Copied the draft"')
        three = "The export runs each night now.\nIt writes one file per table to disk.\nFinance reads it each day.\n"
        G.run_check(three, self.cfg(), store=str(self.store))
        self.passes("printf '%s\\n' " + " ".join(f'"{x}"' for x in three.strip().split("\n")) + " | clip")

    def test_a_file_an_earlier_command_may_make(self):
        for cmd in ("python gen.py -o new.md && cat new.md | clip", "python gen.py -o new.md; clip < new.md",
                    'python gen.py -o new.md && cat "new.md" | clip'):
            with self.subTest(cmd=cmd):
                self.assertIn("does not exist yet", self.why(cmd))
        self.assertIn("does not exist yet", self.why("python g.py; Get-Content new.md | scb", "PowerShell"))
        self.passes("git add x && echo notes.md | clip", "cd docs && cat gone.md | clip",
                    "git pull && cat ok.md | clip", "git pull && cat ok.md | tee new.md | clip")

    def test_a_checked_file_copied_by_cp_dd_install_or_settext(self):
        for f, check in (("un.md", self.held), ("ok.md", self.passes)):
            check(f"cp {f} /dev/clipboard", f"dd if={f} of=/dev/clipboard", f"install {f} /dev/clipboard",
                  f"cat {f} > /dev/clipboard")
            check(f"[Windows.Forms.Clipboard]::SetText((Get-Content {f} -Raw))",
                  f"[System.Windows.Forms.Clipboard]::SetText([IO.File]::ReadAllText('{f}'))",
                  f"(Get-Content {f} -Raw).Trim() | Set-Clipboard", tool="PowerShell")
        self.held("dd if=ok.md of=/dev/clipboard conv=ucase", "sed 1d ok.md > /dev/clipboard")
        self.held("[Windows.Forms.Clipboard]::SetText((Get-Content ok.md -Raw).ToUpper())",
                  "[Windows.Forms.Clipboard]::SetText((Get-Content ok.md | Select-Object -First 1))",
                  "[Windows.Forms.Clipboard]::SetText((sed 1d ok.md))", tool="PowerShell")

    def test_quotes_in_comments_and_escaped_quotes(self):
        for tool in ("Bash", "PowerShell"):
            self.held("# don't lose it\ncat un.md | clip", "ls # it's here\ncat un.md | clip",
                      "cat un.md | # it's piped\n clip", tool=tool)
            self.passes("# don't lose it\ncat ok.md | clip", "# cat un.md | clip", "ls # cat un.md | clip", tool=tool)
        self.held("<# don't #> cat un.md | clip", tool="PowerShell")
        self.held("echo don\\'t; cat un.md | clip", "echo ${#x} a#b; cat un.md | clip",
                  "echo '# x' && cat un.md | clip", "echo '" + "# " + UN + "' | clip")

    def test_a_file_edited_in_place_first(self):
        for cmd in ("sed -i s/two/five/ ok.md && cat ok.md | clip", "sed -i.bak -e s/two/five/ 'ok.md'; clip < ok.md",
                    "sed -E --in-place s/two/five/ ok.md; clip < ok.md", "perl -pi -e s/two/five/ ok.md; clip < ok.md",
                    'py -3 "a/deslop.py" fix ok.md && clip < ok.md', "npx prettier --write ok.md && clip < ok.md"):
            with self.subTest(cmd=cmd):
                self.assertIn("in one go", self.why(cmd))
        self.passes("sed -n 1p ok.md; cat ok.md | clip", "sed -i s/a/b/ x.txt && cat ok.md | clip",
                    "deslop.py check ok.md && clip < ok.md")

    def test_a_quoted_write_target(self):
        for cmd, tool in (("cat > \"ok.md\" <<'EOF'\nnew\nEOF\nclip < ok.md", "Bash"),
                          ("cat > ok.md <<'EOF'\nnew\nEOF\nclip < ok.md", "Bash"),
                          ("cp x.txt \"ok.md\"; clip < ok.md", "Bash"), ("cp x.txt ok.md 2>/dev/null; clip < ok.md", "Bash"),
                          ("echo hi | tee 'ok.md'; clip < ok.md", "Bash"),
                          ("Set-Content 'ok.md' 'new'; Get-Content ok.md | scb", "PowerShell"),
                          ("Set-Content -Value 'new' -Path 'ok.md'; Get-Content ok.md | scb", "PowerShell")):
            with self.subTest(cmd=cmd):
                self.assertIn("in one go", self.why(cmd, tool))
        self.passes("echo 'a > ok.md'; clip < ok.md", 'cp ok.md "x2.txt"; clip < ok.md', "ls > 'l.txt'; clip < ok.md")

    @unittest.skipUnless(os.name == "nt", "Git Bash's /tmp is a Windows folder of another name")
    def test_git_bash_tmp(self):
        with mock.patch.dict(os.environ, {"TEMP": str(self.tmp), "TMP": str(self.tmp)}):
            self.held("cat /tmp/un.md | clip", "clip < /tmp/un.md", "cd /tmp && cat un.md | clip",
                      "cp x.txt /tmp/ok.md && clip < /tmp/ok.md")
            self.passes("cat /tmp/ok.md | clip", "clip < /tmp/ok.md", "cd /tmp/docs && clip < ok.md")

    def test_a_pipe_that_goes_on_to_the_next_line(self):
        for f, check in (("un.md", self.held), ("ok.md", self.passes)):
            check(f"cat {f} |\n  clip", f"cat {f} |\n\n  clip", f"cat {f} | # note\n clip")
            check(f"Get-Content {f} |\n  Set-Clipboard", f"Get-Content {f}\n  | Set-Clipboard", tool="PowerShell")
        self.held("cat <<'EOF' |\n" + UN + "\nEOF\nclip")
        self.passes("cat un.md\nclip < ok.md", "cat un.md ||\nclip < ok.md", "echo 'a |'\nclip < ok.md")

    def test_a_group_piped_to_the_clipboard(self):
        for f, check in (("un.md", self.held), ("ok.md", self.passes)):
            check(f"(cat {f}; echo) | clip", f"(cat {f} && echo) | clip", f"{{ cat {f}; }} | clip",
                  f"(cd docs && cat ../{f}) | clip", f"(cat {f}; echo) > /dev/clipboard", f"(cat {f}) | clip")
        self.held("(cat ok.md; echo) | sed s/two/five/ | clip", "(cd docs && cat un2.md) | clip")
        self.passes("(cat un.md; echo) > x.log; clip < ok.md", "(cat un.md; echo) || clip < ok.md",
                    "(cd docs; ls); clip < ok.md", "(git status; clip < ok.md)")

    def test_reading_the_clipboard_is_no_copy(self):
        self.passes("xclip -selection clipboard -o > un.md", "xsel -b -o > un.md", "xsel -bo > un.md",
                    "xclip -out > un.md", "xsel --output > un.md")
        self.held("xclip -selection clipboard un.md", "xclip -selection clipboard < un.md", "xsel -b -i < un.md",
                  "xclip -o > x.txt; xclip < un.md", "cat un.md | xclip -sel c")

    def test_powershell_quotes_are_not_bash_quotes(self):
        d = str(self.tmp) + "\\"
        self.held(f'Set-Location "{d}"; Get-Content un.md | Set-Clipboard',
                  'Copy-Item a.png "D:\\out\\"; Get-Content un.md | Set-Clipboard',
                  'Write-Host "a ""b"" `"c"; Get-Content un.md | Set-Clipboard', tool="PowerShell")
        self.passes(f'Set-Location "{d}"; Get-Content ok.md | Set-Clipboard', tool="PowerShell")
        self.held('echo "a \\" b"; cat un.md | clip')

    def test_a_checked_text_with_escaped_quotes(self):
        text = 'The note says "the export runs every night" and the finance team\'s lead reads it each morning before the standup.'
        G.run_check(text, self.cfg(), store=str(self.store))
        self.passes('echo "' + text.replace('"', '\\"') + '" | clip')
        self.passes("Set-Clipboard '" + text.replace("'", "''") + "'", 'Set-Clipboard "' + text.replace('"', '`"') + '"',
                    'Set-Clipboard "' + text.replace('"', '""') + '"', tool="PowerShell")
        self.held('echo "' + text.replace('"', '\\"').replace("night", "week") + '" | clip')

    def test_the_command_in_a_deny_runs_in_its_shell(self):
        self.assertIn('`& "', self.why("Get-Content un.md | scb", "PowerShell"))
        self.assertIn('`"', self.why("cat un.md | clip"))


class Sends(GateOn, T.TempDir, unittest.TestCase):
    def denied(self, tool, **kw):
        return bool(G.hook_pre({"tool_name": tool, "tool_input": {"text": UN}}, self.cfg(**kw)))

    def test_which_tools_send(self):
        for tool in ("mcp__chat__send_message", "mcp__list-manager__send_message", "mcp__get-stream__send_message",
                     "mcp__search_ads__post_comment", "mcp__slack-search__post_message", "mcp__mail__send_list_message",
                     "mcp__slack__slack_send_message", "mcp__postgres__send_message", "mcp__blog__post",
                     "mcp__postmark__email", "mcp__x__add_list_comment"):
            with self.subTest(send=tool):
                self.assertTrue(self.denied(tool))
        for tool in ("mcp__postgres__query", "mcp__postgres__execute_sql", "mcp__db__query", "mcp__mail__get_message",
                     "mcp__tracker__list_comments", "mcp__slack__slack_search_messages", "mcp__chat__message_search",
                     "mcp__messages__search", "mcp__plugin_a_b__read_post"):
            with self.subTest(read=tool):
                self.assertFalse(self.denied(tool))

    def test_every_copy_of_the_default_agrees(self):
        uc = json.loads((T.PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["userConfig"]
        self.assertEqual(uc["send_tools"]["default"], C.SEND_TOOLS)
        self.assertIn(f"SEND_TOOLS_DEFAULT='{C.SEND_TOOLS}'\n",
                      (T.PLUGIN / "hooks" / "run.sh").read_text(encoding="utf-8"))
        doc = T.PLUGIN.parent.parent / "docs" / "config.md"
        self.assertIn("`" + C.SEND_TOOLS.replace("|", "\\|") + "`", doc.read_text(encoding="utf-8"))

    def test_the_pass_mark_option_holds_a_lower_receipt(self):
        text = OK + "\nIt is a very fast export."
        ok, lines, rp = G.run_check(text, self.cfg(), store=str(self.store))
        self.assertTrue(ok, lines)
        score = json.loads(rp.read_text(encoding="utf-8"))["score"]
        self.assertLess(score, 100)
        pay = {"tool_name": "mcp__chat__send_message", "tool_input": {"text": text}}
        self.assertIsNone(G.hook_pre(pay, self.cfg()))
        for mark, held in ((100, True), (score, False), (80, False)):
            cfg = C.load(str(self.store), {"CLAUDE_PLUGIN_OPTION_PASS_MARK": str(mark), "CLAUDE_PLUGIN_OPTION_GATE": "true"})
            out = G.hook_pre(pay, cfg)
            with self.subTest(mark=mark):
                self.assertEqual(bool(out), held)
            if held:
                self.assertIn("--pass-mark 100", out["hookSpecificOutput"]["permissionDecisionReason"])


class Files(GateOn, T.TempDir, unittest.TestCase):
    def test_changed_lines_are_every_place_the_text_landed(self):
        text = "We utilize it.\nPlain line.\nThey utilize it.\n"
        edit = {"new_string": "utilize", "replace_all": True}
        self.assertEqual(G.changed_lines(text, "Edit", edit), {1, 3})
        text = "The file is here now.\nPlain line.\nIt is really very is here fast.\n"
        self.assertIn(3, G.changed_lines(text, "Edit", {"new_string": "is here"}))
        patch = {"structuredPatch": [{"oldStart": 2, "oldLines": 2, "newStart": 2, "newLines": 2,
                                      "lines": [" Plain line.", "-old", "+It is really very is here fast."]}]}
        self.assertEqual(G.changed_lines(text, "Edit", {"new_string": "is here"}, patch), {3})
        self.assertEqual(G.changed_lines(text, "Edit", {"new_string": "Plain line."}), {2})
        self.assertIsNone(G.changed_lines(text, "Write", {}))
        p = self.write("b.md", "We utilize it.\nPlain line.\nThey utilize it.\n")
        out = G.hook_post({"tool_name": "Edit", "tool_input": dict(edit, file_path=p)}, self.cfg(lint_hook=True))
        self.assertIn("2 finding(s)", out["hookSpecificOutput"]["additionalContext"])

    def test_a_receipt_keeps_no_words_of_the_ask_or_the_drop(self):
        before = GOOD + "Dana Whitfield asked for it.\n"
        ok, lines, rp = G.run_check(GOOD, self.cfg(), before=before, allow_drop=("Dana Whitfield",),
                                    grew="add the severance offer", store=str(self.store))
        self.assertTrue(ok, lines)
        raw = rp.read_text(encoding="utf-8")
        self.assertNotIn("Whitfield", raw)
        self.assertNotIn("severance", raw)
        self.assertEqual(json.loads(raw)["checks"], ["lint", "verify", "facts"])
        # One an older version wrote loses them when it is read, and still counts.
        rp.write_text(json.dumps(dict(json.loads(raw), grew="severance", allow_drop="Dana Whitfield")), encoding="utf-8")
        os.utime(rp, (1_500_000_000, 1_500_000_000))
        self.assertTrue(G.has_receipt(GOOD, str(self.store)))
        self.assertNotIn("Whitfield", rp.read_text(encoding="utf-8"))
        self.assertEqual(int(rp.stat().st_mtime), 1_500_000_000)

    def test_config_json_with_a_bom(self):
        self.store.mkdir(parents=True)
        (self.store / "config.json").write_bytes(b'\xef\xbb\xbf{"gate": true, "pass_mark": 99}')
        c = C.load(str(self.store))
        self.assertEqual((c["gate"], c["pass_mark"], c["_errors"]), (True, 99, []))

    def test_a_config_that_does_not_parse_is_named_by_the_hooks(self):
        import contextlib  # noqa: PLC0415
        import io  # noqa: PLC0415
        self.store.mkdir(parents=True)
        for text, said in (('{"gate": true,}', "config.json"), ('{"gate": true}', "")):
            (self.store / "config.json").write_text(text, encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                G.run_hook("pre", '{"tool_name": "Bash"}', C.load(str(self.store)))
            self.assertIn(said, err.getvalue()) if said else self.assertEqual(err.getvalue(), "")

    def test_a_gated_folder_reached_through_a_link(self):
        p = pathlib.Path(self.write("real/drafts/p.md", GOOD))
        link = self.tmp / "link"
        try:
            if os.name == "nt":
                import _winapi  # noqa: PLC0415
                _winapi.CreateJunction(str(self.tmp / "real"), str(link))
            else:
                link.symlink_to(self.tmp / "real", target_is_directory=True)
        except OSError:
            self.skipTest("no links here")
        seen = str(link / "drafts" / "p.md")
        for i, (glob, held) in enumerate(((f"{link}/drafts/*", True), ("*/drafts/*", True),
                                          (f"{p.resolve().parent}/*", True), (f"{link}/other/*", False))):
            cfg = self.cfg(gate_paths=[glob.replace("\\", "/")])
            G.hook_post({"tool_name": "Write", "session_id": f"s{i}", "tool_input": {"file_path": seen}}, cfg)
            with self.subTest(glob=glob):
                self.assertEqual(bool(G.hook_stop({"session_id": f"s{i}"}, cfg)), held)


class Auto(T.TempDir, unittest.TestCase):
    def test_one_word_is_not_both_the_writing_and_the_text(self):
        for p in ("update the dependencies", "please update the button color to blue",
                  "Update the lockfile, then update the lint rules", "the reply is slow"):
            with self.subTest(p=p):
                self.assertFalse(A.is_send_ask(p))
        for p in ("Can you update the status for this week?", "send an update to the team", "write an update for Dana",
                  "reply to Dana about the renewal", "draft a reply", "update the doc"):
            with self.subTest(p=p):
                self.assertTrue(A.is_send_ask(p))

    def test_a_gated_file_needs_the_pass_after_its_last_write(self):
        a, b = self.write("drafts/a.md", GOOD), self.write("drafts/b.md", GOOD)
        cfg = C.load(str(self.store))
        cfg.update(auto=True, gate_paths=["*/drafts/*"])

        def reason(*calls, ask="What is this?"):
            es = [{"type": "user", "message": {"role": "user", "content": ask}}]
            for c in calls:
                name, inp = ("Bash", {"command": "py -3 deslop.py check a.md"}) if c == "ran" else \
                    ("Write", {"file_path": c})
                es.append({"type": "assistant", "message": {"role": "assistant", "content": [
                    {"type": "tool_use", "name": name, "input": inp}]}})
            return A.stop_reason(es, cfg)
        self.assertIsNotNone(reason(a, "ran", a))
        self.assertIn("b.md", reason(a, "ran", b))
        self.assertNotIn("a.md", reason(a, "ran", b))
        self.assertIsNone(reason(a, "ran"))
        self.assertIsNone(reason(a, "ran", b, "ran"))
        self.assertIsNone(reason(a, "ran", ask="write a post"))
        self.assertIsNotNone(reason(ask="write a post"))


class Suite(unittest.TestCase):
    def test_the_auto_off_switch_of_the_shell_does_not_reach_the_tests(self):
        r = subprocess.run([sys.executable, "-I", "-c", "import sys, os; sys.path.insert(0, sys.argv[1]); import common; "
                            "print('DESLOP_AUTO_OFF' in os.environ, 'DESLOP_AUTO_OFF' in common.ENV)", str(T.HERE)],
                           capture_output=True, text=True, env=dict(os.environ, DESLOP_AUTO_OFF="1"), timeout=60)
        self.assertEqual(r.stdout.split(), ["False", "False"], r.stderr)


class FindsPython(NeedsBash, T.TempDir, unittest.TestCase):
    """run.sh runs the first Python that is new enough, and keeps its path."""

    def fake(self, folder, name, old=False):
        real = pathlib.Path(sys.executable).as_posix()
        d = self.tmp / folder
        d.mkdir(exist_ok=True)
        # An old one answers as a 3.9 does: the version test fails, and deslop.py does nothing.
        body = f'echo x >> "{(self.tmp / "asked").as_posix()}"\nexit 1\n' if old else f'exec "{real}" "$@"\n'
        (d / name).write_text("#!/bin/bash\n" + body, encoding="utf-8", newline="\n")
        os.chmod(d / name, 0o755)
        return str(d)

    def pre(self, *folders):
        bash_dir = pathlib.Path(self.bash).parent
        if any(p.name.lower().startswith("python") for p in bash_dir.iterdir()):
            self.skipTest("a python sits next to bash")
        env = {k: v for k, v in T.ENV.items() if not k.startswith("CLAUDE_PLUGIN_OPTION_")}
        env.update(CLAUDE_PLUGIN_ROOT=str(T.PLUGIN), DESLOP_HOME=str(self.store), CLAUDE_PLUGIN_OPTION_GATE="true",
                   PATH=os.pathsep.join([*folders, str(bash_dir)]))
        r = subprocess.run([self.bash, str(T.PLUGIN / "hooks" / "run.sh"), "pre"], capture_output=True, text=True,
                           input=json.dumps({"tool_name": "mcp__chat__send_message", "tool_input": {"text": UN}}),
                           encoding="utf-8", env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return '"deny"' in r.stdout, r.stderr

    def test_an_old_python_first_on_path_is_passed_over(self):
        old, new = self.fake("old", "python3", old=True), self.fake("new", "python3")
        self.store.mkdir()
        self.assertTrue(self.pre(old, new)[0])
        self.assertTrue(self.pre(old, new)[0])
        self.assertEqual((self.tmp / "asked").read_text(encoding="utf-8").count("x"), 1, "asked once, then kept")
        self.assertTrue(self.pre(new)[0])

    def test_a_store_python_is_used_when_there_is_no_other(self):
        apps = self.fake("WindowsApps", "python3")
        self.assertTrue(self.pre(apps)[0])
        # A placeholder there prints its note and fails: the hook does nothing and says so.
        self.fake("WindowsApps", "python3", old=True)
        denied, err = self.pre(apps)
        self.assertFalse(denied)
        self.assertIn("no Python", err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
