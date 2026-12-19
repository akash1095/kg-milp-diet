"""Style check for the draft: banned phrases, author pronouns, em dashes, watch-list density,
sentence-length variation and abbreviations used before (or without) a definition.

Usage: python tools/check_style.py sections/*.tex
"""
import re
import statistics
import sys

BANNED = ["it is worth noting", "note that", "furthermore", "moreover", "more critically", "notably",
          "it should be mentioned", "it must be acknowledged", "one should note", "it is clear that",
          "it is evident that", "it goes without saying", "in conclusion", "to summarise", "to summarize",
          "this work significantly", "this approach significantly", "the results clearly show",
          "these findings demonstrate", "establishing a principled link", "opens a new dimension",
          "invisible to conventional", "delve", "underscore", "showcase", "pivotal", "tapestry", "realm",
          "leverage", "harness", "seamless", "groundbreaking", "cutting-edge", "plethora", "myriad"]
PRON = re.compile(r"\b(we|our|ours|us|they|their|theirs)\b", re.I)
WATCH = re.compile(r"\b(crucial|robust|comprehensive|nuanced|multifaceted|holistic|intricate|landscape|"
                   r"interplay|paramount|novel|innovative|transformative)\b", re.I)
ABBR = re.compile(r"\b([A-Z]{2,}[A-Za-z0-9-]*)\b")
ALLOWED = {"USDA", "SR", "ID", "HTN", "CP-SAT", "CBC", "HiGHS", "FoodOn", "PuLP", "JSON", "CSV", "OR",
           "PROV-O", "CPU", "GHz", "RAM", "II", "III", "IV", "URL", "DOI", "LaTeX", "SAT", "AND", "NOT",
           "RQ1", "RQ2", "RQ3", "RQ4", "T1", "T2", "T3", "T4", "T4-G", "T4-S", "M1", "M2", "M3", "M4", "M5", "M6",
           "M7", "M8", "M9", "M10", "M11", "M12", "IU", "COR", "B-NR", "KDIGO", "RDA", "UL", "CDRR",
           "OWL", "RDF", "SWRL", "TOPSIS", "PROTEIN", "AI", "ACG", "BHOF", "NASEM", "IOM", "AHA", "ACC",
           "HFSA", "ACR", "KDOQI", "ADA", "FDA", "NIH", "ODS", "GOAL", "APOC"}


def strip_tex(s: str) -> str:
    s = re.sub(r"(?<!\\)%.*", "", s)
    s = re.sub(r"\\begin\{(equation|align|tikzpicture|tabular\*?|tabularx|algorithmic)\}.*?\\end\{\1\}", " ", s, flags=re.S)
    s = re.sub(r"\$[^$]*\$", " X ", s)
    s = re.sub(r"\\(cite[pt]?|citep|citet|cref|Cref|ref|label|eqref|url|texttt|includegraphics)\{[^}]*\}", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", s)
    s = s.replace("{", " ").replace("}", " ").replace("~", " ")
    return s


def main(paths):
    defined = set()
    for p in paths:
        raw = open(p, encoding="utf-8").read()
        txt = strip_tex(raw)
        low = txt.lower()
        print(f"== {p}")
        for b in BANNED:
            for m in re.finditer(r"\b" + re.escape(b) + r"\w*", low):
                print(f"  BANNED  '{b}' ... {txt[max(0, m.start() - 40):m.end() + 40]!r}")
        for m in PRON.finditer(txt):
            print(f"  PRONOUN '{m.group(0)}' ... {txt[max(0, m.start() - 50):m.end() + 30]!r}")
        if "\u2014" in raw or "---" in raw.replace("% ---", ""):
            print("  EMDASH present")
        w = WATCH.findall(txt)
        words = len(txt.split()) or 1
        if w:
            print(f"  watch-list {len(w)} ({1000 * len(w) / words:.1f}/1k): {sorted(set(x.lower() for x in w))}")
        for m in re.finditer(r"([^()]{3,80})\(([A-Z][A-Za-z0-9-]+)\)", txt):
            defined.add(m.group(2))
        for m in ABBR.finditer(txt):
            a = m.group(1)
            if a in ALLOWED or a in defined or a.rstrip("s") in defined:
                continue
            print(f"  ABBR-UNDEFINED {a} ... {txt[max(0, m.start() - 30):m.end() + 10]!r}")
            defined.add(a)
        sents = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", " ".join(txt.split())) if len(s.split()) > 2]
        if len(sents) > 5:
            lens = [len(s.split()) for s in sents]
            mean, sd = statistics.mean(lens), statistics.pstdev(lens)
            print(f"  sentences={len(sents)} words={words} mean={mean:.1f} sd={sd:.1f} cv={sd / mean:.2f} "
                  f"max={max(lens)}")
            for s in sents:
                if len(s.split()) > 45:
                    print(f"  LONG({len(s.split())}): {s[:120]}...")


if __name__ == "__main__":
    main(sys.argv[1:])
