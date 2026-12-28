"""Reflow running text in a section file to one sentence per line; content is checked to be unchanged.

Equations, figures, tables, verbatim and TikZ blocks are left as they are.
Usage (from paper/kbs_draft):  python3 tools/one_sentence_per_line.py 04_method [05_case ...]
"""
import re
import sys
from pathlib import Path

KEEP = ("figure", "figure*", "table", "table*", "equation", "equation*", "align", "align*", "verbatim",
        "tikzpicture", "tabular", "longtable", "center", "gather")
ABBREV = ("e.g.", "i.e.", "et al.", "Fig.", "Figs.", "Eq.", "Eqs.", "Rec.", "vs.", "cf.", "No.", "approx.", "Ref.")
STRUCT = re.compile(r"\s*\\(begin|end|item|label|section|subsection|paragraph|caption|centering|input|inputtab|"
                    r"includegraphics|bibliography)\b|\s*%|\s*\\\[|\s*\\\]")


def split_sentences(s: str) -> list:
    out, cur, depth_math, i = [], "", 0, 0
    tokens = re.split(r"(\s+)", s)
    for tok in tokens:
        cur += tok
        depth_math += tok.count("$") - tok.count("\\$")
        if tok.strip() == "" or depth_math % 2:
            continue
        if re.search(r"[.!?][)\]}'’]*$", tok) and not any(tok.endswith(a) for a in ABBREV) \
                and not re.search(r"\d\.$", tok) and cur.count("{") == cur.count("}"):
            out.append(cur.strip())
            cur = ""
    if cur.strip():
        out.append(cur.strip())
    # merge pieces that start lower case (not a real sentence start)
    merged = []
    for piece in out:
        if merged and not re.match(r"[A-Z\\(\[`'\"0-9]", piece):
            merged[-1] += " " + piece
        else:
            merged.append(piece)
    return merged


def reflow(text: str) -> str:
    lines = text.split("\n")
    out, buf, depth = [], [], 0

    def flush():
        if buf:
            indent = re.match(r"\s*", buf[0]).group(0)
            joined = " ".join(l.strip() for l in buf)
            out.extend(indent + s for s in split_sentences(joined))
            buf.clear()

    for line in lines:
        opened = sum(line.count("\\begin{" + e + "}") for e in KEEP)
        closed = sum(line.count("\\end{" + e + "}") for e in KEEP)
        if depth > 0 or opened:
            flush()
            out.append(line)
            depth += opened - closed
            continue
        if line.strip() == "" or STRUCT.match(line) or "%" in line.replace("\\%", ""):
            flush()
            if re.match(r"\s*\\item\b", line):
                buf.append(line)
                continue
            out.append(line)
            continue
        buf.append(line)
    flush()
    return "\n".join(out)


def main() -> None:
    here = Path(__file__).resolve().parents[1] / "sections"
    for name in sys.argv[1:]:
        p = here / f"{name}.tex"
        old = p.read_text(encoding="utf-8")
        new = reflow(old)
        if old.split() != new.split():
            raise SystemExit(f"{name}: content changed, not written")
        p.write_text(new if new.endswith("\n") else new + "\n", encoding="utf-8")
        print(name, "reflowed:", len(old.splitlines()), "->", len(new.splitlines()), "lines")


if __name__ == "__main__":
    main()
