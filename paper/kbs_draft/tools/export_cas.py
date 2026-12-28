"""Copy finished sections of the KBS draft into the Elsevier CAS template folder.

The CAS class does not load cleveref or enumitem, so this script rewrites
  \\cref{a,b} / \\Cref{a,b}  ->  Section~\\ref{a} / Sections~\\ref{a} and \\ref{b}  (Elsevier style)
  \\begin{enumerate}[leftmargin=*,label=(\\roman*)]  ->  \\begin{enumerate}[(i)]  (template syntax)
and copies generated/numbers.tex and references.bib. Template files are never touched.

Usage (from paper/kbs_draft):  python3 tools/export_cas.py CAS_DIR 01_introduction [02_related ...]
"""
import re
import shutil
import sys
from pathlib import Path

PREFIX = {  # label prefix -> (singular, plural, ref command)
    "sec": ("Section", "Sections", r"\ref"),
    "app": ("Appendix", "Appendices", r"\ref"),
    "fig": ("Fig.", "Figs.", r"\ref"),
    "tab": ("Table", "Tables", r"\ref"),
    "eq": ("Eq.", "Eqs.", r"\eqref"),
    "def": ("Definition", "Definitions", r"\ref"),
    "prop": ("Proposition", "Propositions", r"\ref"),
}


def _cref(match: re.Match) -> str:
    labels = [s.strip() for s in match.group(1).split(",")]
    kinds = {lab.split(":")[0] for lab in labels}
    if len(kinds) != 1 or next(iter(kinds)) not in PREFIX:
        raise ValueError(f"cannot convert {match.group(0)}: mixed or unknown label kinds")
    sing, plur, cmd = PREFIX[next(iter(kinds))]
    refs = [f"{cmd}{{{lab}}}" for lab in labels]
    if len(refs) == 1:
        return f"{sing}~{refs[0]}"
    return f"{plur}~" + ", ".join(refs[:-1]) + f" and {refs[-1]}"


def convert(text: str) -> str:
    text = text.replace("{\\scriptsize\n\\input{generated/gold_table}\n}", "\\input{generated/gold_table_cas}")
    text = re.sub(r"\\[cC]ref\{([^}]*)\}", _cref, text)
    labels = {r"(\roman*)": "(i)", r"(\arabic*)": "(1)", r"(\alph*)": "(a)"}
    def _enum(m: re.Match) -> str:
        opts = m.group(1)
        for key, val in labels.items():
            if f"label={key}" in opts:
                return rf"\begin{{enumerate}}[{val}]"
        return r"\begin{enumerate}"
    text = re.sub(r"\\begin\{enumerate\}\[([^\]]*)\]", _enum, text)
    text = re.sub(r"\\begin\{itemize\}\[[^\]]*\]", r"\\begin{itemize}", text)
    leftover = re.findall(r"\\(?:cref|Cref|crefrange)\b|\\begin\{(?:tabularx|longtable|tikzpicture)\}", text)
    if leftover:
        raise ValueError(f"not supported by the CAS class: {sorted(set(leftover))}")
    return text


def gold_table_cas(src: Path, dst: Path, per_float: int = 12) -> None:
    """Rewrite the generated longtable of gold rows as full-width floats (longtable does not work in two columns)."""
    lines = src.read_text(encoding="utf-8").splitlines()
    spec = re.match(r"\\begin\{longtable\}\{(.*)\}\s*$", lines[0]).group(1)
    head = next(l for l in lines if l.startswith("\\toprule ID")).split("\\endfirsthead")[0].strip()
    rows = [l for l in lines[1:] if l.rstrip().endswith("\\\\") and not l.startswith(("\\caption", "\\toprule"))]
    caps = ["Gold reference rows, combining step and verification status.\\label{tab:gold}",
            "Gold reference rows (continued)."]
    out = []
    for k in range(0, len(rows), per_float):
        cap = caps[0] if k == 0 else caps[1]
        out += ["\\begin{table*}[tbp]", "\\centering", f"\\caption{{{cap}}}", "\\scriptsize",
                f"\\begin{{tabular}}{{{spec}}}", head, *rows[k:k + per_float], "\\bottomrule",
                "\\end{tabular}", "\\end{table*}", ""]
    dst.write_text("\n".join(out), encoding="utf-8")


def main() -> None:
    cas = Path(sys.argv[1])
    here = Path(__file__).resolve().parents[1]
    (cas / "sections").mkdir(exist_ok=True)
    (cas / "generated").mkdir(exist_ok=True)
    for name in sys.argv[2:]:
        src = here / "sections" / f"{name}.tex"
        if name == "00_abstract":  # the CAS abstract box cannot \\input a file; place the text in main.tex
            body = convert(src.read_text(encoding="utf-8")).strip()
            main = cas / "main.tex"
            m = main.read_text(encoding="utf-8")
            i = m.index("\\begin{abstract}") + len("\\begin{abstract}")
            j = m.index("\\end{abstract}")
            main.write_text(m[:i] + "\n" + body + "\n" + m[j:], encoding="utf-8")
            print("abstract placed in", main)
            continue
        out = cas / "sections" / f"{name}.tex"
        out.write_text(convert(src.read_text(encoding="utf-8")), encoding="utf-8")
        print("wrote", out)
    for f in sorted((here / "generated").glob("*.tex")):
        shutil.copyfile(f, cas / "generated" / f.name)
    (cas / "figures").mkdir(exist_ok=True)
    for f in sorted((here / "figures").glob("*.pdf")):
        shutil.copyfile(f, cas / "figures" / f.name)
    gold_table_cas(here / "generated" / "gold_table.tex", cas / "generated" / "gold_table_cas.tex")
    shutil.copyfile(here / "references.bib", cas / "references.bib")
    print("copied generated tables, figures and references.bib")


if __name__ == "__main__":
    main()
