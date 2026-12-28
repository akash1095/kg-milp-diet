"""Insert and number paragraph IDs (\\pid{...}) in section files, for review feedback.

IDs are <section>.<subsection>.<paragraph> (or <section>.<paragraph> before the first subsection),
with appendix sections lettered A, B, ... . Running the script again renumbers existing tags.
\\pid is defined in main.tex; one switch (\\showpidsfalse) hides every tag.

Usage (from paper/kbs_draft):  python3 tools/add_pids.py 01_introduction=1 02_related=2 ... 09_appendix=A
"""
import re
import sys
from pathlib import Path

SKIP_ENVS = ("figure", "figure*", "table", "table*", "equation", "equation*", "align", "align*",
             "verbatim", "tikzpicture", "center", "tabular", "longtable", "gather", "multline")
NONTEXT = re.compile(r"\\(section|subsection|subsubsection|label|caption|centering|input|inputtab|"
                     r"end|begin\{(?:" + "|".join(re.escape(e) for e in SKIP_ENVS) + r")\}|"
                     r"bibliography|appendix|clearpage|newpage|item\b)")
THEOREM = re.compile(r"\\begin\{(definition|proposition|proof)\}")
PID = re.compile(r"\\pid\{[^}]*\}\s*")


def env_depth_delta(line: str) -> int:
    d = 0
    for env in SKIP_ENVS:
        d += line.count("\\begin{" + env + "}") - line.count("\\end{" + env + "}")
    return d


def process(text: str, sec: str) -> str:
    lines = text.split("\n")
    out, depth, block_start, sub, par = [], 0, True, 0, 0
    letters = "ABCDEFGHIJ"
    sec_is_letter = sec.isalpha()
    sec_index = letters.index(sec) if sec_is_letter else int(sec)
    first_section_seen = False
    pending_theorem = False
    for line in lines:
        stripped = line.strip()
        if re.match(r"\\section\*?\{", stripped):
            if first_section_seen:
                sec_index += 1
            first_section_seen = True
            sub, par = 0, 0
        elif re.match(r"\\subsection\*?\{", stripped):
            sub += 1
            par = 0
        sec_label = letters[sec_index] if sec_is_letter else str(sec_index)
        if stripped == "":
            block_start = True
            out.append(line)
            continue
        if depth > 0:
            depth += env_depth_delta(line)
            out.append(line)
            block_start = False
            continue
        starts_skip = env_depth_delta(line) > 0 and re.match(r"\\begin\{", stripped)
        if starts_skip:
            depth += env_depth_delta(line)
            out.append(line)
            block_start = False
            continue
        if stripped.startswith("%"):
            out.append(line)
            continue
        if THEOREM.match(stripped):
            pending_theorem = True
            block_start = False
            out.append(line)
            continue
        is_text = not NONTEXT.match(stripped) or stripped.startswith("\\paragraph")
        if stripped.startswith("{\\") or stripped == "}":
            is_text = False
        if (block_start or pending_theorem) and is_text and not stripped.startswith("\\label"):
            par += 1
            pid = f"{sec_label}.{sub}.{par}" if sub else f"{sec_label}.{par}"
            body = PID.sub("", line, count=1) if PID.search(line) else line
            m = re.match(r"(\s*\\paragraph\{[^}]*\}\s*)(.*)", body)
            if m:
                line = f"{m.group(1)}\\pid{{{pid}}}{m.group(2)}" if m.group(2) else f"{m.group(1)}\\pid{{{pid}}}"
            else:
                indent = re.match(r"\s*", body).group(0)
                line = f"{indent}\\pid{{{pid}}}{body.strip()}"
            pending_theorem = False
            block_start = False
        elif not stripped.startswith("\\label"):
            block_start = False
        out.append(line)
    return "\n".join(out)


def main() -> None:
    here = Path(__file__).resolve().parents[1] / "sections"
    for arg in sys.argv[1:]:
        name, sec = arg.split("=")
        p = here / f"{name}.tex"
        new = process(p.read_text(encoding="utf-8"), sec)
        p.write_text(new, encoding="utf-8")
        print(name, len(re.findall(r"\\pid\{", new)), "paragraph IDs")


if __name__ == "__main__":
    main()
