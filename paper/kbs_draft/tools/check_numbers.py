"""Flag digits typed by hand in the draft. Each one should become a macro (generated/numbers.tex)
or be listed as a deliberate constant in tools/number_constants.txt.

Skipped automatically: comments, TODO notes, citations, references, layout arguments, names with digits
(M4, R01, T4-S, F1), indices and exponents in math, and 0 or 1 inside math.

Usage (from paper/kbs_draft):  python tools/check_numbers.py [files ...]   (default: sections/*.tex)
Exit code 1 if anything is flagged.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONSTANTS = Path(__file__).with_name("number_constants.txt")

ARG = r"\{(?:[^{}]|\{[^{}]*\})*\}"  # one braced argument, one level of nesting
SKIP = [
    r"(?<!\\)%[^\n]*",
    r"\\TODO" + ARG,
    r"\\(?:[Cc]ite\w*|[Cc]ref|ref|eqref|label|url|input|inputtab|pid)\*?(?:\[[^\]]*\])*" + ARG,
    r"\\includegraphics(?:\[[^\]]*\])?" + ARG,
    r"\\begin\{(?:tabular\*?|tabularx|longtable)\}[^\n]*",
    r"\\(?:setlength|renewcommand)" + ARG + ARG,
    r"\\multi(?:column|row)" + ARG + ARG,
    r"\\cmidrule(?:\([^)]*\))?" + ARG,
    r"[\d.]+\\(?:textwidth|linewidth|columnwidth)",
    r"\*\d*\.\.\d*",                      # Cypher path length, *0..
    r"\(\d\)(?=~)",                       # inline enumerator, (1)~
    r"\b[A-Za-z]+(?:-[A-Za-z]+)*\d\w*",   # a name: M4, R01, T4, F1, TMR4I
]
MATH = re.compile(r"(?<!\\)\$[^$]*\$|\\begin\{(equation|align|cases)(\*?)\}.*?\\end\{\1\2\}", re.S)
NUMBER = re.compile(r"10\^\{?-?\d+\}?|\d+(?:[.,]\d+)*")


def blank(m: re.Match) -> str:
    """Erase a match but keep its newlines, so that line numbers stay right."""
    return re.sub(r"[^\n]", " ", m.group(0))


def clean_math(m: re.Match) -> str:
    s = re.sub(r"_\{?\d+\}?", blank, m.group(0))              # index: \Phi_1
    s = re.sub(r"(?<!\d)\^\{?-?\d+\}?", blank, s)             # exponent, but not of 10^{6}
    return re.sub(r"(?<![\d.^{-])[01](?![\d.}])", blank, s)   # bare 0 or 1


def normalise(s: str) -> str:
    """Make LaTeX spacing plain, so that a constant can be written as `2300 mg`."""
    s = s.replace("{,}", ",").replace(r"\%", "%")
    s = re.sub(r"\\[,; ]|~", " ", s)
    return re.sub(r"[ \t]+", " ", s)


def load_constants():
    out = []
    for line in CONSTANTS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        body = line[3:] if line.startswith("re:") else re.escape(normalise(line))
        # A constant never matches part of a longer number: `0.8 g` is not found in `10.8 g`.
        out.append((line, re.compile(r"(?<![\d.])(?:" + body + r")(?![\d]|[.,]\d)")))
    return out


def main(paths) -> int:
    paths = [Path(p) for p in paths] or sorted((ROOT / "sections").glob("*.tex"))
    constants, used, flagged = load_constants(), set(), 0
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for pattern in SKIP:
            text = re.sub(pattern, blank, text)
        text = MATH.sub(clean_math, text)
        for no, line in enumerate(text.split("\n"), 1):
            line = normalise(line)
            spans = []
            for name, rx in constants:
                for m in rx.finditer(line):
                    spans.append(m.span())
                    used.add(name)
            for m in NUMBER.finditer(line):
                if any(a <= m.start() and m.end() <= b for a, b in spans):
                    continue
                flagged += 1
                context = line[max(0, m.start() - 40):m.end() + 30].strip()
                print(f"{path.name}:{no}: {m.group(0):>8}   {context}")
    if len(sys.argv) == 1:  # only a full run can tell that a constant is no longer used
        for name, _ in constants:
            if name not in used:
                print(f"unused constant: {name}")
    print(f"{flagged} flagged in {len(paths)} files")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
