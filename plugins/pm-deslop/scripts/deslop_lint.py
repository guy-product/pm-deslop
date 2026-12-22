"""The deslop rule engine: mask, lint, fix and score. Python 3.10+, standard library only.

Two kinds of rule, and the split is the design:
  FIXABLE  a swap that cannot change what the sentence says ("in order to" -> "to", an em dash
           between two words -> a comma or semicolon). fix() applies these and nothing else.
  FLAGS    need a fact or a decision the file does not hold (the real count behind "several",
           where to split a 45-word sentence). Reported, never applied, because a tool that
           rewrote these would be the thing that quietly deletes a number.

Phrase and pattern rules live in JSON: rules/default.json, then <store>/rules.json, then any
rules_files from the config. The structural rules (sentence and bullet length, scene openers,
runs of same-start or same-length sentences) need to know where a bullet, a heading or a
paragraph starts, so they are code; a rules file can still change their level or weight, or
switch them off.

What is never checked: fenced code, YAML front matter, inline code, link targets, URLs,
blockquote lines and the words inside double quotes. Quoted text is somebody's own words.
A rule with "scan": "raw" sees URLs and quotes too (leaked chat strings sit inside URLs).
"""
from __future__ import annotations

import bisect
import datetime as dt
import functools
import glob
import json
import math
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import deslop_config as C  # noqa: E402

PLUGIN = HERE.parent
DEFAULT_RULES = PLUGIN / "rules" / "default.json"
LEVEL_WEIGHT = {"error": 10, "warning": 3}

MASK = "\x00"
WORD = re.compile(r"[^\s\x00]+")


# --------------------------------------------------------------------------- masking
#
# Masked text has the same length as the source, newlines kept, so every offset found in it is
# an offset in the source. A masked character is NUL: not a word character and not whitespace,
# so a pattern can neither match inside masked text nor eat across it.

# A byte order mark before the first line hides neither front matter nor a fence. A backtick fence
# has no backtick after its opening run ("```x``` y" is inline code).
FENCE = re.compile(r"^\ufeff?\s*(`{3,}(?=[^`]*$)|~{3,})[ \t]*(\S?)")
FRONT = re.compile(r"\A\ufeff?---[ \t]*\n.*?\n---[ \t]*(?:\n|\Z)", re.S)
# A code span closes on a run of as many backticks as opened it, and may wrap over a line end, but
# not into the next block.
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(?:[^\n]|\n(?![ \t\x00]*(?:\n|\Z)|[ \t]*(?:[*+-][ \t]|\d+[.)][ \t]|#{1,6}[ \t]|>|\||```|~~~)))*?"
                       r"(?<!`)\1(?!`)")
# The target in "](...)", with spaces, a title or one level of brackets in it, or in <...>; and the
# target of a reference definition ("[g]: ./notes/a.md"), a footnote ("[^1]: ...") aside.
LINK_TARGET = re.compile(r"(?<=\])\((?:[ \t]*<[^<>\n]*>[^()\n]*|[^()\n]*(?:\([^()\n]*\)[^()\n]*)*)\)")
LINK_DEF = re.compile(r"(?m)^[ \t]{0,3}\[(?!\^)[^\]\n]+\]:[ \t]*(?P<target><[^<>\n]*>|\S+)"
                      r"(?=[ \t]*(?:\"[^\"\n]*\"|'[^'\n]*'|\([^()\n]*\))?[ \t]*$)")
# A sentence stop after a link is the sentence's, not the link's: leave it visible so the next
# sentence still starts where a rule expects.
URL = re.compile(r"https?://[^\s)>\]]*[^\s)>\].,;:!?]")
QUOTE_LINE = re.compile(r"(?m)^[ \t]*>.*$")
QUOTED = re.compile(r'"(?P<q>[^"\n]+)"|“(?P<c>[^“”\n]+)”')
# The same, over line ends inside one paragraph (not into the next block, as CODE_SPAN). Only fix reads
# it: one stray quote mark would hide a paragraph from lint.
_IN_PARA = r"\n(?![ \t\x00]*(?:\n|\Z)|[ \t]*(?:[*+-][ \t]|\d+[.)][ \t]|#{1,6}[ \t]|>|\||```|~~~))"
QUOTED_WRAP = re.compile(rf'"(?P<q>(?:[^"\n]|{_IN_PARA})+)"|\u201c(?P<c>(?:[^\u201c\u201d\n]|{_IN_PARA})+)\u201d')
# An unclosed comment or script runs to the end of the text, as in a browser; a tag stops at the
# next "<". Both keep a run of "<" or "<!--" linear instead of quadratic.
HTML_SCRIPT = re.compile(r"(?is)<(script|style)\b.*?(?:</\1>|\Z)|<!--.*?(?:-->|\Z)")
# Code and quoted blocks hold somebody's example or words. One with no closing tag is left visible, and a
# block never runs over another opening tag of its kind, which also takes nested ones inside out.
HTML_CODE = re.compile(r"(?is)<(code|pre)(?=[\s>])[^<>]*>(?:(?!<\1[\s>]).)*?</\1\s*>")
HTML_QUOTE = re.compile(r"(?is)<(blockquote)(?=[\s>])[^<>]*>(?:(?!<\1[\s>]).)*?</\1\s*>")
HTML_QUOTE_DEPTH = 30
HTML_DROP = re.compile(r"(?is)<(script|style)\b.*?(?:</\1>|\Z)|<!--.*?(?:-->|\Z)|<[^<>]+>|&[a-z#0-9]+;")


def _blank(s):
    return re.sub(r"[^\n]", MASK, s)


def _sub_mask(rx, text):
    return rx.sub(lambda m: _blank(m.group(0)), text)


def _mask_quoted(text, rx=QUOTED):
    def one(m):
        g = "q" if m.group("q") is not None else "c"
        s, e = m.start(g) - m.start(), m.end(g) - m.start()
        whole = m.group(0)
        return whole[:s] + _blank(whole[s:e]) + whole[e:]
    return rx.sub(one, text)


def _mask_wrapped_quotes(masked):
    """A mask() result with the words of a quotation that wraps over a line end blanked too:
    somebody's own words, which fix never edits and lint still reads."""
    return _mask_quoted(masked, QUOTED_WRAP)


def fence_lines(text):
    """1-based line numbers inside fenced code, the fence lines included."""
    mark, out = "", set()
    for n, line in enumerate(text.split("\n"), 1):
        m = FENCE.match(line)
        if mark:
            out.add(n)
            # Only a bare run of the same character, at least as long as the opening one, closes it.
            if m and not m.group(2) and m.group(1).startswith(mark):
                mark = ""
        elif m:
            out.add(n)
            mark = m.group(1)
    return out


def _mask_link_defs(text):
    def one(m):
        a, b = m.start("target") - m.start(), m.end("target") - m.start()
        return m.group(0)[:a] + _blank(m.group("target")) + m.group(0)[b:]
    return LINK_DEF.sub(one, text)


def _mask_html_blocks(text, raw):
    """Blank <code> and <pre>, and <blockquote> unless raw, innermost first."""
    text = _sub_mask(HTML_CODE, _sub_mask(HTML_SCRIPT, text))
    for _depth in range(0 if raw else HTML_QUOTE_DEPTH):
        out = _sub_mask(HTML_QUOTE, text)
        if out == text:
            break
        text = out
    return text


def fold_apostrophes(text):
    """Curly single quotes as straight ones, one character for one, so offsets hold: a rule
    written with "it's" also catches "it\u2019s" pasted from a chat window."""
    return text.replace("\u2019", "'").replace("\u2018", "'")


def masked_for(rule, text, fmt="md"):
    m = mask(text, fmt, raw=rule.raw)
    return m if rule.spec.get("fold_quotes") is False else fold_apostrophes(m)


def mask(text, fmt="md", raw=False):
    """Blank everything a rule must not see. raw=True keeps URLs, quotes and blockquotes visible."""
    if fmt == "html":
        keep = re.compile(r"&(?:mdash|#8212);")
        text = _mask_html_blocks(text, raw)
        text = HTML_DROP.sub(lambda m: m.group(0) if keep.fullmatch(m.group(0)) else _blank(m.group(0)), text)
    else:
        fm = FRONT.match(text)
        if fm:
            text = _blank(fm.group(0)) + text[fm.end():]
        fenced = fence_lines(text)
        if fenced:
            lines = text.split("\n")
            text = "\n".join(_blank(l) if i in fenced else l for i, l in enumerate(lines, 1))
    if raw:
        # Inline code is still somebody's example, not the text's own words.
        return _sub_mask(CODE_SPAN, text)
    text = _mask_link_defs(_sub_mask(CODE_SPAN, text))
    for rx in (LINK_TARGET, URL, QUOTE_LINE):
        text = _sub_mask(rx, text)
    return _mask_quoted(text)


# --------------------------------------------------------------------------- sentences, bullets

BULLET = re.compile(r"^(\s*)([*+-]|\d+[.)])[ \t]+(\S.*)$")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+\S")
ABBREV = {"e.g", "i.e", "etc", "vs", "approx", "no", "fig", "cf", "al", "inc", "ltd", "corp",
          "dr", "mr", "ms", "mrs", "jr", "sr", "st", "q1", "q2", "q3", "q4", "est", "min", "max",
          "avg", "incl", "dept", "u.s", "a.m", "p.m"}
_BOUND = re.compile(r"[.!?][\"')\]*]{0,3}\s+(?=[A-Z(\"'*“])")
_TAILWORD = re.compile(r"([A-Za-z0-9.]+)$")


def sentence_spans(s):
    """(start, end) of each sentence in s. A stop after an abbreviation, a single letter or a
    bare number is not a stop."""
    out, last = [], 0
    for m in _BOUND.finditer(s):
        # "(see the docs). Next" or "run `x`. Next" ends a sentence: no abbreviation ends in a
        # closing mark or in masked code.
        if s[m.start() - 1:m.start()] in (")", "]", '"', "'", "*", "`", MASK) and m.start():
            out.append((last, m.end()))
            last = m.end()
            continue
        # A bounded window: searching the whole prefix made long texts quadratic.
        tw = _TAILWORD.search(s[max(0, m.start() - 40):m.start() + 1])
        tail = tw.group(1).rstrip(".").lower() if tw else ""
        bare = tail.strip(".")
        # "Step 3. Then" is a list label; "down from 19. It" ends a sentence.
        if not bare or tail in ABBREV or len(bare) == 1:
            continue
        out.append((last, m.end()))
        last = m.end()
    if s[last:].strip():
        out.append((last, len(s)))
    return [(a, b) for a, b in out if s[a:b].strip()]


def split_sentences(s):
    return [s[a:b].strip() for a, b in sentence_spans(s)]


def words(s):
    return len(WORD.findall(s))


def bullet_lines(masked):
    """(line_no, body_offset_in_line, body) for each markdown bullet outside code."""
    for n, line in enumerate(masked.split("\n"), 1):
        m = BULLET.match(line)
        if m and m.group(3).strip(MASK + " \t"):
            yield n, m.start(3), m.group(3)


# --------------------------------------------------------------------------- rules

class Rule:
    """A regex rule (rx set) or a structural one (finder set). fix(m) returns the replacement
    text, or None when this match cannot be fixed safely."""

    def __init__(self, name, category, level, message, rx=None, fix=None, suggest=None,
                 finder=None, scope="any", weight=None, allow=(), raw=False, source="builtin",
                 spec=None, default_on=True):
        self.name, self.category, self.level, self.message = name, category, level, message
        self.rx, self.fix, self.suggest, self.finder, self.scope = rx, fix, suggest, finder, scope
        self.weight = weight
        self.allow = [re.compile(a, re.I) for a in allow]
        self.raw, self.source, self.spec = raw, source, spec or {}
        self.default_on = default_on

    def on_by_default(self):
        """False for an opt-in rule: a structural rule built with default_on=False, or a rules
        file entry with "enabled": false. A rules file turns one on with "enabled": true."""
        return self.default_on and self.spec.get("enabled") is not False

    def fixable(self):
        return self.fix is not None

    def cost(self):
        return self.weight if self.weight is not None else LEVEL_WEIGHT.get(self.level, 3)

    def show(self, m):
        if self.rx is not None and "show" in self.rx.groupindex and m.group("show") is not None:
            return m.group("show")
        return m.group(0)


def _norm_key(s):
    return " ".join(s.lower().split()).replace("’", "'")


def _case_like(original, rep):
    if original[:1].isupper() and rep:
        return rep[0].upper() + rep[1:]
    return rep


def phrase_rx(terms):
    alts = sorted(terms, key=len, reverse=True)
    body = "|".join(r"\s+".join(re.escape(w) for w in t.split()) for t in alts)
    return re.compile(r"(?<![\w-])(?:" + body + r")(?![\w-])", re.I)


# "have the ability to" is a full verb only when nothing before it in the sentence asks for the bare
# form: "will have the ability to" is "will be able to", never "will can".
_BARE_FORM = re.compile(r"(?i)(?<![\w-])(?:to|not|will|would|shall|should|can|cannot|could|may|might|must|do|does|did|"
                        r"let|lets|let's|make|makes|help|helps|than|\w+(?:n't|'ll|'d))(?![\w-])")
_CLAUSE_START = re.compile(r"[.!?;:](?=\s)|\n(?=[ \t]*(?:\n|[*+-][ \t]|\d+[.)][ \t]|#|\|))")


def _needs_bare_form(m):
    if m.group(0).split()[0].lower() != "have":
        return False
    before = m.string[max(0, m.start() - SENTENCE_WINDOW):m.start()]
    edge = max((x.end() for x in _CLAUSE_START.finditer(before)), default=0)
    return _BARE_FORM.search(before, edge) is not None


def _table_fix(table):
    def fix(m):
        sug = table.get(_norm_key(m.group(0)), "")
        if sug == "=can" and _needs_bare_form(m):
            return None
        return _case_like(m.group(0), sug[1:]) if sug.startswith("=") else None
    return fix


def _table_sug(table):
    def sug(m):
        s = table.get(_norm_key(m.group(0)), "")
        if s == "=can" and _needs_bare_form(m):
            return "be able to, or cannot"
        return s[1:] if s.startswith("=") else s
    return sug


# Named fixers a rules file may point at with "fixer". Each takes the match and returns the
# replacement text, or None when this match cannot be fixed safely.

_RANGE_WORDS = set(
    "jan feb mar apr may jun jul aug sep sept oct nov dec january february march april june july "
    "august september october november december mon tue tues wed thu thur thurs fri sat sun monday "
    "tuesday wednesday thursday friday saturday sunday spring summer autumn fall winter".split())
_WORD_BEFORE = re.compile(r"[\w%$\u20ac\u00a3.'-]+$")
_WORD_AFTER = re.compile(r"^[\w%$\u20ac\u00a3.'-]+")


_DIGIT = re.compile(r"\d")


def _is_range(left, right):
    """Two words a dash joins as a range: either one holds a digit ("Q3", "5%", "2019", "v2"), or
    both are month, weekday or season names ("Jan - Mar")."""
    if _DIGIT.search(left) or _DIGIT.search(right):
        return True
    a, b = left.strip(".").lower(), right.strip(".").lower()
    return a in _RANGE_WORDS and b in _RANGE_WORDS


_SUBJECT = {"i", "we", "you", "they", "he", "she", "it", "there"}
_AUX = {"is", "are", "was", "were", "will", "would", "can", "could", "should", "has", "have", "had",
        "do", "does", "did", "may", "might", "must", "isn't", "aren't", "wasn't", "won't", "can't",
        "don't", "doesn't", "didn't"}
_NOUN_LEAD = {"the", "a", "an", "this", "these", "those", "that", "our", "your", "their", "its", "his",
              "her", "my", "some", "many", "most", "all", "each", "every", "no", "two", "three", "four",
              "five", "six", "seven", "eight", "nine", "ten"}
# What can open a phrase that leans on the clause before it. Anything else after a lone dash may be a
# sentence of its own ("customers noticed").
_JOINS = {"and", "but", "or", "nor", "yet", "so"}
_PHRASE_LEAD = {"with", "without", "in", "on", "at", "by", "for", "from", "to", "of", "as", "than", "like", "such",
                "including", "especially", "even", "only", "just", "not", "perhaps", "maybe", "mostly", "mainly",
                "which", "who", "whom", "whose", "where", "when", "while", "because", "since", "though",
                "although", "if", "unless", "until", "after", "before", "during", "about", "over", "under",
                "plus", "thanks", "due", "per", "via"}
_RELATIVE = {"that", "which", "who", "whom", "whose", "where", "when"}
_SENT_EDGE = re.compile(r"[.!?\n]")
EM_DASHES = re.compile("\u2014|&mdash;|&#8212;")
SENTENCE_WINDOW = 400


def _dash_clause(right):
    """What follows a lone dash: "clause" when it reads as a sentence of its own ("we truly
    understand", "the team is out"), "unsure" when it may be one ("two columns come back",
    "Acme signed", "customers noticed"), else "phrase" ("but it works", "maybe")."""
    ws = re.findall(r"[A-Za-z][A-Za-z'’]*|\d[\d,.]*", right)[:4]
    if not ws:
        return "phrase"
    low = [w.lower().replace("’", "'") for w in ws]
    # "we're", "there's", "it'll" and "that's" hold their subject and their verb.
    head, _, tail = low[0].partition("'")
    if head in _SUBJECT or low[0] == "let's" or (tail and head in ("that", "here")):
        return "clause"
    for k in (1, 2):
        if len(low) > k and low[k] in _AUX and not (set(low[:k]) & _RELATIVE):
            return "clause"
    if low[0] in _NOUN_LEAD or ws[0][0].isdigit() or (ws[0][0].isupper() and ws[0] != "I"):
        return "unsure"
    if low[0] in _JOINS or len(low) == 1:
        return "phrase"
    if low[0] not in _PHRASE_LEAD:
        return "unsure"
    # "if it breaks, we roll back": the main clause comes after the comma.
    return "unsure" if any(_dash_clause(p) == "clause" for p in re.split(r",\s", right)[1:]) else "phrase"


_BLOCK_START = re.compile(r"[ \t\x00]*(?:\n|\Z)|[ \t]*(?:[*+-][ \t]|\d+[.)][ \t]|#|>|\|)")


def _dash_words(s, a, b):
    """The word on each side of the dash at a:b, "" for none."""
    lw = _WORD_BEFORE.search(s[max(0, a - 40):a])
    rw = _WORD_AFTER.search(s[b:b + 40])
    return lw.group(0) if lw else "", rw.group(0) if rw else ""


def _dash_partner(s, a, b, step):
    """(start, end) of the next dash of the same sentence on one side of the dash at a:b, or None. A dash
    inside a range ("9 - 17") is no partner. A line end inside a paragraph does not end the sentence."""
    lo, hi = max(0, a - SENTENCE_WINDOW), min(len(s), b + SENTENCE_WINDOW)
    while True:
        if step > 0:
            m = EM_DASHES.search(s, b, hi)
            span = m.span() if m else None
        else:
            at, d = max((s.rfind(d, lo, a), d) for d in ("\u2014", "&mdash;", "&#8212;"))
            span = (at, at + len(d)) if at >= 0 else None
        if span is None:
            return None
        gap_a, gap_b = (b, span[0]) if step > 0 else (span[1], a)
        for x in _SENT_EDGE.finditer(s, gap_a, gap_b):
            if x.group(0) != "\n" and s[x.end():x.end() + 1].isalnum():
                continue        # the stop in "v2.1" or "config.json"
            if x.group(0) != "\n" or _BLOCK_START.match(s, x.end()):
                return None
        a, b = span
        while a > 0 and s[a - 1] in " \t":
            a -= 1
        while b < len(s) and s[b] in " \t":
            b += 1
        left, right = _dash_words(s, a, b)
        both = (_DIGIT.search(left) and _DIGIT.search(right)) or not (_DIGIT.search(left) or _DIGIT.search(right))
        if not (left and right and both and _is_range(left, right)):
            return a, b


def _dash_text(s, a, b, paired):
    """What the dash at s[a:b] becomes, read without its partner's fate, or None."""
    left, right = _dash_words(s, a, b)
    if left and right and _is_range(left, right):
        return None
    if not (re.match(r"[\w)\]\"'%]", s[a - 1:a] if a else "") and re.match(r"[\w(\[\"']", s[b:b + 1])):
        return None
    if paired:
        return ", "
    # The sentence after the dash, read within a bounded window: scanning to the end of the text for
    # every dash was quadratic on a long run of dashes.
    edge = _SENT_EDGE.search(s, b, min(len(s), b + SENTENCE_WINDOW))
    kind = _dash_clause(s[b:edge.start() if edge else b + SENTENCE_WINDOW])
    return {"phrase": ", ", "clause": "; "}.get(kind)


DASH_CHAIN = 3


@functools.lru_cache(maxsize=1024)
def _dash_reading(s, a, b):
    """(what the dash at a:b becomes on its own, the dash before it, the dash after it). A partner on the
    same line makes it an aside; one on the next line does not, since plain text may break there."""
    if _dash_text(s, a, b, True) is None:
        return None, None, None
    left, right = _dash_partner(s, a, b, -1), _dash_partner(s, a, b, 1)
    paired = (left and "\n" not in s[left[1]:a]) or (right and "\n" not in s[b:right[0]])
    return _dash_text(s, a, b, paired), left, right


def _fix_em_dash(m):
    """A dash between two words becomes what keeps the sentence whole. Two dashes around an aside
    in one sentence become commas, both or neither. A lone dash before a clause that stands on its own
    ("the delay - we understand") becomes a semicolon, since a comma there would splice two sentences;
    before a phrase ("old - but it works") it becomes a comma; when it cannot tell ("partial - two
    columns come back"), it is left to you. A dash at a line edge or beside a symbol is left to
    you. An en dash, or a dash between two words that make a range ("9 - 17", "Q3 - Q4", "5% -
    10%", "Jan - Mar"), is left to you too: a comma would turn the range into a list."""
    s, a, b = m.string, m.start(), m.end()
    if "\u2013" in m.group(0):
        return None
    rep, *near = _dash_reading(s, a, b)
    # A pair with one dash changed is a broken aside, so a dash that stays holds the ones beside it.
    for side, p in enumerate(near):
        for _step in range(DASH_CHAIN if rep else 0):
            if p is None:
                break
            other = _dash_reading(s, *p)
            if other[0] is None:
                return None
            p = other[1 + side]
    return rep


def _fix_curly(m):
    return "'" if m.group(0) in "‘’" else '"'


DROP_EXTRA_WORDS = 2


def sentence_is_only_phrase(m):
    """The matched sentence holds nothing beyond the phrase the rule names (its "show" group): at
    most two more words, no digit and no capitalised word. "Hope this helps you ship by Friday" is
    a sentence with a point; "I hope this helps!" is only a sign-off."""
    s = m.group(0)
    if "show" not in m.re.groupindex or m.group("show") is None:
        return True
    rest = s[:m.start("show") - m.start()] + " " + s[m.end("show") - m.start():]
    extra = re.findall(r"[^\s.,;:!?]+", rest)
    return not (len(extra) > DROP_EXTRA_WORDS or any(re.search(r"\d", w) for w in extra)
                or any(w[:1].isupper() and w != "I" for w in extra))


def _fix_drop_sentence(m):
    """Delete a whole sentence and keep one space between its neighbours, only when the sentence
    is nothing but the sign-off (sentence_is_only_phrase). "Let me know if you can approve the 3
    EU regions" is a request, not a sign-off, and stays."""
    s = m.group(0)
    if not sentence_is_only_phrase(m):
        return None
    lead = s[:len(s) - len(s.lstrip())]
    trail = s[len(s.rstrip()):]
    nxt = m.string[m.end():m.end() + 1]
    return " " if lead and trail and nxt not in ("", "\n") else ""


_FACT_TOKEN = re.compile(r"\d+(?:[.,:/-]\d+)*|\b[A-Za-z]*[A-Z][A-Za-z]*\b")


def fact_tokens(span):
    """Numbers and capitalised words in a span, minus the span's first word (capitalised for its
    place in the sentence) and "I". A safe fix never loses one of these."""
    out = set()
    for m in _FACT_TOKEN.finditer(span):
        w = m.group(0)
        if w == "I":
            continue
        if w[0].isdigit() or any(c.isupper() for c in w[1:]) or span[:m.start()].strip():
            out.add(w)
    return out


# Tool names their owners write in lower case, also at the start of a sentence.
_LOWER_NAMES = set("npm npx pnpm nvm pip pipx curl wget grep awk sed ssh scp rsync kubectl psql mysql sqlite nginx "
                   "systemd cron jq tmux ffmpeg pytest eslint webpack esbuild".split())
_NEXT_WORD = re.compile(r"[\w./+-]*\w")


def _sentence_case(m):
    """The first letter of the word that now opens the sentence, upper case unless the word is a name
    or an identifier written lower case first ("iOS", "eBay", "npm", "config.json")."""
    word = _NEXT_WORD.match(m.string, m.start("next")).group(0)
    if word in _LOWER_NAMES or re.search(r"[A-Z0-9_/]|\.\w", word[1:]):
        return m.group("next")
    return m.group("next").upper()


def _fix_drop_lead_in(m):
    """'It is worth noting that the x' -> 'The x'; mid-sentence, keep the case. A lead-in with no
    "that" ("It is important to understand how ...") may take a noun phrase, so it is not cut."""
    if not re.search(r"(?i)\bthat\s*$", m.group(0)[:m.start("next") - m.start()]):
        return None
    return _sentence_case(m) if m.group(0)[:1].isupper() else m.group("next")


SIGNPOST_FIXABLE = {"additionally", "furthermore", "moreover"}


def _fix_signpost(m):
    if m.group("show").lower() not in SIGNPOST_FIXABLE:
        return None
    return m.group("lead") + _sentence_case(m)


_INTERJECTION = re.compile(r"(?i)^([ \t]*)(?:certainly|sure|absolutely|of course|great question|good question)"
                          r"![ \t]*$")


def _fix_drop_interjection(m):
    """'Certainly! The export runs nightly.' -> 'The export runs nightly.' Only a lone chatbot
    interjection with its "!" at the start of a line or a sentence goes; the sentence after it
    stays. A match with more in it ("Sure! Here's") is left to you."""
    hit = _INTERJECTION.match(m.group(0))
    if not hit:
        return None
    before = m.string[:m.start()]
    if before and not before.endswith("\n") and not re.search(r"[.!?][ \t]+$|[.!?]$", before):
        return None
    return hit.group(1)


FIXERS = {"em-dash": _fix_em_dash, "curly-quote": _fix_curly, "drop-sentence": _fix_drop_sentence,
          "drop-lead-in": _fix_drop_lead_in, "signpost": _fix_signpost, "drop-interjection": _fix_drop_interjection}
FLAG_BITS = {"i": re.I, "m": re.M, "s": re.S, "x": re.X}


def _allowed(patterns):
    """(the allow patterns that compile, [what is wrong with each other one])."""
    ok, bad = [], []
    for p in patterns or ():
        try:
            re.compile(p, re.I)
            ok.append(p)
        except (re.error, TypeError) as e:
            bad.append(f"{p!r} does not compile: {e}")
    return ok, bad


def rule_from_spec(spec, source="builtin"):
    """A Rule from one JSON entry. Raises ValueError with the reason when the entry is broken."""
    name = spec.get("name")
    if not name or not isinstance(name, str):
        raise ValueError("rule has no name")
    level = spec.get("level", "warning")
    if level not in ("error", "warning"):
        raise ValueError(f"{name}: level must be error or warning")
    fix = sug = None
    if "terms" in spec:
        if not isinstance(spec["terms"], dict):
            raise ValueError(f"{name}: terms must be an object of phrase: suggestion")
        terms = {_norm_key(k): str(v) for k, v in spec["terms"].items() if v is not None}
        if not terms:
            raise ValueError(f"{name}: terms is empty")
        rx = phrase_rx(terms)
        fix, sug = _table_fix(terms), _table_sug(terms)
        if not any(v.startswith("=") for v in terms.values()):
            fix = None
        spec = dict(spec, terms=terms)
    elif "pattern" in spec:
        flags = 0
        for ch in spec.get("flags", ""):
            flags |= FLAG_BITS.get(ch, 0)
        try:
            rx = re.compile(spec["pattern"], flags)
        except re.error as e:
            raise ValueError(f"{name}: pattern does not compile: {e}") from e
        if spec.get("fixer"):
            if spec["fixer"] not in FIXERS:
                raise ValueError(f"{name}: unknown fixer {spec['fixer']!r}")
            fix = FIXERS[spec["fixer"]]
        elif spec.get("replace") is not None:
            rep = str(spec["replace"])
            fix = lambda m, rep=rep: _case_like(m.group(0), rep)  # noqa: E731
        text = spec.get("suggest", "")
        sug = lambda m, text=text: text  # noqa: E731
    else:
        raise ValueError(f"{name}: needs terms or pattern")
    allow, bad = _allowed(spec.get("allow", ()))
    if bad:
        raise ValueError(f"{name}: allow {bad[0]}")
    return Rule(name, spec.get("category", "custom"), level, spec.get("message", name), rx, fix, sug,
                weight=spec.get("weight"), allow=allow, raw=spec.get("scan") == "raw",
                source=source, spec=spec)


# --------------------------------------------------------------------------- structural rules

SCENE = re.compile(
    # "In today's meeting" and "As teams move to v2" are ordinary sentences: the phrase needs the
    # world, the landscape or a trend verb before it reads as a scene.
    # "In today's market the price of copper rose" and "In the age of the old system" report a
    # fact: a market, economy or climate is a scene only with a hype word before it ("fast-moving
    # market"), and an era only when "the" does not pin it down.
    r"(?i)\b(?:in today'?s (?:[a-z-]+ ){0,3}(?:world|landscape|age|era|environment)\b|in an era\b|"
    r"in today'?s (?:fast-moving|fast-paced|ever-changing|ever-evolving|rapidly (?:changing|evolving)|"
    r"competitive|crowded|digital|modern|hyper-?connected) (?:[a-z-]+ )?(?:market(?:place)?|economy|"
    r"climate|society|business)\b|in the (?:era|age) of (?!the\b)|in a world (?:where|of)|"
    r"as (?:organi[sz]ations|companies|businesses|teams|the industry|the world) (?:increasingly|"
    r"rapidly|continue to|race to|embrace)|with the (?:rise|growth|explosion|"
    r"proliferation|advent|emergence) of|more and more (?:people|companies|organi[sz]ations|teams)|"
    r"it'?s no secret that|the (?:rapid|explosive|accelerating|relentless) (?:rise|growth|adoption|"
    r"pace)|in the (?:ever-evolving|ever-changing|fast-paced|digital) (?:world|landscape|age))")
EMOJI_LEAD = re.compile(r"^\s*(?:[*+-]\s+)?[☀-➿\U0001f300-\U0001faff]")
BOLD_LEAD = re.compile(r"^\s*(?:[*+-]\s+|\d+[.)]\s+)?\*\*[^*\n]{1,60}?\*\*")
BOLD_LEAD_MIN = 3
# A bullet sentence of this many words or more is a full sentence: "ETAs land within 7 minutes."
# is one, "Import: hourly." is a label.
SUBSTANTIVE = 5
_BOLD_LABEL = re.compile(r"^\s*\*\*[^*\n]{1,60}?\*\*[:.]?\s*")
SAME_START_RUN = 3
EVEN_LENGTH_MIN_SENTENCES = 5
EVEN_LENGTH_MIN_MEAN = 6
EVEN_LENGTH_CV = 0.25
_FIRST_WORD = re.compile(r"^[\"'(*_\[]*([A-Za-z][A-Za-z'-]*)")


def prose_blocks(masked):
    """[(first_line, [lines])] of plain paragraphs: no headings, table rows, or list items and
    their continuation lines (long-bullet owns those)."""
    blocks, cur, in_list = [], None, False
    for i, line in enumerate(masked.split("\n"), 1):
        if not line.strip(MASK + " \t"):
            cur, in_list = None, False
            continue
        if HEADING.match(line) or line.lstrip().startswith("|"):
            cur = None
            continue
        if BULLET.match(line):
            cur, in_list = None, True
            continue
        if in_list:
            continue
        if cur is None:
            cur = (i, [])
            blocks.append(cur)
        cur[1].append(line)
    return blocks


def find_long_sentences(text, masked, opts):
    limit = opts.get("max_sentence", C.DEFAULTS["max_sentence"])
    starts = _line_starts(masked)
    for first, lines in prose_blocks(masked):
        para = "\n".join(lines)
        base = starts[first - 1]
        for a, b in sentence_spans(para):
            n = words(para[a:b])
            if n > limit:
                lead = len(para[a:b]) - len(para[a:b].lstrip())
                ln, col = _pos(starts, base + a + lead)
                yield ln, col, f"{n} words, limit {limit}; split it"


def find_long_bullets(text, masked, opts):
    limit = opts.get("max_bullet", C.DEFAULTS["max_bullet"])
    for n, col, body in bullet_lines(masked):
        w = words(body)
        if w > limit:
            yield n, col + 1, f"{w} words, limit {limit}; split or cut"


def find_compound_bullets(text, masked, opts):
    for n, col, body in bullet_lines(masked):
        m = re.search(r",\s+(and|so|which|because)\b", body)
        if m:
            yield n, col + m.start() + 1, f"two ideas joined with '{m.group(1)}'; make two bullets"


def find_multi_sentence_bullets(text, masked, opts):
    for n, col, body in bullet_lines(masked):
        # A bold label ("**ETAs:**") is no sentence and no part of the first one.
        big = [s for s in split_sentences(_BOLD_LABEL.sub("", body)) if words(s) >= SUBSTANTIVE]
        if len(big) >= 2:
            yield n, col + 1, f"{len(big)} full sentences in one bullet; split it"


def find_scene_openers(text, masked, opts):
    """A paragraph that opens on the state of the world. The phrase has to open the paragraph,
    or the rule would fire on ordinary sentences that mention the era. Its findings carry the
    phrase, so allow can clear one."""
    prev_blank = True
    for n, line in enumerate(masked.split("\n"), 1):
        s = line.strip(MASK + " \t")
        if not s:
            prev_blank = True
            continue
        if prev_blank or HEADING.match(line):
            body = re.sub(r"^\s*(?:#{1,6}\s+|[*+-]\s+|\d+[.)]\s+)?", "", line)
            off = len(line) - len(body)
            m = SCENE.search(body[:120])
            if m and m.start() <= 20:
                yield n, off + m.start() + 1, "opens on the state of the world; start with the point", m.group(0)
        prev_blank = False


def find_bold_lead_ins(text, masked, opts):
    mlines = masked.split("\n")
    hits = [n for n, line in enumerate(text.split("\n"), 1)
            if BOLD_LEAD.match(line) and BOLD_LEAD.match(mlines[n - 1])]
    if len(hits) >= BOLD_LEAD_MIN:
        yield hits[BOLD_LEAD_MIN - 1], 1, (f"{len(hits)} lines open with a **bold label**; "
                                           "a template is doing the thinking")


def find_emoji_bullets(text, masked, opts):
    for n, line in enumerate(masked.split("\n"), 1):
        if EMOJI_LEAD.match(line):
            yield n, 1, "line opens with an emoji marker"


def find_spaced_hyphen(text, masked, opts):
    for n, line in enumerate(masked.split("\n"), 1):
        if HEADING.match(line) or line.lstrip().startswith("|"):
            continue
        # (?<![a-z]) anchors each try at the start of a word: unanchored, a long word made this
        # quadratic.
        m = re.search(r"(?<![a-z])[a-z]{2,} +- +[a-z]{2,}", line)
        if m:
            yield n, m.start() + 1, "spaced hyphen standing in for a dash; use a comma or a full stop"


def _first_word(sentence):
    m = _FIRST_WORD.match(sentence.strip(MASK + " \t"))
    return m.group(1).lower() if m else ""


def find_same_start(text, masked, opts):
    """Three or more sentences in a row that open on the same word. The finding points at the
    first sentence of the run, not at the paragraph."""
    for first, lines in prose_blocks(masked):
        joined = " ".join(lines)
        spans = sentence_spans(joined)
        sents = [joined[a:b].strip() for a, b in spans]
        i = 0
        while i < len(sents):
            w = _first_word(sents[i])
            j = i + 1
            while w and j < len(sents) and _first_word(sents[j]) == w:
                j += 1
            if w and j - i >= SAME_START_RUN:
                a, b = spans[i]
                off = a + len(joined[a:b]) - len(joined[a:b].lstrip())
                n = 0
                while n + 1 < len(lines) and off > len(lines[n]):
                    off -= len(lines[n]) + 1
                    n += 1
                yield first + n, off + 1, f'{j - i} sentences in a row start with "{w}"; vary or merge them'
            i = max(j, i + 1)


def find_even_length(text, masked, opts):
    """Five or more sentences in one paragraph, all about the same length: a metronome."""
    for first, lines in prose_blocks(masked):
        sents = split_sentences(" ".join(lines))
        if len(sents) < EVEN_LENGTH_MIN_SENTENCES:
            continue
        counts = [words(s) for s in sents]
        mean = sum(counts) / len(counts)
        if mean < EVEN_LENGTH_MIN_MEAN:
            continue
        sd = math.sqrt(sum((c - mean) ** 2 for c in counts) / len(counts))
        if sd / mean < EVEN_LENGTH_CV:
            yield first, 1, (f"{len(sents)} sentences all {min(counts)} to {max(counts)} words long; "
                             "vary the rhythm")


# The stock reply comment (Tejas Kumar, "Please Stop the Slop", 2026): praise for one detail, a
# round number, "one thing I'm missing", then a neat closing question. Each part alone is ordinary;
# three of the four in one short reply is the template. Long texts are skipped: there the parts
# are far apart and mean nothing together.
COMMENT_MAX_WORDS = 150
COMMENT_MIN_SIGNALS = 3
_PRAISE = re.compile(
    r"(?i)^\W*(?:(?:really |absolutely |totally |just )?(?:love|loved|like|liked|enjoyed|appreciate|"
    r"appreciated)\b (?:how|the|this|that|your|seeing)\b|"
    r"(?:what a |such a |a |this is a |this is (?:such|so) a? ?)?(?:great|fantastic|excellent|brilliant|"
    r"amazing|insightful|interesting|fascinating|spot[- ]on|solid|smart|sharp|thoughtful|powerful)\b"
    r"[^.!?\n]{0,40}?\b(?:post|point|take|piece|read|breakdown|framing|write-?up|thread|share|"
    r"article|insight|perspective|reminder|summary)s?\b|"
    r"this is (?:so |such )?(?:spot[- ]on|exactly (?:it|right)|gold|so true|so good)|"
    r"(?:the|your) (?:part|bit|point|line|section) (?:about|on|where)\b[^.!?\n]{0,60}?"
    r"\b(?:really|hit|stood out|resonat|nailed|landed))")
_STAT = re.compile(r"(?i)\b\d{1,3}(?:\.\d+)?\s?(?:%|percent\b)|\b\d{1,3}(?:\.\d+)?x\b|"
                   r"\b\d+ (?:out of|in) \d+\b")
_MISSING = re.compile(
    r"(?i)\b(?:one thing (?:i'?m|i am|i'?d|i would|that'?s|i think|i feel|i keep)\b[^.!?\n]{0,30}?"
    r"(?:missing|add|push(?:ing)? back|wonder|question)|the missing piece|what'?s missing|"
    r"the (?:only|one) (?:thing|piece) i'?d add|i'?d (?:add|push back on) one thing)")
_CLOSING_Q = re.compile(r"(?i)^\W*(?:curious (?:how|what|whether|if|to)|would love to (?:hear|know)|"
                        r"keen to hear|wondering (?:how|what|whether|if)|what'?s your take)\b")


def find_comment_template(text, masked, opts):
    """A short reply built from the stock comment parts. Swap test: would it read just as well
    under someone else's post?"""
    body = masked.strip(MASK + " \t\n")
    if not body or words(body) > COMMENT_MAX_WORDS:
        return
    sents = [s.strip() for s in split_sentences(" ".join(body.split())) if s.strip(MASK + " ")]
    if not sents:
        return
    found = []
    if _PRAISE.search(sents[0]):
        found.append("praise for one detail")
    if _STAT.search(body):
        found.append("a round number")
    if _MISSING.search(body):
        found.append('"one thing I\'m missing"')
    if sents[-1].rstrip(MASK + " \"')").endswith("?") or _CLOSING_Q.search(sents[-1]):
        found.append("a neat closing question")
    if len(found) >= COMMENT_MIN_SIGNALS:
        first = next(i for i, ln in enumerate(masked.split("\n"), 1) if ln.strip(MASK + " \t"))
        yield first, 1, ("stock comment: " + ", ".join(found) +
                         "; swap test: would it fit under anyone's post? Say what only you would say")


# The slop test from the Slop Manifesto (AIE Code Summit, 2026): less effort to write than to read.
# Facts (numbers, names, dates, ids) are what a reader came for; a long text with few of them makes
# the reader dig. Short notes are skipped: a 60-word reply needs no fact count.
THIN_MIN_WORDS = 120
THIN_FACTS_PER_100 = 2.0


def find_thin_text(text, masked, opts):
    """A long text that carries few facts for its length."""
    prose = "\n".join(line for line in masked.split("\n") if not HEADING.match(line))
    n = words(prose)
    if n < THIN_MIN_WORDS:
        return
    facts = set()
    for s in split_sentences(" ".join(prose.split())):
        facts |= fact_tokens(s)
    if len(facts) * 100 / n < THIN_FACTS_PER_100:
        first = next(i for i, ln in enumerate(masked.split("\n"), 1) if ln.strip(MASK + " \t"))
        keep = max(len(facts) * 100 // 4, 30)
        yield first, 1, (f"{n} words carry {len(facts)} facts; the reader works harder than the "
                         f"writer did. Cut toward {keep} words, or add the numbers and names")


STRUCT_RULES = [
    Rule("long-sentence", "length", "warning", "sentence too long", finder=find_long_sentences),
    # The bullet-style rules are one house style, not signs of AI text: off unless a rules file
    # says "enabled": true, or the strict preset is on.
    Rule("long-bullet", "length", "warning", "bullet too long", finder=find_long_bullets, scope="md",
         default_on=False),
    Rule("compound-bullet", "structure", "warning", "two ideas in one bullet",
         finder=find_compound_bullets, scope="md", weight=1, default_on=False),
    Rule("multi-sentence-bullet", "structure", "warning", "two sentences in one bullet",
         finder=find_multi_sentence_bullets, scope="md", default_on=False),
    Rule("scene-opener", "structure", "error", "scene-setting opener", finder=find_scene_openers),
    Rule("bold-lead-ins", "structure", "warning", "bold label on every line",
         finder=find_bold_lead_ins, scope="md", default_on=False),
    Rule("emoji-bullet", "structure", "warning", "emoji as a list marker",
         finder=find_emoji_bullets, scope="md"),
    Rule("spaced-hyphen", "punctuation", "warning", "spaced hyphen as a dash", finder=find_spaced_hyphen),
    Rule("same-start", "rhythm", "warning", "sentences that open on one word", finder=find_same_start),
    Rule("even-length", "rhythm", "warning", "sentences of one length", finder=find_even_length),
    Rule("comment-template", "structure", "warning", "stock reply comment",
         finder=find_comment_template),
    Rule("thin-text", "length", "warning", "long for what it says", finder=find_thin_text),
]
STRUCT_NAMES = {r.name for r in STRUCT_RULES}
# The structural rule whose finding is a phrase, so allow can match it. The others count words, lines
# or sentences: there is no text for a regex to match.
PHRASE_STRUCT = {"scene-opener"}

# One line, one finding: a 45-word bullet with two sentences says "split this" once.
SUPERSEDED_BY = {"multi-sentence-bullet": ("long-bullet", "compound-bullet")}


# --------------------------------------------------------------------------- loading rule files

PRESETS = PLUGIN / "rules" / "presets"


def preset_names():
    return sorted(p.stem for p in PRESETS.glob("*.json"))


def rule_files(cfg=None, store=None):
    """The rule files in load order: the default set, the presets the config names, the store's
    rules.json, then config's rules_files."""
    cfg = cfg or C.load(store)
    out = [DEFAULT_RULES] + [PRESETS / f"{n}.json" for n in cfg.get("presets", [])]
    out.append(C.store_dir(store or cfg.get("_store")) / "rules.json")
    return out + [pathlib.Path(os.path.expanduser(p)) for p in cfg.get("rules_files", [])]


def load_specs(files, errors=None):
    """Merged rule specs by name, in first-seen order. A later file's entry with the name of an
    earlier rule updates it: fields replace, "terms" merge (a term set to null is removed), and
    "enabled": false switches the rule off."""
    errors = [] if errors is None else errors
    specs = {}
    for f in files:
        try:
            data = json.loads(pathlib.Path(f).read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as e:
            errors.append(f"{f}: {e}")
            continue
        entries = data.get("rules", []) if isinstance(data, dict) else data
        if not isinstance(entries, list):
            errors.append(f"{f}: 'rules' must be a list")
            continue
        for e in entries:
            if not isinstance(e, dict) or not e.get("name"):
                errors.append(f"{f}: a rule with no name: {str(e)[:60]}")
                continue
            old = specs.get(e["name"])
            if old is None:
                specs[e["name"]] = dict(e, _file=str(f))
                continue
            new = dict(old)
            for k, v in e.items():
                if k == "terms" and isinstance(old.get("terms"), dict):
                    if not isinstance(v, dict):
                        errors.append(f"{f}: {e['name']}: terms must be an object of phrase: suggestion")
                        continue
                    t = dict(old["terms"])
                    for term, sug in v.items():
                        if sug is None:
                            t.pop(_norm_key(term), None)
                            t.pop(term, None)
                        else:
                            t[term] = sug
                    new["terms"] = t
                else:
                    new[k] = v
            new["_file"] = str(f)
            specs[e["name"]] = new
    return specs


def load_rules(cfg=None, store=None, learned=True, errors=None):
    """Every rule that runs: phrase rules from the rule files, the structural rules (with any
    level, weight or enabled override from the files), names sets, and learned patterns."""
    cfg = cfg or C.load(store)
    errors = [] if errors is None else errors
    for n in cfg.get("presets", []):
        if not (PRESETS / f"{n}.json").is_file():
            errors.append(f"config presets: no preset {n!r}; known: {', '.join(preset_names())}")
    # The store's rules.json is optional; a file you name is not.
    for p in cfg.get("rules_files", []):
        if not os.path.exists(os.path.expanduser(p)):
            errors.append(f"rules file not found: {p}")
    specs = load_specs(rule_files(cfg, store), errors)
    rules = []
    for name, spec in specs.items():
        if name in STRUCT_NAMES or name.startswith("learned:"):
            continue  # a learned: entry only marks a learned rule (e.g. "major": true)
        if spec.get("enabled") is False or (name == "names" and "terms" not in spec and "pattern" not in spec):
            continue
        # A broken allow entry is dropped and named; the rule itself still runs.
        ok, bad = _allowed(spec.get("allow", ()))
        if bad:
            errors += [f"{spec.get('_file')}: {name}: allow {b}" for b in bad]
            spec = dict(spec, allow=ok)
        try:
            rules.append(rule_from_spec(spec, "builtin" if spec["_file"] == str(DEFAULT_RULES) else "custom"))
        except ValueError as e:
            errors.append(f"{spec.get('_file')}: {e}")
    for name in [*sorted(STRUCT_NAMES - PHRASE_STRUCT), "names"]:
        spec = specs.get(name, {})
        if name == "names" and ("terms" in spec or "pattern" in spec):
            continue        # a phrase rule of your own under that name
        for where, given in ((f"{spec.get('_file')}: {name}: allow", spec.get("allow")),
                             (f"config allow: {name}", (cfg.get("allow") or {}).get(name))):
            if given:
                errors.append(f"{where}: has no effect: this rule's findings hold no phrase to match; "
                              "to switch the rule off, put it in disable")
    for r in STRUCT_RULES:
        spec = specs.get(r.name, {})
        if not spec.get("enabled", r.default_on):
            continue
        ok, bad = _allowed(spec.get("allow", ())) if r.name in PHRASE_STRUCT else ([], [])
        errors += [f"{spec.get('_file')}: {r.name}: allow {b}" for b in bad]
        rr = Rule(r.name, r.category, spec.get("level", r.level), spec.get("message", r.message),
                  finder=r.finder, scope=r.scope, weight=spec.get("weight", r.weight), allow=ok)
        rules.append(rr)
    if cfg.get("names"):
        import deslop_names as N  # noqa: PLC0415
        spec = specs.get("names", {})
        if spec.get("enabled") is not False:
            r = N.names_rule(cfg["names"])
            r.level, r.message = spec.get("level", r.level), spec.get("message", r.message)
            r.weight = spec.get("weight", r.weight)
            rules.append(r)
    if learned:
        rules += learned_rules(store or cfg.get("_store"))
    retired = retired_builtins(store or cfg.get("_store"))
    disable = set(cfg.get("disable", [])) | retired
    allow = cfg.get("allow") or {}
    for r in rules:
        if r.name in allow and (r.rx is not None or r.name in PHRASE_STRUCT):
            ok, bad = _allowed(allow[r.name])
            r.allow += [re.compile(a, re.I) for a in ok]
            errors += [f"config allow: {r.name}: {b}" for b in bad]
    return [r for r in rules if r.name not in disable]


def learned_rules(store=None):
    """One rule per pattern promoted from your corrections (deslop_learn.py)."""
    p = C.store_dir(store) / "learned.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for e in data.get("patterns", []):
        try:
            # The text is folded before this runs, so a pattern stored with a curly apostrophe is too.
            rx = re.compile(fold_apostrophes(e["pattern"]), re.I)
        except (KeyError, re.error):
            continue
        say = e.get("say") or "the plain word"
        out.append(Rule("learned:" + e.get("slug", e.get("word", "?")), "learned",
                        "error" if e.get("level") == "error" else "warning",
                        "a phrase you corrected before", rx, None,
                        (lambda s: lambda m: s)(say), source="learned", spec=e))
    return out


def retired_builtins(store=None):
    p = C.store_dir(store) / "learned.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {r["name"] for r in data.get("retired_rules", []) if isinstance(r, dict) and r.get("name")}


_DEFAULT_CACHE = {}


def builtin_rules(optional=False):
    """The default rule set alone: no store, no config, no learned patterns. optional=True adds
    the opt-in rules that ship switched off (the bullet-style rules), for tests and listings."""
    if "rules" not in _DEFAULT_CACHE:
        specs = load_specs([DEFAULT_RULES])
        _DEFAULT_CACHE["rules"] = [rule_from_spec(s) for s in specs.values()] + STRUCT_RULES
    rules = _DEFAULT_CACHE["rules"]
    if optional:
        return list(rules)
    return [r for r in rules if r.on_by_default()]


def phrase_rules(rules=None):
    return [r for r in (builtin_rules() if rules is None else rules) if r.rx is not None]


# --------------------------------------------------------------------------- engine

def _line_starts(text):
    starts, i = [0], 0
    while True:
        i = text.find("\n", i)
        if i < 0:
            return starts
        i += 1
        starts.append(i)


def _pos(starts, offset):
    ln = bisect.bisect_right(starts, offset)
    return ln, offset - starts[ln - 1] + 1


def expand_files(files):
    """The files a "*.md" names, for a shell that passes the pattern on as typed (PowerShell, cmd)."""
    out = []
    for f in files:
        hits = sorted(glob.glob(f)) if re.search(r"[*?\[]", f) and not os.path.exists(f) else []
        out += hits or [f]
    return out


def detect_format(path):
    return "html" if pathlib.Path(str(path)).suffix.lower() in (".html", ".htm") else "md"


def lint(text, fmt="md", rules=None, opts=None, disable=(), lines=None):
    """Findings as dicts: line, col, rule, category, level, message, suggestion, fixable, match,
    weight, text."""
    rules = builtin_rules() if rules is None else rules
    opts = opts or {}
    masks = {}
    for raw in (False, True):
        masks[(raw, False)] = mask(text, fmt, raw=raw)
        masks[(raw, True)] = fold_apostrophes(masks[(raw, False)])
    kept_quotes = _mask_wrapped_quotes(masks[(False, False)]) if fmt == "md" else None
    starts = _line_starts(text)
    src_lines = text.split("\n")
    found = []

    def add(rule, ln, col, message, suggestion="", fixable=False, match=""):
        found.append({"line": ln, "col": col, "rule": rule.name, "category": rule.category,
                      "level": rule.level, "message": message, "suggestion": suggestion,
                      "fixable": fixable, "match": match, "weight": rule.cost(),
                      "text": src_lines[ln - 1].strip()[:120]})

    for rule in rules:
        if rule.name in disable or (fmt == "html" and rule.scope == "md"):
            continue
        masked = masks[(rule.raw, rule.spec.get("fold_quotes") is not False)]
        if rule.finder:
            for ln, col, detail, *phrase in rule.finder(text, masked, opts):
                if not any(a.search(p) for p in phrase for a in rule.allow):
                    add(rule, ln, col, detail)
            continue
        for m in rule.rx.finditer(masked):
            if not m.group(0).strip() or MASK in m.group(0):
                continue
            shown = rule.show(m).strip()
            if any(a.search(shown) for a in rule.allow):
                continue
            rep = rule.fix(m) if rule.fix else None
            if rep is not None and fact_tokens(m.group(0)) - fact_tokens(rep):
                rep = None
            if rep is not None and kept_quotes and not rule.raw and MASK in kept_quotes[m.start():m.end()]:
                rep = None      # in a quotation that wraps: fix leaves it
            at = m.group(0).find(shown) if shown else 0
            ln, col = _pos(starts, m.start() + max(at, 0))
            word = " ".join(shown.split())
            sug = rule.suggest(m) if rule.suggest else ""
            add(rule, ln, col, f"{rule.message}: \"{word[:60]}\"", sug, rep is not None and fmt == "md", word)
            if rule.level == "error" and rule.spec.get("error_only_alone") and not sentence_is_only_phrase(m):
                # The phrase sits in a sentence that says something else: a person's line.
                found[-1]["level"] = "warning"
                if rule.weight is None:
                    found[-1]["weight"] = LEVEL_WEIGHT["warning"]
            found[-1]["_pos"] = m.start()
    _error_from(found, rules, text)
    for f in found:
        f.pop("_pos", None)
    if lines is not None:
        found = [f for f in found if f["line"] in lines]
    return _dedupe(sorted(found, key=lambda f: (f["line"], f["col"], f["rule"])))


def _sentence_starts(text):
    """Sorted offsets where a sentence starts in text, line by line, for bisecting."""
    out, base = [], 0
    for line in text.split("\n"):
        for a, _b in sentence_spans(line) or [(0, 0)]:
            out.append(base + a)
        base += len(line) + 1
    return out


def _error_from(found, rules, text=""):
    """A rule with "error_from": N is an error only when it fires N or more times in the text;
    fewer hits are warnings at the warning weight. Counted over the whole text, before --lines.
    With "pairs_per_sentence", two hits in one sentence count as one: a pair of dashes around an
    aside is one aside."""
    limits = {r.name: (int(r.spec["error_from"]), r) for r in rules
              if r.level == "error" and isinstance(r.spec, dict) and r.spec.get("error_from")}
    if not limits:
        return
    counts, per_sentence, starts = {}, {}, None
    for f in found:
        lim = limits.get(f["rule"])
        if lim and lim[1].spec.get("pairs_per_sentence") and "_pos" in f and text:
            if starts is None:
                starts = _sentence_starts(text)
            key = (f["rule"], bisect.bisect_right(starts, f["_pos"]))
            per_sentence[key] = per_sentence.get(key, 0) + 1
            continue
        counts[f["rule"]] = counts.get(f["rule"], 0) + 1
    for (rule, _sid), n in per_sentence.items():
        counts[rule] = counts.get(rule, 0) + (n + 1) // 2
    for f in found:
        lim = limits.get(f["rule"])
        if lim and counts[f["rule"]] < lim[0]:
            f["level"] = "warning"
            if lim[1].weight is None:
                f["weight"] = LEVEL_WEIGHT["warning"]


def _dedupe(found):
    by = {}
    for f in found:
        by.setdefault(f["rule"], set()).add(f["line"])
    return [f for f in found
            if not any(f["line"] in by.get(o, ()) for o in SUPERSEDED_BY.get(f["rule"], ()))]


def fix(text, rules=None, disable=(), lines=None):
    """Apply every safe fix. Returns (new_text, {rule: count}). Markdown and plain text only.
    lines: change only these 1-based lines."""
    return fix_lines(text, rules, disable, lines)[:2]


def fix_lines(text, rules=None, disable=(), lines=None):
    """fix(), and the lines of the new text that stand for the given ones (None for every line): a fix
    can join two lines.

    Runs to a fixed point (at most three sweeps), so a second fix finds nothing left: a late fix
    can change what an earlier rule sees."""
    rules = [r for r in (builtin_rules() if rules is None else rules)
             if r.fix and r.rx is not None and r.name not in disable]
    counts = {}
    live = None if lines is None else [n in lines for n in range(1, text.count("\n") + 2)]
    for _sweep in range(3):
        moved = 0
        for rule in rules:
            masked = masked_for(rule, text)
            if not rule.raw:
                masked = _mask_wrapped_quotes(masked)
            edits = []
            starts = None if live is None else _line_starts(text)
            for m in rule.rx.finditer(masked):
                if MASK in m.group(0) or not m.group(0).strip():
                    continue
                if any(a.search(rule.show(m).strip()) for a in rule.allow):
                    continue
                rep = rule.fix(m)
                if rep is None or rep == text[m.start():m.end()]:
                    continue
                # The safety net under every fixer: a fix may drop words, never a number or a
                # name. A fixer that would is skipped, and lint still reports the match.
                if fact_tokens(text[m.start():m.end()]) - fact_tokens(rep):
                    continue
                if live is not None:
                    a, b = (_pos(starts, x)[0] for x in (m.start(), m.end() - 1))
                    if not all(live[a - 1:b]):
                        continue
                edits.append((m.start(), m.end(), rep))
            if edits:
                # One pass over the text: rebuilding the whole string once per edit was
                # quadratic on a long text full of dashes.
                parts, last = [], 0
                for s, e, rep in edits:
                    parts += [text[last:s], rep]
                    last = e
                parts.append(text[last:])
                for s, e, rep in reversed(edits) if live is not None else ():
                    a, b = _pos(starts, s)[0], _pos(starts, e - 1)[0]
                    live[a - 1:b] = [True] * (rep.count("\n") + 1 - (text[e - 1] == "\n"))
                text = "".join(parts)
                counts[rule.name] = counts.get(rule.name, 0) + len(edits)
                moved += len(edits)
        if not moved:
            break
    return text, counts, None if live is None else {n for n, on in enumerate(live, 1) if on}


# --------------------------------------------------------------------------- words a rule cuts

_ESCAPE = re.compile(r"\\[A-Za-z]")
_LETTERS = re.compile(r"[a-z]{2,}")
_CUT_WORD = re.compile(r"[A-Za-z][A-Za-z'-]*")


def literal_words(rule):
    """The words a phrase rule names outright, lower case: every word of its terms, or every word
    written into its pattern ("furthermore", "studies"). A word a pattern only passes over with a
    wildcard ("not just X, it's Y") is not one of them."""
    if isinstance(rule.spec.get("terms"), dict):
        src = " ".join(rule.spec["terms"])
    else:
        src = _ESCAPE.sub(" ", rule.rx.pattern)
    return set(_LETTERS.findall(src.lower()))


def cut_word_starts(text, rules=None):
    """Offsets where a word starts that the linter tells you to cut or swap: a word a phrase rule
    names outright inside one of its matches ("Furthermore,", "Studies show"), or any word of a
    scene opener ("In today's AI landscape"). verify does not count a capitalised word at one of
    these offsets as a lost name, since cutting it is the advice."""
    rules = builtin_rules(optional=True) if rules is None else rules
    out = set()
    for rule in rules:
        if rule.rx is None or rule.name == "names":
            continue
        lit = literal_words(rule)
        masked = masked_for(rule, text)
        for m in rule.rx.finditer(masked):
            if not m.group(0).strip() or MASK in m.group(0):
                continue
            a, b = m.span("show") if ("show" in rule.rx.groupindex and m.group("show") is not None) else m.span()
            for w in _CUT_WORD.finditer(text, a, b):
                if w.group(0).lower().replace("’", "'") in lit:
                    out.add(w.start())
    # A scene opener is cut as a whole clause: "In the age of AI, teams ship" loses "In the age of
    # AI", topic and all. Every word up to the clause's first comma or stop is cut advice, so a
    # name inside it ("AI", "Generative AI") is not a lost fact.
    for m in SCENE.finditer(fold_apostrophes(mask(text))):
        end = _CLAUSE_END.search(text, m.end())
        stop = min(end.start() if end else len(text), m.end() + SCENE_CLAUSE_MAX)
        out.update(w.start() for w in _CUT_WORD.finditer(text, m.start(), stop))
    return out


_CLAUSE_END = re.compile("[,;:.!?\n\u2014(]")
SCENE_CLAUSE_MAX = 120


# --------------------------------------------------------------------------- score

def score(findings, n_words):
    """0 to 100. Each finding costs its rule's weight (error 10, warning 3, unless the rule sets
    one); the total is spread over the text's length, with 100 words as the floor, so one error
    in a 100-word note costs 10 points and the same error in 1,000 words costs 1."""
    penalty = sum(f.get("weight", LEVEL_WEIGHT.get(f["level"], 3)) for f in findings)
    return max(0, min(100, round(100 - penalty * 100 / max(n_words, 100))))


def verdict(findings, n_words, pass_mark):
    """(score, passed, why). A text passes at the pass mark or above with no error-level finding."""
    s = score(findings, n_words)
    errors = sum(1 for f in findings if f["level"] == "error")
    if errors:
        return s, False, f"{errors} error-level finding(s)"
    if s < pass_mark:
        return s, False, f"score {s} is under the pass mark {pass_mark}"
    return s, True, f"score {s}, pass mark {pass_mark}"


# --------------------------------------------------------------------------- hit log

def record_hits(findings, store=None, today=None):
    """Append one line per rule that fired to <store>/hits.jsonl: date, rule, count. No text.
    The learn loop reads it to expire and retire rules. A failed write is ignored."""
    if not findings:
        return
    counts = {}
    for f in findings:
        counts[f["rule"]] = counts.get(f["rule"], 0) + 1
    day = today or dt.date.today().isoformat()
    try:
        d = C.store_dir(store)
        d.mkdir(parents=True, exist_ok=True)
        with C.store_lock(store):
            C.mend_tail(d / "hits.jsonl")
            with open(d / "hits.jsonl", "a", encoding="utf-8") as fh:
                for r, n in sorted(counts.items()):
                    fh.write(json.dumps({"date": day, "rule": r, "n": n}) + "\n")
    except OSError:
        pass
