#!/usr/bin/env python3
"""deslop: cut AI voice from text, check the facts a rewrite keeps and adds, and gate sends on a receipt.
A moved value is flagged for a human, never blocks; docs/fact-checks.md lists what the checks read.

  deslop.py [lint] FILE...              lint, print findings, exit 1 if any (no FILE or -: stdin)
  deslop.py fix FILE...                 apply the safe fixes in place, report what is left
  deslop.py score FILE [--pass-mark N]  0 to 100; exit 0 pass, 1 fail
  deslop.py budget FILE [--target N] [--kind K] [--facts F]  the most words a rewrite of this draft may keep
  deslop.py verify BEFORE AFTER         checked facts survived the cut (and the prose shrank by the floor, if set)
  deslop.py facts REWRITE SOURCE...     each fact read in the rewrite is in a source
  deslop.py names FILE                  one thing called by two names (sets from your config)
  deslop.py check FILE                  every check; writes a receipt when all pass
  deslop.py receipt FILE                does this exact text have a receipt?
  deslop.py rules [--json]              every rule, its level and whether it fixes
  deslop.py voice                       print your voice profile (config voice_profile)
  deslop.py voice measure FILE...       the numbers a voice profile starts from, over texts you sent
  deslop.py vale OUT_DIR [--style NAME] [--learned]  export the phrase rules as a Vale style
  deslop.py learn ...                   the learn loop (deslop.py learn --help)
  deslop.py hook post|pre|stop|session  Claude Code hook bodies (hook JSON on stdin)

Lint options: --json, --fix, --max-sentence N, --max-bullet N, --disable a,b, --lines 3,7-12,
  --format md|html, --no-learned, --no-record, --store DIR, --rules FILE, --score.
Check options: --before FILE, --source FILE (repeatable), --floor N, --draft, --allow-drop TOKEN
  (repeatable), --grew "why it grew", --pass-mark N, --kind K or --cap N.
Verify options: --floor N (default 0, off; "floor" in config.json), --draft (the floor is 100 minus
  the draft target, 60 by default), --allow-drop TOKEN, --grew "why", --kind K or --cap N (fails a
  text over the cap, counted on the whole text, whatever the floor).
Budget options: --target N (percent of the words to keep; default "draft_target" in config.json, 40),
  --kind K (a kind named in config.json "caps": message, email, status, post, section) or --cap N:
  the budget is the lower of the cap and the draft target. --facts N or FILE (the fact list, one
  fact per line): the budget is never under 8 words a fact, so a cap cannot push a fact out.
  Counted on the whole text, quotes included.
Facts options: --names A,B, --allow-drop TOKEN (a number or a negation word you changed on purpose).

Exit: 0 clean or passed, 1 findings or failed, 2 usage or read error (verify: 2 did not shrink,
3 usage error).
"""
from __future__ import annotations

import difflib
import json
import os
import pathlib
import sys

if sys.version_info < (3, 10):
    sys.stderr.write("deslop: needs Python 3.10 or later; this is Python %d.%d (%s). Install a newer "
                     "Python 3 and put it first on PATH.\n" % (sys.version_info[0], sys.version_info[1], sys.executable))
    # A hook does nothing rather than fail the tool call; a command fails as a usage error.
    sys.exit(0 if sys.argv[1:2] == ["hook"] else 2)

# deslop writes only the files you pass to fix and its own store: no __pycache__ beside the scripts.
# A hook, which starts on every tool call, keeps its compiled scripts in <store>/pycache when the
# store folder exists, so later hooks skip compiling them.
sys.dont_write_bytecode = True
if sys.argv[1:2] == ["hook"]:
    _store = os.environ.get("DESLOP_HOME") or os.path.join(os.path.expanduser("~"), ".deslop")
    if os.path.isdir(_store):
        sys.pycache_prefix = os.path.join(_store, "pycache")
        sys.dont_write_bytecode = False
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import deslop_config as C  # noqa: E402
import deslop_lint as L  # noqa: E402



def _version():
    """The plugin's version, from plugin.json, so the CLI and the plugin never disagree."""
    try:
        return json.loads((HERE.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "unknown"


VERSION = _version()
CODE_EXT = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".json", ".jsonl", ".sql",
            ".yaml", ".yml", ".toml", ".sh", ".bash", ".ps1", ".css", ".scss", ".go", ".rs",
            ".java", ".c", ".h", ".cpp", ".rb", ".php", ".lock", ".xml", ".csv"}
FIX_EXT = {".md", ".markdown", ".txt", ".rst", ""}
SUBCOMMANDS = {"lint", "fix", "score", "budget", "verify", "facts", "names", "check", "receipt", "rules",
               "voice", "vale", "learn", "hook"}


def _read(path):
    """The text with LF line ends, and which of its lines ended in CRLF (kept on fix)."""
    with open(path, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    return raw.replace("\r\n", "\n"), [ln.endswith("\r") for ln in raw.split("\n")[:-1]]


def _with_line_ends(src, crlf, text):
    """text, fixed from src, with the CRLF line ends the file had: crlf says which lines of src had one."""
    new = text.split("\n")
    if not any(crlf):
        return text
    if len(new) - 1 != len(crlf):
        # A fix joined two lines: line up the lines that did not change, and give a changed one the
        # end of the last line it replaced.
        old, ends = src.split("\n"), []
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
            last = crlf[min(max(i2 - 1, 0), len(crlf) - 1)]
            ends += [crlf[i1 + k] if op == "equal" and i1 + k < len(crlf) else last for k in range(j2 - j1)]
        crlf = ends[:len(new) - 1]
    return "".join(ln + ("\r\n" if end else "\n") for ln, end in zip(new, crlf)) + new[-1]


def _read_arg(path):
    if path == "-":
        return sys.stdin.read()
    return _read(path)[0]


def parse_lines(spec):
    out = set()
    for part in filter(None, (spec or "").split(",")):
        a, _, b = part.partition("-")
        out.update(range(int(a), int(b or a) + 1))
    return out


def format_text(label, findings):
    out = []
    for f in findings:
        tag = " (fixable)" if f["fixable"] else ""
        sug = f"; try: {f['suggestion']}" if f["suggestion"] else ""
        out.append(f"{label}:{f['line']}:{f['col']}: {f['level']} {f['rule']}: {f['message']}{sug}{tag}")
    return out


def summary_line(findings, fixed=0):
    e = sum(1 for f in findings if f["level"] == "error")
    w = len(findings) - e
    fx = sum(1 for f in findings if f["fixable"])
    s = f"{len(findings)} finding(s): {e} error(s), {w} warning(s)"
    if fx:
        s += f", {fx} fixable with fix"
    if fixed:
        s = f"fixed {fixed}; " + s
    return s if findings else (f"fixed {fixed}; clean" if fixed else "clean")


def _maintain(cfg):
    """The learn loop's daily upkeep (expire, retire, archive). Never fails a run."""
    try:
        import deslop_learn as LL  # noqa: PLC0415
        LL.print_maintain(LL.maintain(cfg))
    except Exception:  # noqa: BLE001
        pass


def _notice(cfg):
    """One stderr line while a major rule waits for your retire or keep. Never fails a run."""
    try:
        import deslop_learn as LL  # noqa: PLC0415
        line = LL.notice_line(cfg)
        if line:
            print(line, file=sys.stderr)
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------- lint, fix, score

def cmd_lint(argv, mode="lint"):
    a = {"json": False, "fix": mode == "fix", "disable": set(), "opts": {}, "lines": None, "fmt": None,
         "no_learned": False, "store": None, "rules": [], "record": True, "score": mode == "score",
         "pass_mark": None}
    files, i = [], 0

    def val():
        nonlocal i
        i += 1
        if i >= len(argv):
            raise ValueError(f"{argv[i - 1]} needs a value")
        return argv[i]

    try:
        while i < len(argv):
            x = argv[i]
            if x == "--json":
                a["json"] = True
            elif x == "--fix":
                a["fix"] = True
            elif x == "--no-learned":
                a["no_learned"] = True
            elif x == "--no-record":
                a["record"] = False
            elif x == "--score":
                a["score"] = True
            elif x == "--pass-mark":
                a["pass_mark"] = int(val())
            elif x in ("--max-sentence", "--max-bullet"):
                a["opts"][x[2:].replace("-", "_")] = int(val())
            elif x == "--disable":
                a["disable"] |= {s.strip() for s in val().split(",") if s.strip()}
            elif x == "--lines":
                a["lines"] = parse_lines(val())
            elif x == "--format":
                a["fmt"] = val()
                if a["fmt"] not in ("md", "html"):
                    raise ValueError("--format must be md or html")
            elif x == "--store":
                a["store"] = val()
            elif x == "--rules":
                a["rules"].append(val())
            elif x.startswith("--"):
                raise ValueError(f"unknown option {x}")
            else:
                files.append(x)
            i += 1
    except ValueError as e:
        print(f"deslop: {e}\n\n{__doc__.split(chr(10) + chr(10))[1]}", file=sys.stderr)
        return 2

    for r in a["rules"]:
        if not os.path.isfile(os.path.expanduser(r)):
            print(f"deslop: --rules {r}: no such file", file=sys.stderr)
            return 2
    cfg = C.load(a["store"])
    cfg["rules_files"] = cfg["rules_files"] + a["rules"]
    opts = {"max_sentence": cfg["max_sentence"], "max_bullet": cfg["max_bullet"], **a["opts"]}
    pass_mark = cfg["pass_mark"] if a["pass_mark"] is None else a["pass_mark"]
    errors = list(cfg["_errors"])
    rules = L.load_rules(cfg, a["store"], learned=not a["no_learned"], errors=errors)
    for e in errors:
        print(f"deslop: {e}", file=sys.stderr)
    if a["record"]:
        _maintain(cfg)
    _notice(cfg)
    results, rc = [], 0
    files = L.expand_files(files)
    for path in files or ["-"]:
        if path == "-":
            src, label, fmt, crlf = sys.stdin.read(), "<stdin>", a["fmt"] or "md", []
            can_fix = fmt == "md"
        else:
            p = pathlib.Path(path)
            if p.suffix.lower() in CODE_EXT:
                print(f"deslop: skipping {path}: code and data are not prose", file=sys.stderr)
                rc = max(rc, 2)
                continue
            try:
                src, crlf = _read(p)
            except (OSError, UnicodeDecodeError) as e:
                print(f"deslop: cannot read {path}: {e}", file=sys.stderr)
                rc = max(rc, 2)
                continue
            label, fmt = path, a["fmt"] or L.detect_format(p)
            can_fix = fmt == "md" and p.suffix.lower() in FIX_EXT
        fixed, text, lines = {}, src, a["lines"]
        if a["fix"] and can_fix:
            text, fixed, lines = L.fix_lines(src, rules, a["disable"], lines)
            if path == "-":
                sys.stdout.write(text)
            elif text != src:
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(_with_line_ends(src, crlf, text))
        elif a["fix"]:
            if path == "-":
                sys.stdout.write(src)
            print(f"deslop: {label} is report-only (HTML or unknown type); fix the source", file=sys.stderr)
        findings = L.lint(text, fmt, rules, opts, a["disable"], lines)
        if a["record"]:
            L.record_hits(findings, a["store"])
        n = L.words(L.mask(text, fmt))
        s, passed, why = L.verdict(findings, n, pass_mark)
        results.append({"file": label, "words": n, "fixed": fixed, "score": s, "passed": passed,
                        "verdict": why, "findings": findings})
        if a["score"]:
            rc = max(rc, 0 if passed else 1)
        elif findings:
            rc = max(rc, 1)
    out = sys.stderr if (a["fix"] and "-" in (files or ["-"])) else sys.stdout
    if a["json"]:
        allf = [f for r in results for f in r["findings"]]
        print(json.dumps({"version": VERSION, "pass_mark": pass_mark, "files": results,
                          "summary": {"findings": len(allf),
                                      "errors": sum(f["level"] == "error" for f in allf),
                                      "warnings": sum(f["level"] == "warning" for f in allf),
                                      "fixable": sum(f["fixable"] for f in allf)}},
                         indent=1, ensure_ascii=False), file=out)
    else:
        for r in results:
            for row in format_text(r["file"], r["findings"]):
                print(row, file=out)
            print(f"{r['file']}: {summary_line(r['findings'], sum(r['fixed'].values()))}", file=out)
            if a["score"]:
                print(f"{r['file']}: score {r['score']}/100, {'pass' if r['passed'] else 'FAIL'} "
                      f"({r['verdict']})", file=out)
    return rc


# --------------------------------------------------------------------------- facts, names

def _opt(argv, name, many=False, default=None):
    """Pull --name VALUE (or every one, when many) out of argv in place."""
    vals = []
    while name in argv:
        i = argv.index(name)
        if i + 1 >= len(argv):
            raise ValueError(f"{name} needs a value")
        vals.append(argv[i + 1])
        del argv[i:i + 2]
    if many:
        return vals
    return vals[-1] if vals else default


def _store_cfg(argv):
    store = _opt(argv, "--store")
    cfg = C.load(store)
    for e in cfg["_errors"]:
        print(f"deslop: {e}", file=sys.stderr)
    return store, cfg


def _draft(argv):
    """Pull --draft out of argv in place: True when it was there."""
    hit = "--draft" in argv
    while "--draft" in argv:
        argv.remove("--draft")
    return hit


def _draft_floor(cfg):
    """The floor for a draft someone else wrote: 100 minus the draft target."""
    return 100.0 - float(cfg["draft_target"])


def _cap(argv, cfg):
    """Pull --kind K or --cap N out of argv in place: the word cap, or None."""
    kind, cap = _opt(argv, "--kind"), _opt(argv, "--cap")
    if kind is not None and cap is not None:
        raise ValueError("give --kind or --cap, not both")
    if cap is not None:
        try:
            n = int(cap)
        except ValueError:
            raise ValueError("--cap needs a whole number of words") from None
        if n <= 0:
            raise ValueError("--cap must be over 0")
        return n
    return C.kind_cap(cfg, kind) if kind is not None else None


def cmd_budget(argv):
    import deslop_facts as F  # noqa: PLC0415
    try:
        store, cfg = _store_cfg(argv)
        target = float(_opt(argv, "--target", default=cfg["draft_target"]))
        if not 0 < target <= 100:
            raise ValueError("--target must be over 0 and at most 100")
        cap = _cap(argv, cfg)
        facts = F.fact_count(_opt(argv, "--facts"))
        if len(argv) != 1:
            raise ValueError("give one file, or - for stdin")
        text = _read_arg(argv[0])
    except (ValueError, OSError, UnicodeDecodeError) as e:
        print(f"deslop budget: {e}\nusage: deslop.py budget FILE [--target N] [--kind K | --cap N] [--facts N|FILE]",
              file=sys.stderr)
        return 2
    n, k = F.budget(text, target)
    kk, why = F.budget_k(n, k, cap, facts)
    if kk != k:
        print(f"Input: {n} words. Write at most {kk} words ({why}; {target:g}% of {n} is {k}); cut at least {n - kk}.")
    else:
        print(f"Input: {n} words. Write at most {k} words ({target:g}% of {n}); cut at least {n - k}.")
    keep = float(cfg["draft_target"])
    if kk > n * keep / 100:
        # --draft would ask for a deeper cut than this budget, so the cap alone holds it.
        print(f"Then: deslop.py verify <before> <after> --floor 0 --cap {kk} (fails over {kk} words).")
    else:
        print(f"Then: deslop.py verify <before> <after> --draft --cap {kk} (fails over {kk} words, "
              f"and a cut that keeps over {keep:g}% of the prose).")
    return 0


PUNCT = [("em dash", "\u2014"), ("semicolon", ";"), ("exclamation", "!"), ("question", "?"), ("colon", ":"),
         ("parenthesis", "("), ("spaced hyphen", " - ")]
VOICE_OPENERS = 8
VOICE_TOP = 25


def measure(texts):
    """Numbers for a voice profile, from texts the writer sent: lines of a report. Each text is one
    sent message, email or section. Counts only; what to keep is the writer's call."""
    import re  # noqa: PLC0415
    import statistics  # noqa: PLC0415
    from collections import Counter  # noqa: PLC0415
    sents, per_text, openers, vocab = [], [], Counter(), Counter()
    common = C.common_words()
    for t in texts:
        fenced = L.fence_lines(t)
        body = "\n".join("" if i in fenced else ln for i, ln in enumerate(t.split("\n"), 1))
        body = re.sub(r"https?://\S+", " ", L.CODE_SPAN.sub(" ", body))
        per_text.append(L.words(body))
        body = re.sub(r"(?m)^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", "", body)
        # A sentence ends at . ! or ? before a capital or a quote, and at a blank line or a line end.
        for s in re.split(r"(?<=[.!?])[ \t]+(?=[\"'\u201c(]?[A-Z0-9])|\n", body):
            n = L.words(s)
            if not n:
                continue
            sents.append((s, n))
            w = re.findall(r"[A-Za-z][A-Za-z'\u2019]*", s)
            if w:
                openers[w[0].lower()] += 1
            vocab.update(x.lower() for x in re.findall(r"[A-Za-z][A-Za-z'\u2019-]{2,}", s)
                         if x.lower() not in common)

    def median(xs):
        return f"{statistics.median(xs):g}" if xs else 0

    def pct(xs, q):
        """The q-th percentile by nearest rank, in whole numbers so no float rounds a rank up."""
        return sorted(xs)[-(-q * len(xs) // 100) - 1] if xs else 0

    lens = [n for _, n in sents]
    out = [f"Texts: {len(texts)}, sentences: {len(sents)}",
           f"Words per text: median {median(per_text)}, longest {max(per_text, default=0)}",
           f"Words per sentence: median {median(lens)}, 90th percentile {pct(lens, 90)}, "
           f"longest {max(lens, default=0)}",
           "Punctuation per 100 sentences: " + ", ".join(
               f"{name} {round(100 * sum(s.count(ch) for s, _ in sents) / max(1, len(sents)))}" for name, ch in PUNCT),
           "Sentence openers: " + ", ".join(f"{w} {c}" for w, c in openers.most_common(VOICE_OPENERS)),
           "Most used words (frequent English words left out): " + ", ".join(
               f"{w} {c}" for w, c in vocab.most_common(VOICE_TOP))]
    return out


def cmd_voice(argv):
    """Print the voice profile the config names, for the /deslop skill to read before a rewrite.
    voice measure FILE... prints the numbers a profile starts from."""
    if argv[:1] == ["measure"]:
        files = argv[1:]
        if not files:
            print("usage: deslop.py voice measure FILE... (each file one text you sent; - for stdin)",
                  file=sys.stderr)
            return 2
        try:
            texts = [_read_arg(f) for f in L.expand_files(files)]
        except (OSError, UnicodeDecodeError) as e:
            print(f"deslop voice: {e}", file=sys.stderr)
            return 2
        print("\n".join(measure(texts)))
        return 0
    try:
        store, cfg = _store_cfg(argv)
    except ValueError as e:
        print(f"deslop voice: {e}\nusage: deslop.py voice [measure FILE...] [--store DIR]", file=sys.stderr)
        return 2
    path = str(cfg.get("voice_profile") or "").strip()
    if not path:
        print("No voice profile set. Build one from your own sent writing (docs/voice.md), then set "
              '"voice_profile" in config.json to its path.')
        return 1
    p = pathlib.Path(os.path.expandvars(path)).expanduser()
    try:
        print(f"Voice profile: {p}\n")
        print(p.read_text(encoding="utf-8-sig").rstrip())
    except (OSError, UnicodeDecodeError) as e:
        print(f"deslop voice: {e}", file=sys.stderr)
        return 2
    return 0


def cmd_verify(argv):
    import deslop_facts as F  # noqa: PLC0415
    try:
        store, cfg = _store_cfg(argv)
        draft = _draft(argv)
        floor = float(_opt(argv, "--floor", default=_draft_floor(cfg) if draft else cfg["floor"]))
        allow = _opt(argv, "--allow-drop", many=True)
        grew = _opt(argv, "--grew", default="")
        cap = _cap(argv, cfg)
        before, after = argv
        b, f = _read_arg(before), _read_arg(after)
    except (ValueError, OSError) as e:
        print(f"deslop verify: {e}\nusage: deslop.py verify BEFORE AFTER [--floor N] [--draft] [--allow-drop T] "
              f"[--grew WHY] [--kind K | --cap N]", file=sys.stderr)
        return 3
    ok, rc, lines = F.verify(b, f, floor, tuple(allow), grew.strip(), F.known_names(cfg["known_names"]))
    n = F.over_cap(f, cap)
    if rc == 0 and n:
        rc = 2
        lines.append(F.cap_report(n, cap))
    print("\n".join(lines))
    return rc


def cmd_facts(argv):
    import deslop_facts as F  # noqa: PLC0415
    try:
        store, cfg = _store_cfg(argv)
        extra = _opt(argv, "--names", default="")
        allow = _opt(argv, "--allow-drop", many=True)
        if len(argv) < 2:
            raise ValueError("give the rewrite and at least one source")
        text = _read_arg(argv[0])
        texts = F.read_sources(argv[1:])
    except (ValueError, OSError) as e:
        print(f"deslop facts: {e}\nusage: deslop.py facts REWRITE SOURCE... [--names A,B] [--allow-drop TOKEN]", file=sys.stderr)
        return 2
    names = F.known_names(cfg["known_names"] + extra.split(","))
    srcs = F.Sources(texts)
    moved = []
    new = F.added(text, srcs, names, tuple(allow), moved)
    print("\n".join(F.added_report(new, argv[0], len(texts), srcs, moved)
                    + F.weekday_report(F.weekday_problems(text))))
    return 1 if new else 0


def cmd_names(argv):
    import deslop_names as N  # noqa: PLC0415
    try:
        store, cfg = _store_cfg(argv)
        if len(argv) != 1:
            raise ValueError("give one file, or - for stdin")
        text = _read_arg(argv[0])
    except (ValueError, OSError) as e:
        print(f"deslop names: {e}", file=sys.stderr)
        return 2
    sets, bad = N.valid_sets(cfg["names"])
    for b in bad:
        print(f"deslop names: {b}", file=sys.stderr)
    if not sets:
        print("deslop names: no name sets in your config (key \"names\"); nothing to check", file=sys.stderr)
        return 0
    mixes = N.find_mixes(text, sets, html=L.detect_format(argv[0]) == "html")
    for line in N.report(argv[0], mixes):
        print(line)
    print(f"{argv[0]}: {len(mixes)} set(s) mixed" if mixes else f"{argv[0]}: one name per thing")
    return 1 if mixes else 0


# --------------------------------------------------------------------------- check, receipt

def cmd_check(argv):
    import deslop_gate as G  # noqa: PLC0415
    try:
        store, cfg = _store_cfg(argv)
        draft = _draft(argv)
        before = _opt(argv, "--before")
        sources = _opt(argv, "--source", many=True)
        floor = _opt(argv, "--floor", default=_draft_floor(cfg) if draft else None)
        allow = _opt(argv, "--allow-drop", many=True)
        grew = _opt(argv, "--grew", default="")
        pm = _opt(argv, "--pass-mark")
        floor = float(floor) if floor is not None else None
        pm = int(pm) if pm is not None else None
        cap = _cap(argv, cfg)
        if len(argv) != 1:
            raise ValueError("give one file, or - for stdin")
        if cfg["_errors"]:
            # A receipt says the text met your settings, and these were not all read.
            raise ValueError("your settings could not be read (above); no receipt until they are fixed")
        text = _read_arg(argv[0])
        b = _read_arg(before) if before else None
        srcs = [_read_arg(s) for s in sources]
    except (ValueError, OSError, UnicodeDecodeError) as e:
        print(f"deslop check: {e}\nusage: deslop.py check FILE [--before B] [--source S]... [--floor N] [--draft] "
              f"[--allow-drop T] [--grew WHY] [--pass-mark N] [--kind K | --cap N]", file=sys.stderr)
        return 2
    _maintain(cfg)
    _notice(cfg)
    ok, lines, _rp = G.run_check(text, cfg, label=argv[0] if argv[0] != "-" else "<stdin>", before=b,
                                 sources=srcs, floor=floor,
                                 allow_drop=allow, grew=grew.strip(),
                                 pass_mark=pm, store=store, cap=cap)
    print("\n".join(lines))
    return 0 if ok else 1


def cmd_receipt(argv):
    import deslop_gate as G  # noqa: PLC0415
    try:
        store, cfg = _store_cfg(argv)
        text = _read_arg(argv[0])
    except (IndexError, ValueError, OSError) as e:
        print(f"deslop receipt: {e}\nusage: deslop.py receipt FILE", file=sys.stderr)
        return 2
    if G.has_receipt(text, store, G.need_checks(cfg)):
        print("receipt: yes, this exact text passed check")
        return 0
    print("receipt: none for this text; run deslop.py check on it")
    return 1


# --------------------------------------------------------------------------- rules, vale, hook

def cmd_rules(argv):
    try:
        store, cfg = _store_cfg(argv)
    except ValueError as e:
        print(f"deslop rules: {e}", file=sys.stderr)
        return 2
    errors = []     # _store_cfg printed the config's own
    rules = L.load_rules(cfg, store, errors=errors)
    for e in errors:
        print(f"deslop: {e}", file=sys.stderr)
    if "--json" in argv:
        print(json.dumps([{"name": r.name, "level": r.level, "category": r.category, "weight": r.cost(),
                           "fixes": r.fixable(), "source": r.source, "message": r.message,
                           **({"error_from": r.spec["error_from"]} if r.spec.get("error_from") else {})}
                          for r in rules], indent=1))
        return 0
    for r in rules:
        when = (f" (an error from {r.spec['error_from']} hits in one text, a warning below)"
                if r.spec.get("error_from") and r.level == "error" else "")
        print(f"{r.name:24} {r.level:8} {r.category:12} w{r.cost():<3} {'fix' if r.fixable() else '   '}  "
              f"{r.message}{when}")
    on = {r.name for r in rules}
    off = [r for r in L.builtin_rules(optional=True) if not r.on_by_default() and r.name not in on]
    if off:
        strict = L.load_specs([L.PRESETS / "strict.json"])
        print("\nOff by default (turn one on with {\"name\": NAME, \"enabled\": true} in a rules file; "
              "\"presets\": [\"strict\"] in config.json turns on the ones marked strict):")
        for r in off:
            print(f"{r.name:24} {r.level:8} {r.category:12} {r.message}{' (strict)' if r.name in strict else ''}")
    if "names" not in on:
        print("\nOn once config.json has name sets (\"names\": [...], see docs/config.md):")
        print(f"{'names':24} {'warning':8} {'names':12} one thing, two names")
    return 0


def cmd_vale(argv):
    import deslop_vale as V  # noqa: PLC0415
    try:
        store, cfg = _store_cfg(argv)
        style = _opt(argv, "--style", default="Deslop")
        learned = "--learned" in argv
        argv = [x for x in argv if x != "--learned"]
        if len(argv) != 1:
            raise ValueError("give the output folder")
    except ValueError as e:
        print(f"deslop vale: {e}\nusage: deslop.py vale OUT_DIR [--style NAME] [--learned]", file=sys.stderr)
        return 2
    # Your learned phrases stay out unless you ask: a styles/ folder is often committed to a repo.
    written, skipped = V.export(argv[0], style, L.load_rules(cfg, store, learned=learned))
    print(f"vale: wrote {len(written)} rule(s) to {pathlib.Path(argv[0]) / style}")
    for name, why in skipped:
        print(f"vale: skipped {name}: {why}")
    return 0


def cmd_hook(argv):
    import deslop_gate as G  # noqa: PLC0415
    event = argv[0] if argv else ""
    try:
        cfg = C.load()
        rc, out = G.run_hook(event, sys.stdin.read(), cfg)
    except Exception as e:  # noqa: BLE001  a broken hook must never trap a session
        print(f"deslop hook {event}: {e}", file=sys.stderr)
        return 0
    if out is not None:
        print(json.dumps(out))
    return rc


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    if argv and argv[0] == "--version":
        print(VERSION)
        return 0
    cmd = argv[0] if argv and argv[0] in SUBCOMMANDS else "lint"
    rest = argv[1:] if argv and argv[0] in SUBCOMMANDS else argv
    if cmd == "learn":
        import deslop_learn as LL  # noqa: PLC0415
        return LL.main(rest)
    if "-h" in rest or "--help" in rest:
        # "deslop.py verify -h": the usage lines of that command, then where the rest is.
        lines = [ln for ln in __doc__.splitlines() if ln.strip().startswith(f"deslop.py {cmd} ")
                 or ln.strip() == f"deslop.py {cmd}" or (cmd == "lint" and ln.strip().startswith("deslop.py [lint]"))]
        head = {"fix": "Lint", "score": "Lint"}.get(cmd, cmd.capitalize()) + " options:"
        doc, opts = __doc__.splitlines(), []
        for i, ln in enumerate(doc):
            if ln.startswith(head):
                opts.append(ln)
                for more in doc[i + 1:]:
                    if not more.startswith("  "):
                        break
                    opts.append(more)
        print("\n".join(lines + opts + ["", "deslop.py --help lists every command and option."]))
        return 0
    return {"lint": cmd_lint, "fix": lambda r: cmd_lint(r, "fix"), "score": lambda r: cmd_lint(r, "score"),
            "budget": cmd_budget, "verify": cmd_verify, "facts": cmd_facts, "names": cmd_names, "check": cmd_check,
            "receipt": cmd_receipt, "rules": cmd_rules, "voice": cmd_voice, "vale": cmd_vale, "hook": cmd_hook}[cmd](rest)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr, sys.stdin):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(main())
