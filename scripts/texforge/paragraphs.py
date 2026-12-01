"""Paragraph-level provenance.

Number matching (``provenance.py``) answers "does this value exist in the material?".
This module answers a different and harder question: "does every *paragraph* of the
delivered manuscript have a source?" Reviewers ask that question first, and it is the part
a general agent skips.

The method is deliberately simple and reproducible: normalise the paragraph to content
tokens (character bigrams for CJK), score it against every material line by a
cosine-style overlap, and record the best line with its file and line number. Nothing is
"understood"; the score is a pointer for a human, not a truth claim.
"""
from __future__ import annotations

import math
import re

from . import textext

CJK = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]")
WORD = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}")
STOP = set("""the and for are but not you all any can had her was one our out day get has him his
how man new now old see two way who boy did its let put say she too use that with have this will
your from they know want been good much some time very when come here just like long make many
more only over such take than them well were what into also thus therefore however moreover
these those which while where about after before between during under using used shown figure
table section equation results result method methods data value values study paper work""".split())

HEADING = re.compile(r"\\(?:section|subsection|subsubsection|chapter|paragraph)\*?\{([^}]*)\}")
SKIP_CMD = re.compile(r"\\(?:begin|end|label|ref|cite|includegraphics|input|include|bibliography|"
                      r"caption|centering|hline|toprule|midrule|bottomrule)\b")


def _tokens(text):
    """Content tokens; CJK text is indexed as character bigrams."""
    if len(CJK.findall(text)) > max(3, len(text) * 0.2):
        chars = [c for c in text if not re.match(r"[\s\W]", c) and c not in "，。、；：（）《》“”‘’"]
        return {a + b for a, b in zip(chars, chars[1:])}
    words = [w.lower() for w in WORD.findall(text)]
    toks = {w for w in words if w not in STOP}
    toks |= set(re.findall(r"\d+(?:[.,]\d+)?", text))
    return toks


def _clean(text):
    # comments are already removed by mask_source; do not strip '%' here (\% is content)
    text = SKIP_CMD.sub(" ", text)
    text = re.sub(r"\\[A-Za-z@]+\*?(\[[^\]]*\])?", " ", text)
    text = re.sub(r"[{}$&_^~\\]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def split_paragraphs(rel, path):
    """Yield dicts {file, line, heading, text} for prose paragraphs of one .tex file."""
    lines = textext.mask_source("\n".join(textext.read_lines(path)))
    body_started = False
    heading = ""
    buf = []
    start = None
    for ln in lines:
        masked = ln.masked
        ended = False
        if r"\end{document}" in masked:
            masked = masked.split(r"\end{document}")[0]
            ended = True
        if not body_started:
            if r"\begin{document}" in masked:
                body_started = True
                masked = masked.split(r"\begin{document}", 1)[1]
            else:
                continue
        m = HEADING.search(masked)
        if m:
            heading = m.group(1).strip()
        stripped = masked.strip()
        if not stripped:
            if buf:
                text = _clean(" ".join(buf))
                if text:
                    yield {"file": rel, "line": start, "heading": heading, "text": text}
                buf, start = [], None
            if ended:
                break
            continue
        if stripped.startswith(("\\begin", "\\end", "\\item", "\\caption", "\\label",
                                "\\hline", "\\toprule", "\\midrule", "\\bottomrule",
                                "\\includegraphics", "\\centering", "%")):
            if ended:
                break
            continue
        if start is None:
            start = ln.no
        buf.append(stripped)
        if ended:
            break
    if buf:
        text = _clean(" ".join(buf))
        if text:
            yield {"file": rel, "line": start, "heading": heading, "text": text}


def _material_lines(units):
    out = []
    for u in units:
        for i, line in enumerate(u["text"].splitlines(), start=1):
            toks = _tokens(line)
            if len(toks) >= 2:
                out.append({"source": u["source"], "line": i, "text": line.strip()[:300],
                            "tokens": toks})
    return out


def _numbers(text):
    return {round(n["value"], 6) for n in textext.numbers_with_units(text) if n["value"] is not None}


def match(paragraph, index):
    pt = _tokens(paragraph["text"])
    if not pt:
        return {"score": 0.0, "source": None, "source_line": None, "shared": 0, "shared_numbers": []}
    pn = _numbers(paragraph["text"])
    best = {"score": 0.0, "source": None, "source_line": None, "shared": 0, "shared_numbers": []}
    for row in index:
        inter = pt & row["tokens"]
        if not inter:
            continue
        score = len(inter) / math.sqrt(len(pt) * len(row["tokens"]))
        shared_numbers = sorted(pn & _numbers(row["text"]))
        if shared_numbers:
            score += min(0.3, 0.15 * len(shared_numbers))
        if score > best["score"]:
            best = {"score": round(score, 4), "source": row["source"],
                    "source_line": row["line"], "shared": len(inter),
                    "shared_numbers": shared_numbers, "snippet": row["text"][:160]}
    return best


def audit(tex_files, units, min_chars=40):
    index = _material_lines(units) if units else []
    paragraphs = []
    for rel, path in tex_files:
        for para in split_paragraphs(rel, path):
            if len(para["text"]) < min_chars:
                continue
            m = match(para, index) if index else {"score": 0.0, "source": None,
                                                  "source_line": None, "shared_numbers": []}
            if not index:
                status = "unverified"
            elif m["score"] >= 0.35 or (m["shared_numbers"] and m["score"] >= 0.2):
                status = "grounded"
            elif m["score"] >= 0.15:
                status = "weak"
            else:
                status = "ungrounded"
            paragraphs.append({
                "file": para["file"], "line": para["line"], "heading": para["heading"],
                "chars": len(para["text"]), "excerpt": para["text"][:220],
                "status": status, "score": m["score"], "source": m["source"],
                "source_line": m["source_line"],
                "shared_numbers": m.get("shared_numbers", []),
                "source_snippet": m.get("snippet"),
            })
    n = len(paragraphs)
    counts = {s: sum(1 for p in paragraphs if p["status"] == s)
              for s in ("grounded", "weak", "ungrounded", "unverified")}
    return {
        "paragraphs": paragraphs,
        "summary": {
            "paragraphs_total": n,
            "paragraphs_grounded": counts["grounded"],
            "paragraphs_weak": counts["weak"],
            "paragraphs_ungrounded": counts["ungrounded"],
            "paragraphs_unverified": counts["unverified"],
            "ungrounded_ratio": round(counts["ungrounded"] / n, 4) if n else 0.0,
            "material_lines_indexed": len(index),
        },
    }
