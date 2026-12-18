"""Automatic de-slop (opt-in, the "auto" option): you never have to ask for /deslop.

Two hook events. Silent unless "auto" is on (plugin option or config.json); off by default.

  prompt  UserPromptSubmit. A prompt that asks for text someone else will read (write, draft or
          update a post, message, email, doc, PRD, status, release notes ...) gets one line of
          context: write it to a file, run the deslop skill on it, show the final text only. A
          prompt that names deslop, starts with "/", or asks for code gets nothing.
  stop    Stop. Reads this turn from the transcript. When the prompt was such an ask, or the turn
          wrote a prose file under gate_paths, and no deslop command or skill ran after it, the
          stop is held once with the reason. A second stop in the same turn (stop_hook_active)
          always passes, so it can never loop.

The prompt test reads words, not meaning: a verb of writing and a noun for a text that leaves
the chat. It errs toward silence: a code ask is skipped unless it also names a post, email or the
like. DESLOP_AUTO_OFF=1 turns it off for a session.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
from pathlib import Path

LABEL = "[deslop-auto]"

VERB = re.compile(r"\b(write|writing|draft|compose|prepare|create|make|update|rewrite|redo|reply|respond|"
                  r"answer|announce|send|turn)\b", re.I)
NOUN = re.compile(r"\b(post|posts|message|messages|msg|dm|e-?mail|emails|mail|note to|reply|response|"
                  r"announcement|status|prd|spec|section|doc|docs|document|brief|one-pager|memo|deck|slides?|"
                  r"ticket|issue text|changelog|release notes|newsletter|blurb|copy|linkedin|tweet|"
                  r"cover letter|recap|agenda|proposal|faq|description|summary|update)\b", re.I)
STRONG = re.compile(r"\b(post|message|e-?mail|dm|prd|deck|announcement|status|linkedin|newsletter|memo|"
                    r"release notes|changelog|cover letter)\b", re.I)
CODE = re.compile(r"\b(code|script|function|test|tests|regex|sql|query|json|yaml|config|class|bug|hook|"
                  r"commit|refactor|\w+\.(py|ts|js|sh|json|ya?ml|sql|toml|ps1))\b", re.I)
NAMED = re.compile(r"de-?slop|humani[sz]e", re.I)
RAN = re.compile(r"deslop(?:_\w+)?\.py")

SEND_LINE = (f"{LABEL} This ask makes text that leaves the chat. Write it to a file, then run the deslop "
             "skill on it before you show it: in the user's voice (`deslop.py voice` prints their profile "
             "when one is set), at most the draft target of the first draft's words or the cap for its kind, whichever is lower "
             "(`deslop.py budget --kind message|email|status|post|section`). "
             "Keep every fact the reader needs and cut what they already know. Reply with the final text "
             "and at most one line after it (where it is saved, or a question only the user can answer); "
             "no cut report, no check results.")


def is_send_ask(prompt):
    """An ask that makes text for someone else to read. Never one that names deslop, and a code ask
    only when it also names a post, email or the like."""
    p = prompt or ""
    if NAMED.search(p) or not VERB.search(p) or not NOUN.search(p):
        return False
    return not CODE.search(p) or bool(STRONG.search(p))


def hook_prompt(payload, cfg):
    if not cfg.get("auto") or os.environ.get("DESLOP_AUTO_OFF"):
        return None
    prompt = payload.get("prompt") or ""
    if not isinstance(prompt, str) or prompt.lstrip().startswith("/") or not is_send_ask(prompt):
        return None
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": SEND_LINE}}


def _content(entry):
    m = entry.get("message") or {}
    c = m.get("content") if isinstance(m, dict) else None
    return c if isinstance(c, list) else ([{"type": "text", "text": c}] if isinstance(c, str) else [])


def _prompt_text(entry):
    """The text of a real user prompt, or None for a tool result or a meta line."""
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isSidechain"):
        return None
    parts = _content(entry)
    if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in parts):
        return None
    return " ".join(b.get("text", "") for b in parts if isinstance(b, dict) and b.get("type") == "text")


def turn(entries):
    """(prompt, tool calls) of the last turn: the last real user prompt and the calls after it."""
    start, prompt = 0, ""
    for i, e in enumerate(entries):
        t = _prompt_text(e) if isinstance(e, dict) else None
        if t is not None:
            start, prompt = i, t
    calls = []
    for e in entries[start + 1:]:
        if not isinstance(e, dict) or e.get("type") != "assistant" or e.get("isSidechain"):
            continue
        for b in _content(e):
            if isinstance(b, dict) and b.get("type") == "tool_use":
                calls.append((b.get("name") or "", b.get("input") or {}))
    return prompt, calls


def read_jsonl(path):
    out = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except (OSError, TypeError):
        pass
    return out


def _ran(name, inp):
    """A call that ran the de-slop pass: a shell command that runs deslop.py, or the deslop skill."""
    if name in ("Bash", "PowerShell"):
        return bool(RAN.search(str(inp.get("command", ""))))
    if name in ("Skill", "SlashCommand"):
        return "deslop" in json.dumps(inp).lower()
    return False


def _held(path, cfg):
    """A prose file under gate_paths, of min_words or more."""
    p = str(path).replace("\\", "/")
    exts = tuple(e.lower() for e in cfg.get("extensions") or ())
    if not p.lower().endswith(exts) or "/.git/" in p or "/.claude/" in p:
        return False
    if not any(fnmatch.fnmatch(p, g.replace("\\", "/")) for g in cfg.get("gate_paths") or ()):
        return False
    try:
        return len(Path(path).read_text(encoding="utf-8", errors="replace").split()) >= int(cfg.get("min_words", 20))
    except OSError:
        return False


def stop_reason(entries, cfg):
    """Why this turn may not end yet, or None."""
    prompt, calls = turn(entries)
    if NAMED.search(prompt or "") or (prompt or "").lstrip().startswith("/"):
        return None  # the pass was asked for by name: the skill runs it, this hook stays out
    first, files = None, []
    for i, (name, inp) in enumerate(calls):
        path = inp.get("file_path") if name in ("Write", "Edit", "MultiEdit") else None
        if path and _held(path, cfg):
            first = i if first is None else first
            if path not in files:
                files.append(path)
    if first is None and not is_send_ask(prompt):
        return None
    after = calls[first:] if first is not None else calls
    if any(_ran(n, i) for n, i in after):
        return None
    if files:
        return (f"{LABEL} {', '.join(files)} leaves the chat and has not had the de-slop pass. Run the deslop "
                "skill on it now, then show the final text only.")
    return (f"{LABEL} This turn drafted text to send with no de-slop pass. Save the final draft to a file, run "
            "the deslop skill on it, then show the final text only.")


def auto_stop(payload, cfg):
    if not cfg.get("auto") or os.environ.get("DESLOP_AUTO_OFF") or payload.get("stop_hook_active"):
        return None
    reason = stop_reason(read_jsonl(payload.get("transcript_path") or ""), cfg)
    return {"decision": "block", "reason": reason} if reason else None
