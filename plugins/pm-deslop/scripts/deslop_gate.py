"""Receipts and the send gate.

check     runs every check on a text (score and pass mark, names, placeholders, and with a
          before text or sources the two fact checks). When all pass it writes a receipt: a
          JSON file under <store>/receipts/ named for the sha256 of the normalised text.
          A moved value (CHECK THESE BY HAND) never blocks the receipt.
receipt   any edit changes the hash, so an edited text has no receipt until it is checked again.

The hooks (Claude Code hook JSON on stdin):
  post    after Write, Edit or MultiEdit. Lints the changed lines when lint_hook is on, and
          when the gate is on remembers files under gate_paths for the stop gate.
  pre     before a send. A tool matching send_tools, or a clipboard copy in Bash or PowerShell,
          is denied when its text holds a placeholder, or when a text of min_words or more has
          no receipt. Text matches a receipt when it is the same text after normalising
          (markdown marks, list markers, curly quotes and spacing folded; case is compared), or
          when its lines, every one of them, are an unbroken run of lines of one receipted text,
          in order.
          A clipboard copy's text is what reaches the clipboard: a prose file (extensions) it
          reads, a heredoc or here-string, a quoted or echoed string, or a variable set to one
          of these earlier in the command. A copy that passes prose through another command
          first (sed, awk, head, Select-Object, -replace) is denied: copy the checked file.
  stop    when Claude ends its turn. Blocks while a prose file (extensions) it wrote under
          gate_paths this session has no receipt. It blocks stop_blocks times in a row at most,
          then lets the turn end with a warning and stops tracking those files until they are
          written again, so a gate can never trap a session or charge every later turn.

A receipt holds hashes, none of the text: the hash of the whole normalised text and one per line,
each keyed with a random salt made once per store (<store>/salt), so a short line cannot be
guessed back from its hash. A receipt from an older version that held the text is rewritten as
hashes the first time it is read; an older receipt of unsalted hashes, or of hashes that folded
case, is not read, so that text needs check again. A check that fails removes the receipt an
earlier check wrote for the same text. Receipts older than receipt_days are removed when a new one is written.

The gate is a guard against mistakes, not a security boundary: a command that builds the text
some other way (a script's output piped to the clipboard) is not seen.

The gate is off unless the "gate" option is on. DESLOP_GATE_OFF=1 turns it off for a session.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import hashlib
import hmac
import json
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import deslop_config as C  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\[NEEDS? SPECIFIC[^\]\n]{0,200}\]?", re.I)
TOKEN = re.compile(r"""[^\s"'`|<>;(),]+""")
CODE_EXT = {".py", ".js", ".ts", ".sh", ".ps1", ".bat", ".cmd", ".exe", ".json", ".yaml", ".yml", ".toml"}
FIELD_WORDS = 2         # with a send split over fields, each field of this many words needs a receipt
RECEIPTS_SCANNED = 500
HOOK_LIST_MAX = 12


# --------------------------------------------------------------------------- normalising

# "~" is not folded: "Do ~~not~~ deploy" and "Do not deploy" are two texts.
_STRIP = re.compile(r"[*_`>#|]+")


def norm_line(s):
    s = re.sub(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+", "", s)
    s = _STRIP.sub(" ", s)
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip()


def norm_lines(text):
    return [n for n in (norm_line(x) for x in text.replace("\r\n", "\n").split("\n")) if n]


RECEIPT_VERSION = 3      # 2 folded case: "ACME" and "acme" shared a receipt
_SALTS = {}


def salt(store=None):
    """The store's random salt, made on first use. Every receipt hash is keyed with it."""
    p = C.store_dir(store) / "salt"
    key = str(p)
    if key not in _SALTS:
        try:
            v = p.read_text(encoding="ascii").strip()
        except (OSError, UnicodeDecodeError):
            v = ""
        if not re.fullmatch(r"[0-9a-f]{32,}", v):
            v = os.urandom(16).hex()
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                with open(p, "x", encoding="ascii") as fh:
                    fh.write(v + "\n")
            except FileExistsError:
                v = p.read_text(encoding="ascii").strip() or v     # another process made it first
            except OSError:
                pass
        _SALTS[key] = v
    return _SALTS[key]


def _mac(s, store):
    return hmac.new(salt(store).encode("ascii"), s.encode("utf-8"), hashlib.sha256).hexdigest()


def text_key(text, store=None):
    return _mac("\n".join(norm_lines(text)), store)


def line_key(line, store=None):
    return _mac(line, store)[:20]


def line_keys(text, store=None):
    return [line_key(n, store) for n in norm_lines(text)]


def norm_path(p):
    """Forward slashes; Git Bash /c/x read as C:/x on Windows. For matching, not for opening."""
    p = str(p).replace("\\", "/")
    m = re.match(r"^/([A-Za-z])(/.*)?$", p)
    if os.name == "nt" and m:
        p = f"{m.group(1).upper()}:{m.group(2) or '/'}"
    return p


def resolve(p, cwd=""):
    q = pathlib.Path(norm_path(os.path.expanduser(p)))
    if not q.is_absolute() and cwd:
        q = pathlib.Path(norm_path(cwd)) / q
    try:
        return q.resolve()
    except OSError:
        return q


# --------------------------------------------------------------------------- receipts

def receipt_dir(store=None):
    return C.store_dir(store) / "receipts"


def write_receipt(text, store=None, keep_days=None, **fields):
    """A receipt: the text's hash, one hash per normalised line, and which checks ran. No text."""
    d = receipt_dir(store)
    d.mkdir(parents=True, exist_ok=True)
    k = text_key(text, store)
    row = {"v": RECEIPT_VERSION, "sha256": k,
           "created": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           **{a: b for a, b in fields.items() if b not in (None, "")}, "lines": line_keys(text, store)}
    p = d / f"{k}.json"
    p.write_text(json.dumps(row, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    _index_put(store, k, row, p)
    if keep_days and _prune_due(store):
        prune_receipts(store, keep_days)
    return p


def drop_receipt(text, store=None):
    """Remove the receipt of exactly this text. True when there was one."""
    k = text_key(text, store)
    try:
        (receipt_dir(store) / f"{k}.json").unlink()
    except OSError:
        return False
    idx = _index_load(store)
    if idx is not None:
        _index_drop(idx, k)
        _index_save(store, idx)
    return True


PRUNE_STAMP = ".pruned"


def _prune_due(store=None):
    """True at most once a day: a write prunes old receipts then, not on every write, which
    globbed the whole folder each time. The stamp file holds no data, only its time."""
    stamp = receipt_dir(store) / PRUNE_STAMP
    try:
        if dt.datetime.now().timestamp() - stamp.stat().st_mtime < 86400:
            return False
    except OSError:
        pass
    try:
        stamp.touch()
    except OSError:
        pass
    return True


def prune_receipts(store=None, keep_days=30):
    """Remove receipts older than keep_days. Returns how many went."""
    cutoff = dt.datetime.now().timestamp() - float(keep_days) * 86400
    gone = []
    for f in receipt_dir(store).glob("*.json"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
                gone.append(f.stem)
        except OSError:
            continue
    if gone:
        idx = _index_load(store)
        if idx is not None:
            for k in gone:
                _index_drop(idx, k)
            _index_save(store, idx)
    return len(gone)


# --------------------------------------------------------------------------- receipt index
# <store>/receipts/index: which receipts hold each line hash, with each receipt's checks and age,
# kept in step on every write, prune and migration. A text that is a run of a checked text's lines
# then needs only the receipts holding its first line read, not up to RECEIPTS_SCANNED of them.
# It holds hashes only, as the receipts do. When it is missing, unreadable or names other files
# than the folder holds (another version wrote a receipt, or one was copied in by hand), has_receipt
# scans the folder as before and writes the index again.
INDEX_NAME = "index"


def _index_path(store=None):
    return receipt_dir(store) / INDEX_NAME


def _index_load(store=None):
    try:
        idx = json.loads(_index_path(store).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(idx, dict) or idx.get("v") != RECEIPT_VERSION or not isinstance(idx.get("r"), dict) \
            or not isinstance(idx.get("l"), dict):
        return None
    return idx


def _index_save(store, idx):
    p = _index_path(store)
    tmp = p.with_name(f"{INDEX_NAME}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(idx, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


def _index_drop(idx, k):
    old = idx["r"].pop(k, None)
    for lk in (old or {}).get("lines") or ():
        ks = idx["l"].get(lk)
        if ks and k in ks:
            ks.remove(k)
            if not ks:
                del idx["l"][lk]


def _index_add(idx, k, row, mtime):
    _index_drop(idx, k)
    lines = row.get("lines") if isinstance(row, dict) and isinstance(row.get("lines"), list) else []
    ok = isinstance(row, dict) and row.get("v") == RECEIPT_VERSION
    idx["r"][k] = {"t": mtime, "ok": ok, "checks": (row.get("checks") if ok else None), "lines": sorted(set(lines))}
    for lk in set(lines):
        idx["l"].setdefault(lk, []).append(k)


def _index_build(store=None):
    """The index of every receipt in the folder, or None while one still holds its text (the
    scan moves it to hashes first)."""
    idx = {"v": RECEIPT_VERSION, "r": {}, "l": {}}
    d = receipt_dir(store)
    if not d.is_dir():
        return idx
    for f in d.glob("*.json"):
        try:
            row = json.loads(f.read_text(encoding="utf-8"))
            mtime = f.stat().st_mtime
        except (OSError, ValueError):
            row, mtime = None, 0.0
        if isinstance(row, dict) and isinstance(row.get("text"), str):
            return None
        _index_add(idx, f.stem, row, mtime)
    return idx


# The index this process last wrote, by path, with the file's size and time then: a run of writes
# adds to it in memory instead of reading the whole index back each time. Any other change to the
# file (another process) shows in its size or time, and it is read again.
_INDEX_WRITTEN = {}


def _index_stat(path):
    try:
        s = path.stat()
        return s.st_mtime_ns, s.st_size
    except OSError:
        return None


def _index_put(store, k, row, p):
    path = _index_path(store)
    memo = _INDEX_WRITTEN.pop(str(path), None)
    idx = memo[1] if memo and memo[0] == _index_stat(path) else _index_load(store)
    if idx is None:
        idx = _index_build(store)
        if idx is None:
            return
    try:
        mtime = p.stat().st_mtime
    except OSError:
        mtime = 0.0
    _index_add(idx, k, row, mtime)
    _index_save(store, idx)
    st = _index_stat(path)
    if st is not None:
        _INDEX_WRITTEN[str(path)] = (st, idx)


def _listed(store=None):
    try:
        return {n[:-5] for n in os.listdir(receipt_dir(store)) if n.endswith(".json")}
    except OSError:
        return set()


def _receipts(store=None):
    d = receipt_dir(store)
    if not d.is_dir():
        return []
    files = sorted(d.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    return files[:RECEIPTS_SCANNED]


def _migrate(f, row, store):
    """A receipt that still holds its text, from before receipts held hashes: write it again as
    salted hashes under its new name, with its age kept, and remove the copy that held the text.
    Returns the new row."""
    text = row.pop("text")
    new = {k: v for k, v in row.items() if k not in ("sha256", "lines", "v")}
    new = {"v": RECEIPT_VERSION, "sha256": text_key(text, store), **new, "lines": line_keys(text, store)}
    f = pathlib.Path(f)
    dst = f.with_name(f"{new['sha256']}.json")
    try:
        mtime = f.stat().st_mtime
        dst.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.utime(dst, (mtime, mtime))
        if dst != f:
            f.unlink()
        idx = _index_load(store)
        if idx is not None:
            _index_drop(idx, f.stem)
            _index_add(idx, dst.stem, new, mtime)
            _index_save(store, idx)
    except OSError:
        pass
    return new


def _scrub(f, row):
    """An older receipt kept the --grew and --allow-drop words as typed: take them out, age kept."""
    row.pop("grew", None)
    row.pop("allow_drop", None)
    try:
        mtime = f.stat().st_mtime
        f.write_text(json.dumps(row, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.utime(f, (mtime, mtime))
    except OSError:
        pass


def _read_receipt(f, store=None):
    try:
        row = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(row, dict):
        return None
    if isinstance(row.get("text"), str):
        return _migrate(f, row, store)
    if row.get("v") != RECEIPT_VERSION:
        return None     # hashes from an older version, unsalted or with case folded: check the text again
    if "grew" in row or "allow_drop" in row:
        _scrub(pathlib.Path(f), row)
    return row


def _run_of(mine, theirs):
    """mine is an unbroken run of theirs, in order."""
    n = len(mine)
    return any(theirs[i:i + n] == mine for i in range(len(theirs) - n + 1))


def has_receipt(text, store=None, need=(), mark=None):
    """True when this text was checked and passed, or when its lines are an unbroken run of the
    lines of one checked text, in order: a section of a checked draft passes; a line added to it,
    a line taken out of its middle or a reordering does not. need: checks the receipt must have
    run ("facts"). mark: the score it must have reached, when the pass_mark plugin option sets one."""
    def enough(row):
        return row is not None and set(need) <= set(row.get("checks") or ["lint"]) \
            and (mark is None or row.get("score") is None or row["score"] >= mark)
    exact = receipt_dir(store) / f"{text_key(text, store)}.json"
    if exact.is_file() and enough(_read_receipt(exact, store)):
        return True
    mine = line_keys(text, store)
    if not mine:
        return False
    idx = _index_load(store)
    if idx is not None and set(idx["r"]) == _listed(store):
        # The same receipts the scan reads (the newest RECEIPTS_SCANNED), but only those that
        # hold this text's first line, newest first.
        newest = sorted(idx["r"], key=lambda k: idx["r"][k].get("t") or 0, reverse=True)[:RECEIPTS_SCANNED]
        holds = set(idx["l"].get(mine[0]) or ())
        cands = [k for k in newest if k in holds]
        d = receipt_dir(store)
        for k in cands:
            row = _read_receipt(d / f"{k}.json", store)
            if enough(row) and isinstance(row.get("lines"), list) and _run_of(mine, row["lines"]):
                return True
        return False
    found = False
    for f in _receipts(store):
        row = _read_receipt(f, store)
        if enough(row) and isinstance(row.get("lines"), list) and _run_of(mine, row["lines"]):
            found = True
            break
    if receipt_dir(store).is_dir():
        built = _index_build(store)
        if built is not None:
            _index_save(store, built)
    return found


def need_checks(cfg):
    return ("facts",) if cfg.get("require_facts") else ()


def placeholders(text):
    out = []
    for m in PLACEHOLDER_RE.finditer(text):
        if m.group(0) not in out:
            out.append(m.group(0))
    return out


# --------------------------------------------------------------------------- check

def run_check(text, cfg, label="<text>", before=None, sources=(), floor=None, allow_drop=(), grew="",
              pass_mark=None, store=None, write=True, today=None, cap=None):
    """Every check on one text. Returns (passed, report lines, receipt path or None). cap: the word
    cap for this kind of text; a text over it fails, whatever the floor."""
    import deslop_facts as F  # noqa: PLC0415
    import deslop_lint as L  # noqa: PLC0415
    store = store or cfg.get("_store")
    pass_mark = cfg["pass_mark"] if pass_mark is None else pass_mark
    out, ok = [], True
    ph = placeholders(text)
    if ph:
        ok = False
        out.append("PLACEHOLDER: a gap is still open: " + "; ".join(ph[:5]))
    errors = []
    rules = L.load_rules(cfg, store, errors=errors)
    out += [f"rules: {e}" for e in errors]
    findings = L.lint(text, L.detect_format(label), rules, cfg)
    L.record_hits(findings, store, today)
    n = L.words(L.mask(text))
    s, passed, why = L.verdict(findings, n, pass_mark)
    for f in findings[:30]:
        sug = f"; try: {f['suggestion']}" if f["suggestion"] else ""
        out.append(f"{label}:{f['line']}:{f['col']}: {f['level']} {f['rule']}: {f['message']}{sug}")
    if len(findings) > 30:
        out.append(f"... {len(findings) - 30} more")
    out.append(f"score {s}/100 ({len(findings)} finding(s), {n} words): {'pass' if passed else 'FAIL'}, {why}")
    ok = ok and passed
    known = F.known_names(cfg.get("known_names", []))
    facts_ran = before is not None or bool(sources)
    if not facts_ran:
        out.append("facts: NOT RUN: no --before and no --source, so nothing checked that a fact "
                   "survived or that none was invented.")
        if cfg.get("require_facts"):
            ok = False
            out.append("facts: require_facts is on: pass --before <draft> and/or --source <file>.")
    if before is not None:
        fl = cfg["floor"] if floor is None else floor
        vok, _rc, lines = F.verify(before, text, fl, tuple(allow_drop), grew, known)
        out += ["verify: " + x for x in lines]
        ok = ok and vok
    if before is not None or sources:
        texts = ([before] if before is not None else []) + list(sources)
        srcs = F.Sources(texts)
        moved = []
        new = F.added(text, srcs, known, tuple(allow_drop), moved)
        # A moved value is a warning for a human: it never blocks the receipt.
        out += ["facts: " + x for x in F.added_report(new, label, len(texts), srcs, moved)]
        ok = ok and not new
    if before is None:
        # verify adds this note itself; without it, the weekday check runs here. It never blocks.
        out += ["facts: " + x for x in F.weekday_report(F.weekday_problems(text))]
    n = F.over_cap(text, cap)
    if n:
        ok = False
        out.append("length: " + F.cap_report(n, cap))
    rp = None
    if ok and write:
        checks = ["lint"] + (["verify"] if before is not None else []) + \
                 (["facts"] if (before is not None or sources) else [])
        rp = write_receipt(text, store, keep_days=cfg.get("receipt_days"), path=label, score=s,
                           pass_mark=pass_mark, checks=checks)
        scope = "" if facts_ran else " (lint only: no fact check ran)"
        out.append(f"RECEIPT written for this exact text{scope} ({rp.stem[:12]}). Any edit voids it.")
    elif not ok:
        gone = write and drop_receipt(text, store)
        out.append("NO RECEIPT: fix what is listed above, then run check again."
                   + (" The receipt an earlier check wrote for this text is removed." if gone else ""))
    return ok, out, rp


# --------------------------------------------------------------------------- hook helpers

def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def _deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def _matches(path, globs):
    p = norm_path(str(path))
    return any(fnmatch.fnmatch(p, g) or fnmatch.fnmatch(p.lower(), g.lower()) for g in globs)


def _session_file(store, session_id):
    sid = re.sub(r"[^A-Za-z0-9_-]", "", str(session_id or "default"))[:80] or "default"
    return C.store_dir(store) / "sessions" / f"{sid}.json"


def _session(store, session_id):
    try:
        return json.loads(_session_file(store, session_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"paths": [], "blocks": 0}


def _save_session(store, session_id, data):
    p = _session_file(store, session_id)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def _read_text(p):
    with open(p, encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


def gate_how(cfg, ps=False):
    """How to get a receipt, with the full path to deslop.py: the person reading a deny may have
    no clone and no skill to find the script. ps: written for PowerShell."""
    mark = cfg.get("_pass_mark_option")
    mark = "" if mark is None else f" --pass-mark {mark}"      # check never sees the plugin option
    return (f"Run `{C.cli_command(ps)} check <file>{mark}` on the exact text (add `--before <draft>` after a "
            "rewrite, and `--source <file>` for each file the facts come from), fix what it lists until "
            "it writes a receipt, then send that text unchanged.")


# --------------------------------------------------------------------------- hooks

def _places(text, s):
    """The line numbers of every place s stands in text."""
    out, at, line, i = set(), 0, 1, text.find(s)
    while i >= 0:
        line += text.count("\n", at, i)
        out.update(range(line, line + s.count("\n") + 1))
        at, i = i, text.find(s, i + len(s))
    return out


def changed_lines(text, tool, tool_input, response=None):
    """Lines this write changed; a Write is every line. Claude Code hands an edit's patch to the
    hook, which names them. With no patch, every place each new_string stands: with replace_all, or
    a text that stands elsewhere too, one place is not enough."""
    news = []
    if tool == "Edit":
        news = [tool_input.get("new_string") or ""]
    elif tool == "MultiEdit":
        news = [e.get("new_string") or "" for e in tool_input.get("edits") or []]
    if not news:
        return None
    places = [_places(text, s) for s in news if s.strip()]
    if any(not p for p in places):
        return None
    found = set().union(*places)
    patch = response.get("structuredPatch") if isinstance(response, dict) else None
    out = set()
    for h in patch if isinstance(patch, list) else ():
        if not isinstance(h, dict) or not isinstance(h.get("newStart"), int) or not isinstance(h.get("lines"), list):
            return found
        n = h["newStart"]
        for ln in h["lines"]:
            if str(ln)[:1] == "+":
                out.add(n)
            n += str(ln)[:1] in "+ "
    return out & found or found


def hook_post(payload, cfg):
    """Returns the hook JSON to print, or None."""
    import deslop_lint as L  # noqa: PLC0415
    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input") or {}
    fp = ti.get("file_path") or ti.get("path") or ""
    if tool not in ("Write", "Edit", "MultiEdit") or not fp:
        return None
    path = resolve(fp, str(payload.get("cwd") or ""))
    store = cfg.get("_store")
    notes = []
    exts = {e.lower() if e.startswith(".") else "." + e.lower() for e in cfg["extensions"]}
    # Only prose files are gated: a data or code file under gate_paths never gets a receipt.
    # A folder reached through a link matches by the path the user sees and by the real one.
    seen = os.path.normpath(os.path.join(norm_path(str(payload.get("cwd") or "")), norm_path(os.path.expanduser(fp))))
    gated = (cfg["gate"] and not os.environ.get("DESLOP_GATE_OFF") and path.suffix.lower() in exts
             and (_matches(path, cfg["gate_paths"]) or _matches(seen, cfg["gate_paths"])))
    if gated:
        s = _session(store, payload.get("session_id"))
        if str(path) not in s["paths"]:
            s["paths"].append(str(path))
        _save_session(store, payload.get("session_id"), s)
    try:
        text = _read_text(path)
    except (OSError, UnicodeDecodeError):
        return None
    if cfg["lint_hook"] and path.suffix.lower() in exts:
        lines = changed_lines(text, tool, ti, payload.get("tool_response"))
        rules = L.load_rules(cfg, store)
        findings = L.lint(text, L.detect_format(path), rules, cfg, (), lines)
        L.record_hits(findings, store)
        if findings:
            rows = []
            for f in findings[:HOOK_LIST_MAX]:
                sug = f"; try: {f['suggestion']}" if f["suggestion"] else ""
                tag = " (fixable)" if f["fixable"] else ""
                rows.append(f"{path.name}:{f['line']}:{f['col']}: {f['level']} {f['rule']}: {f['message']}{sug}{tag}")
            more = len(findings) - HOOK_LIST_MAX
            notes.append(f"deslop: {len(findings)} finding(s) on the lines this write changed in {path}.\n"
                         + "\n".join(rows) + (f"\n... {more} more" if more > 0 else "")
                         + "\nFix them this turn, keeping every fact, number and name. Fixable ones: "
                           f"`{C.cli_command()} fix <file>`. If one is a false positive, leave it and say why.")
    if gated and not has_receipt(text, store, need_checks(cfg), cfg.get("_pass_mark_option")):
        notes.append(f"deslop gate: {path} is gated and has no receipt for its current text. "
                     "Before you end the turn or send it: " + gate_how(cfg))
    if not notes:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "\n\n".join(notes)}}


# What a printf format, an escape or a variable in a copied string is: no word of its own.
NO_WORD = re.compile(r"%[-+#0-9.*]*[A-Za-z]|\\[abefnrtv]|\$(?:env:)?\{?\w+\}?")


def _piece_words(text):
    """The words of one piece of a copied text. A format, a variable or a path has none."""
    n = len(text.split())
    if QUOTED_PATH.match(text.strip()) and (n <= 4 or "/" in text or "\\" in text):
        return 0
    return sum(1 for w in NO_WORD.sub(" ", text).split() if re.search(r"[^\W_]", w))


def hook_pre(payload, cfg):
    if not cfg["gate"] or os.environ.get("DESLOP_GATE_OFF"):
        return None
    tool = str(payload.get("tool_name") or "")
    ti = payload.get("tool_input") or {}
    cwd = str(payload.get("cwd") or "")
    store = cfg.get("_store")
    need, mark = need_checks(cfg), cfg.get("_pass_mark_option")
    ps = tool == "PowerShell"
    if tool in ("Bash", "PowerShell"):
        cmd = str(ti.get("command") or "")
        found = clip_texts(cmd, cwd, cfg["extensions"], cfg["min_words"], ps)
        if found is None:
            return None
        texts, blocked = found     # (label, text) pairs that leave the session
        ph = [x for _label, t in texts for x in placeholders(t)]
        if blocked and not ph:
            return _deny("deslop gate: " + blocked + " " + gate_how(cfg, ps))
        # Judged as a whole, as a send is: 'printf "%s\n" "line one" "line two" | clip'.
        texts = list({t: (label, t) for label, t in texts}.values())
        total = sum(n for n in (_piece_words(t) for _label, t in texts) if n > 1)
        missing = [label for label, t in texts
                   if (len(t.split()) >= cfg["min_words"]
                       or (total >= cfg["min_words"] and _piece_words(t) >= FIELD_WORDS))
                   and not has_receipt(t, store, need, mark)]
    else:
        try:
            send = re.compile(cfg["send_tools"])
        except re.error:
            return _deny(f"deslop gate: send_tools {cfg['send_tools']!r} is not a valid regex; fix the option.")
        if not send.search(tool):
            return None
        fields = [s for s in _strings(ti) if s.strip()]
        texts = [("the text in " + tool, s) for s in fields]
        ph = []
        # One long field needs a receipt. A send split over several fields is judged as a whole:
        # when its fields of two words or more add up to min_words, each of them needs one, so
        # "Wire money now" next to a receipted field is caught.
        total = sum(len(s.split()) for s in fields if len(s.split()) > 1)
        missing = [label for label, t in texts
                   if (len(t.split()) >= cfg["min_words"]
                       or (total >= cfg["min_words"] and len(t.split()) >= FIELD_WORDS))
                   and not has_receipt(t, store, need, mark)]
    for label, t in texts:
        ph += placeholders(t)
    if ph:
        return _deny("deslop gate: this text still holds a placeholder, a gap left where a fact is "
                     "missing: " + "; ".join(dict.fromkeys(ph))[:400] + ". Fill it from a source or "
                     "cut the line, then check and send again.")
    if missing:
        return _deny("deslop gate: no receipt for " + ", ".join(dict.fromkeys(missing))[:300] + ". " + gate_how(cfg, ps))
    return None


def hook_stop(payload, cfg):
    if not cfg["gate"] or os.environ.get("DESLOP_GATE_OFF"):
        return None
    store = cfg.get("_store")
    sid = payload.get("session_id")
    s = _session(store, sid)
    open_ = []
    for p in s.get("paths", []):
        try:
            text = _read_text(p)
        except (OSError, UnicodeDecodeError):
            continue
        if not has_receipt(text, store, need_checks(cfg), cfg.get("_pass_mark_option")):
            open_.append(p)
    if not open_:
        if s.get("blocks"):
            s["blocks"] = 0
            _save_session(store, sid, s)
        return None
    s["blocks"] = int(s.get("blocks", 0)) + 1
    _save_session(store, sid, s)
    if s["blocks"] > cfg["stop_blocks"]:
        # Let go, and stop tracking these files: blocking again on every later turn would charge
        # a model turn per block for the rest of the session. Writing one again tracks it again.
        s["blocks"] = 0
        s["paths"] = [p for p in s.get("paths", []) if p not in open_]
        s["waived"] = sorted(set(s.get("waived", [])) | set(open_))
        _save_session(store, sid, s)
        return {"systemMessage": f"deslop gate: ending the turn with {len(open_)} unchecked file(s) "
                                 f"after {cfg['stop_blocks']} blocks; not tracked again until written "
                                 "again: " + ", ".join(open_)}
    return {"decision": "block",
            "reason": "deslop gate: these files were written this session and have no receipt for "
                      "their current text: " + ", ".join(open_) + ". " + gate_how(cfg)}


# --------------------------------------------------------------------------- reading a command

class Segment:
    """One command of a command line: the pipeline between && || ; and newlines that are outside
    quotes and heredoc bodies. bare is the raw text with every quoted string and heredoc body
    blanked, so a word inside a message is never read as a command. subs: the commands of each
    "$(...)" in a double-quoted string or heredoc. start: the first command of a group this one
    ends, when the group is piped on ("(cat a; echo) | clip"). closes: the first command of a
    "( )" group this one ends, piped or not. ps: read as PowerShell."""

    def __init__(self, ps=False):
        self.raw, self.bare, self.literals, self.heredocs, self.subs = [], [], [], [], []
        self.start = self.closes = None
        self.ps = ps

    def text(self):
        return "".join(self.bare)

    def rawtext(self):
        return "".join(self.raw)


HEREDOC = re.compile(r"""<<(-?)[ \t]*(['"]?)([A-Za-z_][\w.-]*)\2""")
# A pipe, or a redirect to the clipboard device, right after a group: "(cat a; echo) | clip".
GROUP_PIPED = re.compile(r"\s{0,200}(?:\d*>&?\s*[^\s|;&<>]+[ \t]*)*(?:\|(?!\|)|>>?\s*['\"]?/dev/clipboard)")
NEXT_PIPE = re.compile(r"\s{0,200}\|(?!\|)")
PLAIN_RUN = re.compile(r'[^"\\`$]+')
SUB_DEPTH = 20           # "$(...)" inside "$(...)" is read this deep; deeper is plain text


def _dquoted(cmd, k, ps, depth, state, quoted=True):
    """Read double-quoted text from k: (index of the closing quote, its text with the shell's
    escapes undone, [the commands of each "$(...)" or `...` in it]). The text is empty when it is
    nothing but such commands. quoted False: a here-string or heredoc body, read to its end."""
    n, body, rest, subs = len(cmd), [], [], []
    esc = "`" if ps else "\\"
    while k < n:
        m = PLAIN_RUN.match(cmd, k)
        if m:
            body.append(m.group(0))
            rest.append(m.group(0))
            k = m.end()
            continue
        c, nx = cmd[k], cmd[k + 1:k + 2]
        if c == '"' and quoted:
            if not (ps and nx == '"'):
                break
            t, k = '"', k + 2
        elif c == esc and nx:
            if ps:
                t = {"n": "\n", "t": "\t", "r": ""}.get(nx, nx)
            elif nx == "\n":
                t = ""
            else:
                t = nx if nx in "\\$`" or (nx == '"' and quoted) else c + nx
            k += 2
        else:
            end = None
            if c == "$" and nx == "(" and depth < SUB_DEPTH and state["subs"]:
                segs, end = _parse(cmd, k + 2, ps, depth + 1, state)
                # One that never closes is plain text, and so is any after it: each would be read
                # to the end of the command again.
                state["subs"] = end is not None
            elif c == "`" and not ps and depth < SUB_DEPTH:
                e = cmd.find("`", k + 1)
                if e > 0:
                    segs, end = split_command(cmd[k + 1:e], ps, depth + 1), e + 1
            if end is not None:
                subs.append(segs)
                body.append(cmd[k:end])
                k = end
                continue
            t, k = c, k + 1
        body.append(t)
        rest.append(t)
    return k, "".join(body) if not subs or "".join(rest).strip() else "", subs


def split_command(cmd, ps=False, depth=0):
    """[Segment] for a Bash or PowerShell (ps) command line. Reads single and double quotes,
    PowerShell here-strings (@' ... '@), heredocs (<<EOF ... EOF, <<-'EOF') and comments, so a
    newline in a commit message or a heredoc body does not start a new command."""
    return _parse(cmd, 0, ps, depth, {"subs": True}, inner=False)[0]


def _parse(cmd, i, ps, depth, state, inner=True):
    """([Segment], index after the end). inner: cmd[i:] is the inside of "$(", read to its ")";
    the index is None when that never comes."""
    segs, cur = [], Segment(ps)
    pending = []          # heredocs opened on this line: (strip_tabs, delimiter, segment, expands)
    groups = []           # "(" and "{" still open: (the character, the segment it opened in)
    n, esc = len(cmd), "`" if ps else "\\"

    def close():
        nonlocal cur
        if cur.raw:
            segs.append(cur)
        cur = Segment(ps)

    def keep(raw, bare):
        cur.raw.append(raw)
        cur.bare.append(bare)

    def literal(body, subs):
        if body or not subs:
            cur.literals.append(body)
        cur.subs += subs

    while i < n:
        c = cmd[i]
        if ps and c == "<" and cmd.startswith("<#", i):
            e = cmd.find("#>", i + 2)
            i = n if e < 0 else e + 2
            continue
        if c == "#" and (i == 0 or (cmd[i - 1] in " \t\r\n;|&()" + ("{}" if ps else "")
                                    and cmd[i - 2:i - 1] != esc)):
            e = cmd.find("\n", i)
            i = n if e < 0 else e
            continue
        if c == esc and cmd[i + 1:i + 2] in ("'", '"', esc):
            keep(cmd[i:i + 2], "  " if cmd[i + 1] != esc else cmd[i:i + 2])
            i += 2
            continue
        if c in "'\"" or (c == "@" and cmd[i + 1:i + 2] in ("'", '"') and cmd[i + 2:i + 3] in ("\n", "\r")):
            here = c == "@"
            q = cmd[i + 1] if here else c
            j = i + (2 if here else 1)
            subs = []
            if here:
                m = re.compile(r"\r?\n" + re.escape(q) + "@").search(cmd, j)
                stop = m.start() if m else n
                body = cmd[j:stop].lstrip("\r\n")
                k = m.end() if m else n
                if q == '"':
                    _e, body, subs = _dquoted(body, 0, ps, depth, {"subs": True}, quoted=False)
            elif q == '"':
                k, body, subs = _dquoted(cmd, j, ps, depth, state)
                k = min(k + 1, n)
            else:
                k = cmd.find("'", j)
                while ps and k >= 0 and cmd[k + 1:k + 2] == "'":
                    k = cmd.find("'", k + 2)
                k = n if k < 0 else k
                body = cmd[j:k].replace("''", "'") if ps else cmd[j:k]
                k = min(k + 1, n)
            keep(cmd[i:k], " " * (k - i))
            literal(body, subs)
            i = k
            continue
        if c == "<" and cmd.startswith("<<", i) and not cmd.startswith("<<<", i):
            m = HEREDOC.match(cmd, i)
            if m:
                pending.append((m.group(1) == "-", m.group(3), cur, not m.group(2)))
                keep(m.group(0), m.group(0))
                i = m.end()
                continue
        if c in "\\`" and cmd[i + 1:i + 2] == "\n" and not pending:
            keep("  ", "  ")            # a continued line: Bash "\", PowerShell "`"
            i += 2
            continue
        if c == "\n":
            for strip_tabs, delim, seg, expands in pending:
                lines, j = [], i + 1
                while j < n:
                    e = cmd.find("\n", j)
                    e = n if e < 0 else e
                    line = cmd[j:e].rstrip("\r")
                    if (line.lstrip("\t") if strip_tabs else line) == delim:
                        j = e + 1
                        break
                    lines.append(line)
                    j = e + 1
                body, subs = "\n".join(lines), []
                if expands:
                    _e, body, subs = _dquoted(body, 0, ps, depth, {"subs": True}, quoted=False)
                if body or not subs:
                    seg.heredocs.append(body)
                seg.subs += subs
                i = j - 1
            pending = []
            i += 1
            # A pipe that ends this line, or starts the next one (PowerShell), goes on.
            last = next((x for x in reversed(cur.raw) if x.strip()), "")
            if last.rstrip().endswith("|") or (last and NEXT_PIPE.match(cmd, i)):
                keep(" ", " ")
                continue
            cur.raw.append(c)
            close()
            continue
        two = cmd[i:i + 2]
        if two in ("&&", "||"):
            close()
            i += 2
            continue
        if c == ";":
            close()
            i += 1
            continue
        if c in "({":
            groups.append((c, len(segs)))
        elif c in ")}":
            opened = "(" if c == ")" else "{"
            at = next((g for g in range(len(groups) - 1, -1, -1) if groups[g][0] == opened), None)
            if at is not None:
                start = groups[at][1]
                del groups[at:]
                if c == ")":
                    cur.closes = start if cur.closes is None else min(cur.closes, start)
                if start < len(segs) and GROUP_PIPED.match(cmd, i + 1):
                    cur.start = start if cur.start is None else min(cur.start, start)
            elif inner and c == ")":
                close()
                return segs, i + 1
        keep(c, c)
        i += 1
    close()
    return segs, None if inner else n


# What may stand before a command's own word: a group or "&", a command that runs the next one
# ("env clip", "nohup clip"), a shell keyword ("then clip"), a variable set for it
# ("LANG=C pbcopy"), or the .NET clipboard call around a PowerShell command.
LEAD = (r"\s*(?:[({!]\s*|[$@]\(\s*|&\s*|(?:env|command|nohup|time|exec|sudo|builtin|if|then|elif|else|while|until|do)\s+"
        r"|[A-Za-z_]\w*=[^\s()`]*\s+|\[(?:system\.)?windows\.forms\.clipboard\]::settext\(\s*)*")
LEADS = re.compile(r"(?i)^" + LEAD)
# The head of a PowerShell block: "if (Test-Path a.md) { ...", "} else { ...".
BLOCK_HEAD = re.compile(r"(?i)^[\s})]*(?:if|elseif|else|foreach|for|while|do|try|finally|switch)\b[^{]*(?<![^\s)])\{")
# A clipboard command as a command word: the start of a pipeline stage, in a subshell or not
# ("(clip < draft.md)"), by its path or not ("/c/Windows/System32/clip.exe"), quoted or not
# ("| 'clip'"), after a command that runs the next one ("env clip", "nohup clip", "time clip").
# "clip" or "scb" inside a commit message or as an argument is not a copy.
_CLIP = (r"['\"]?(?:[\w.:~-]*[/\\])*"
         r"(?:set-clipboard|scb|clip(?:\.exe)?|pbcopy|xclip|xsel|wl-copy)['\"]?(?![\w.-])")
CLIP_STAGE = re.compile(r"(?i)^" + LEAD + _CLIP)
# The same inside a PowerShell or brace block: "if (Test-Path a.md) { Set-Clipboard ...".
CLIP_BLOCK = re.compile(r"(?i)(?<![^\s)])\{\s*(?:&\s*)?" + _CLIP)
# xclip and xsel print the clipboard with -o: that is no copy.
CLIP_PRINTS = re.compile(r"(?i)\bx(?:clip|sel)\b(?!.*\s(?:-[bps]*in?|--input)(?=\s|$)).*\s(?:-[bps]*o|-out|--output)(?=[\s)}>]|$)")
# Output sent to the clipboard device of Cygwin and Git Bash ("cat draft.md > /dev/clipboard",
# "| tee /dev/clipboard", "cp draft.md /dev/clipboard", "dd of=/dev/clipboard"), or the .NET
# clipboard ("[Windows.Forms.Clipboard]::SetText(...)").
CLIP_DEVICE = re.compile(r"(?i)(?:>>?|\btee\b(?:\s+-\w+)*|\b(?:cp|copy|copy-item|install)\b[^|;&]*?|\bof=)"
                         r"\s*['\"]?/dev/clipboard\b|\[(?:system\.)?windows\.forms\.clipboard\]::settext")
# A command that changes the folder the next commands run in: "cd docs", "pushd docs",
# "Set-Location docs".
CHDIR = re.compile(r"(?i)^[\s({]*(?:cd|pushd|chdir|set-location|sl|push-location)(?:\s+(?:-path\s+|-literalpath\s+)?(.*?))?\s*$")
# A shell started with a command string: "powershell -c 'Get-Content d.md | Set-Clipboard'".
# With flags before it ("-ExecutionPolicy Bypass"), joined to it ("bash -lc"), or left out, which
# powershell allows.
NESTED_SHELL = re.compile(r"(?i)^" + LEAD + r"['\"]?(?:[\w.:~-]*[/\\])*"
                          r"(?:(powershell|pwsh)(?:\.exe)?['\"]?\s|(?:cmd|bash|sh|zsh)(?:\.exe)?['\"]?\s+"
                          r"(?:.*?\s)?(?:-\w*c|//?[ck])(?![\w-]))", re.S)
# Commands that pass text through unchanged on its way to the clipboard.
PASS = {"cat", "type", "gc", "get-content", "echo", "printf", "write-output", "write", "out-string",
        "more", "less", "tee", "tee-object", "print", "cp", "copy", "copy-item", "install", "dd",
        "[io.file]::readalltext", "[system.io.file]::readalltext"}
# Commands that hand on a changed text. In a "$(...)" only these and the ones above count as
# reading a file; what another command prints there is its own output.
FILTERS = {"sed", "awk", "gawk", "head", "tail", "tr", "cut", "grep", "sort", "uniq", "fold", "fmt", "tac", "rev",
           "nl", "perl", "select-object", "select-string"}
# dd that copies only a part of the file or changes it, and a string method that changes the text:
# "(Get-Content a.md -Raw).ToUpper()".
DD_CHANGES = re.compile(r"(?i)\bdd\b.*\b(?:conv|count|skip|seek|iseek|oseek|iflag|cbs)=")
METHOD = re.compile(r"(?i)\)\s*\.(?!(?:trim(?:end)?|tostring)\(\s*\))\w+\(")
ECHO = {"echo", "printf", "write-output", "write", "print"}
VAR_REF = re.compile(r"\$(?:env:)?\{?([A-Za-z_]\w*)\}?")
# "NAME=value command": the variable is set for that command only.
ENV_PREFIX = re.compile(r"^\s*(?:[A-Za-z_]\w*=[^\s()`]*\s+)+(?![A-Za-z_]\w*=)\S")
ASSIGN = re.compile(r"^\s*(?:\$(?:env:)?)?([A-Za-z_]\w*)[ \t]*=(?!=)[ \t]*")


def _stages(bare):
    """The stages of a pipeline (split on | outside quotes)."""
    return bare.split("|")


def _copies(seg):
    """The segment sends output to the clipboard: a stage whose command word is a clipboard
    command (quoted or not), or a redirect to /dev/clipboard."""
    bare, raw = seg.text(), seg.rawtext()
    if CLIP_DEVICE.search(raw):
        return True
    at = 0
    for st in _stages(bare):
        # The stage as written, quotes kept, at the same place (bare is raw with quoted text
        # blanked, so the two line up).
        if (CLIP_STAGE.match(st) or CLIP_BLOCK.search(st) or CLIP_STAGE.match(raw[at:at + len(st)])) \
                and not CLIP_PRINTS.search(st):
            return True
        at += len(st) + 1
    return False


def _command(stage):
    """A stage from its own command word on."""
    m = BLOCK_HEAD.match(stage)
    stage = stage[m.end():] if m else stage
    return stage[LEADS.match(stage).end():]


def _first_word(stage):
    m = re.match(r"\s*([^\s()]+)", _command(stage))
    return m.group(1).lower() if m else ""


def _transforms(stages):
    """A stage that changes the text on its way: anything but a pass-through reader, a variable
    or a clipboard command, and any PowerShell -replace or -split."""
    for st in stages:
        if not st.strip() or CLIP_STAGE.match(st) or CLIP_BLOCK.search(st) or NESTED_SHELL.match(st):
            continue
        w = _first_word(st)
        if re.search(r"(?i)\s-(?:replace|split|join)\b", st) or METHOD.search(st) or DD_CHANGES.search(st):
            return True
        if w and w != "}" and w not in PASS and not w.startswith("$") and not w.startswith("<"):
            return True
    return False


# A quoted path with spaces: "My Drafts/note.md", "C:/Users/me/My Drafts/note.md".
QUOTED_PATH = re.compile(r"^[^\n<>|*?\"]{1,260}\.[A-Za-z0-9]{1,9}$")
HOME_VAR = re.compile(r"(?i)^(?:~|\$\{?home\}?|\$env:(?:home|userprofile))(?=[/\\]|$)")
PWD_VAR = re.compile(r"(?i)^(?:\$\{?pwd\}?|\$pwd)(?=[/\\]|$)")


GIT_BASH_TMP = re.compile(r"^/tmp(?=/|$)")


def _expand(tok, cwd, ps=False):
    """(path, sure): tok with $HOME, ~ and $PWD expanded, and Git Bash's /tmp as the folder it
    stands for on Windows. Not sure when another variable stays in
    it, or when it is relative and the folder the command runs in is not known (cwd None)."""
    m = HOME_VAR.match(tok)
    if m:
        tok = os.path.expanduser("~") + tok[m.end():]
    m = PWD_VAR.match(tok)
    if m:
        if cwd is None:
            return tok, False
        tok = (cwd or os.getcwd()) + tok[m.end():]
    if "$" in tok or "`" in tok or "%" in tok:
        return tok, False
    tmp = os.environ.get("TEMP") or os.environ.get("TMP")
    if os.name == "nt" and not ps and tmp:
        tok = GIT_BASH_TMP.sub(lambda _m: norm_path(tmp).rstrip("/"), tok)
    if cwd is None and not pathlib.PurePath(norm_path(tok)).is_absolute() and not re.match(r"^[A-Za-z]:", tok):
        return tok, False
    return tok, True


def _chdir(seg, cwd):
    """The folder the next commands run in after seg, None when it cannot be known, or cwd when
    seg changes no folder."""
    m = CHDIR.match(seg.rawtext())
    if not m:
        if re.match(r"(?i)^\s*(?:popd|pop-location)\b", seg.rawtext()):
            return None
        return cwd
    arg = (m.group(1) or "").strip().rstrip(")").strip().strip("'\"")
    if not arg or arg == "~":
        return os.path.expanduser("~")
    arg, sure = _expand(arg, cwd, seg.ps)
    if not sure or arg == "-":
        return None
    return str(resolve(arg, cwd or ""))


# Where a command writes: "> f", ">> f", "tee f", "Out-File f", "Set-Content f", "cp a f",
# "mv a f". Found with quoted text blanked, so a ">" in a message is none; the name is then read
# from the command as written, so a quoted name counts.
WRITES = re.compile(r"(?i)>>?|\btee\b(?:\s+-\w+)*|\b(?:out-file|set-content|add-content)\b"
                    r"(?:[^|]*?\s-(?:file|literal)?path\b)?")
TARGET = re.compile(r"""\s*(?:"([^"]+)"|'([^']+)'|([^\s"'`|<>;&()]+))""")
COPY_CMD = re.compile(r"(?i)^" + LEAD + r"(?:cp|mv|copy|move|copy-item|move-item|install)(?=\s)((?:(?!\s\d?>)[^|<>])*)")
# A command that edits its files in place: "sed -i", "perl -pi -e", "deslop.py fix", "--write".
IN_PLACE = re.compile(r"(?i)^" + LEAD + r"(?:[\w.:~-]*[/\\])*(?:g?sed|perl|ruby|g?awk)\b.*?\s-(?:[pnlawrsuze0-9]*i|-in-place)"
                      r"|\bdeslop\.py\s+fix\b|\s--write\b")


def _written(seg, cwd):
    """The files seg writes, as resolved paths."""
    bare, raw, names = seg.text(), seg.rawtext(), []
    for m in WRITES.finditer(bare):
        t = TARGET.match(raw, m.end())
        if t:
            names.append(t.group(1) or t.group(2) or t.group(3))
    m = COPY_CMD.match(bare)
    if m:
        args = [a or b or c for a, b, c in TARGET.findall(raw[m.start(1):m.end(1)])]
        args = [a for a in args if not a.startswith("-")]
        if len(args) >= 2:
            names.append(args[-1])
    at = 0
    for st in _stages(bare):
        if IN_PLACE.search(st) or IN_PLACE.search(raw[at:at + len(st)].replace('"', " ").replace("'", " ")):
            names += [t for t in TOKEN.findall(st) + seg.literals if "." in t and not t.startswith("-")]
        at += len(st) + 1
    return {str(resolve(_expand(t, cwd, seg.ps)[0], cwd or "")) for t in names if "\n" not in t and "\0" not in t}


# A command that reads a file by name.
READS = r"(?i)(?:<|\b(?:cat|type|gc|get-content|xclip|less|more|cp|install)\b[^|;&<>]*?[\s'\"(]|\bif=)\s*['\"]?"


def _inputs(seg, cwd, exts, written, variables, made=False):
    """([(label, text)], transformed, why denied or "") for what one segment hands on: files it
    reads (prose extensions only), heredocs, quoted and echoed strings, and variables. made: an
    earlier command may have made a file that is not there yet."""
    bare, texts = seg.text(), []
    m = None if ENV_PREFIX.match(bare) else ASSIGN.match(bare)
    if m:
        bare = " " * m.end() + bare[m.end():]
    stages = _stages(bare)
    transformed = _transforms(stages)
    for sub in seg.subs:
        here = cwd
        for s in sub:
            w = _first_word(_stages(s.text())[0])
            if not w or w in PASS or w in FILTERS or w[0] in "$<":
                got, changed, why = _inputs(s, here, exts, written, variables, made)
                texts += got
                transformed = transformed or (changed and bool(got))
                if why:
                    return texts, transformed, why
            here = _chdir(s, here)
    for body in seg.heredocs:
        texts.append(("the heredoc copied to the clipboard", body))
    for lit in seg.literals:
        if len(lit.split()) >= 2:
            texts.append(("the text copied to the clipboard", lit))
    for st in stages:
        if _first_word(st) in ECHO:
            words = [w for w in TOKEN.findall(_command(st))[1:] if not w.startswith("-") and not w.startswith("$")]
            if len(words) >= 2:
                texts.append(("the text copied to the clipboard", " ".join(words)))
    for name in VAR_REF.findall(re.sub(r"'[^']*'", " ", seg.rawtext()) if not m else seg.rawtext()[m.end():]):
        if name in variables:
            texts += variables[name][0]
            transformed = transformed or (variables[name][1] and bool(variables[name][0]))
    # Quoted paths, spaces and all ("My Drafts/note.md"), and paths with escaped spaces
    # (My\ Drafts/note.md) are paths too.
    quoted = [q.strip() for q in seg.literals if q.strip() and (len(q.split()) == 1 or QUOTED_PATH.match(q.strip()))]
    toks = [re.sub(r"^(?:if|of)=", "", x.replace("\0", " ")) for x in TOKEN.findall(re.sub(r"\\ ", "\0", bare))]
    for tok in toks + quoted:
        if tok.startswith("-") or not re.search(r"[/\\.]", tok):
            continue
        given = tok
        tok, sure = _expand(tok, cwd, seg.ps)
        if not sure:
            if pathlib.PurePath(tok).suffix.lower() in exts:
                return texts, transformed, (f"the hook cannot tell which file {tok} is (a variable or a "
                                            "change of folder it cannot follow), so the copied text "
                                            "cannot be checked; copy the file by its full path.")
            continue
        p = resolve(tok, cwd or "")
        if str(p) in written:
            return texts, transformed, (f"this command writes {tok} and copies it in one go, so the copied "
                                        "text cannot be checked; check that file, then copy it on its own.")
        if p.suffix.lower() not in exts:
            continue
        if not p.exists():
            # Nothing before it could have made the file: the copy fails and copies nothing.
            if re.search((READS if made else r"<\s*['\"]?") + re.escape(given), seg.rawtext()):
                return texts, transformed, f"{tok} does not exist yet, so the copied text cannot be checked."
            continue
        if p.is_file():
            try:
                texts.append((str(p), _read_text(p)))
            except (OSError, UnicodeDecodeError):
                continue
    return texts, transformed, ""


def clip_texts(cmd, cwd="", extensions=(".md", ".markdown", ".txt"), min_words=20, ps=False):
    """None when the command copies nothing to the clipboard. Otherwise ([(label, text)], why it
    is denied or ""). The text is what reaches the clipboard: every prose file (extensions) a
    clipboard command reads, a heredoc or here-string, a quoted or echoed string, and a variable
    set to one of these earlier in the command. Denied: a copy of a file this command writes
    first or that does not exist yet (the hook cannot see what will be copied), and a copy that
    passes min_words or more of prose through another command (sed, awk, head, -replace) first.
    ps: a PowerShell command line."""
    exts = {e.lower() if e.startswith(".") else "." + e.lower() for e in extensions}
    return _walk(split_command(cmd, ps), cwd, exts, min_words, set(), {})


FILTERED = ("this command changes the text on its way to the clipboard (a filter such as sed, awk, head or "
            "-replace), so what is copied is not what was checked; copy the checked file directly.")


def _nested(seg):
    """(the stage that starts a shell with a command string, True when it is PowerShell, True when
    text is fed to it) or None."""
    raw, at = seg.rawtext(), 0
    for i, st in enumerate(_stages(seg.text())):
        m = NESTED_SHELL.match(raw[at:at + len(st)])
        if m:
            return st, bool(m.group(1)), i > 0 or bool(re.search(r"(?<!<)<(?!<)", st))
        at += len(st) + 1
    return None


def _walk(segs, cwd, exts, min_words, written, variables, fed=None, made=False):
    """clip_texts over the commands segs. fed: (texts, transformed) that reach them on stdin."""
    texts, copied, folders = [], False, []
    for i, seg in enumerate(segs):
        folders.append(cwd)
        inner = [(sub, None, None) for sub in seg.subs]
        shell = _nested(seg)
        if shell:
            # The command string a nested shell runs is read as a command line of its own.
            inner += [(split_command(lit, shell[1]), lit, shell[2]) for lit in seg.literals]
        for sub, lit, piped in inner:
            got = _walk(sub, cwd, exts, min_words, written, dict(variables), fed, made)
            if got is not None and lit is not None:
                seg.literals.remove(lit)        # a command, not text
                if piped:
                    outer, changed, why = _inputs(seg, cwd, exts, written, variables, made)
                    if why:
                        return outer, why
                    got = _walk(sub, cwd, exts, min_words, written, dict(variables), (outer, changed), made)
            if got is not None:
                copied = True
                texts += got[0]
                if got[1]:
                    return texts, got[1]
        if _copies(seg):
            copied = True
            got, transformed, why = _inputs(seg, cwd, exts, written, variables, made)
            if fed:
                got, transformed = fed[0] + got, transformed or fed[1]
            # "(cat a.md; echo) | clip" copies what every command of the group prints.
            for j in range(i if seg.start is None else seg.start, i):
                more, changed, w = _inputs(segs[j], folders[j], exts, written, variables, made)
                got = got + more
                why = why or w or (FILTERED if changed and any(len(t.split()) >= min_words for _l, t in more) else "")
            texts += got
            if why:
                return texts, why
            if transformed and any(len(t.split()) >= min_words for _label, t in got):
                return texts, FILTERED
        else:
            bare = seg.text()
            m = None if ENV_PREFIX.match(bare) else ASSIGN.match(bare)
            if m:
                got, transformed, _why = _inputs(seg, cwd, exts, written, variables, made)
                variables[m.group(1)] = (got, transformed)
        written |= _written(seg, cwd)
        made = made or bool(seg.rawtext().strip() and not CHDIR.match(seg.rawtext()))
        # "cd docs && cat note.md | clip" reads docs/note.md; a "( )" group's own cd ends with it.
        cwd = _chdir(seg, cwd)
        if seg.closes is not None:
            cwd = folders[seg.closes]
    return (texts, "") if copied else None


def run_hook(event, stdin, cfg):
    """(exit code, JSON to print or None). A broken payload never fails the hook."""
    try:
        payload = json.loads(stdin or "{}")
    except ValueError:
        return 0, None
    if not isinstance(payload, dict):
        return 0, None
    for e in cfg.get("_errors") or ():      # a config that does not parse turns the gate off: say so
        print(f"deslop: {e}", file=sys.stderr)
    if event == "session":
        import deslop_learn as LL  # noqa: PLC0415
        return 0, LL.hook_session(payload, cfg)
    if event == "prompt":
        import deslop_auto as A  # noqa: PLC0415
        return 0, A.hook_prompt(payload, cfg)
    if event == "stop" and cfg.get("auto"):
        # The send gate first; the automatic pass holds the turn only when the gate lets it end.
        out = hook_stop(payload, cfg)
        if out is None or out.get("decision") != "block":
            import deslop_auto as A  # noqa: PLC0415
            held = A.auto_stop(payload, cfg)
            if held is not None:
                return 0, held
        return 0, out
    fn = {"post": hook_post, "pre": hook_pre, "stop": hook_stop}.get(event)
    if fn is None:
        return 3, None
    return 0, fn(payload, cfg)
