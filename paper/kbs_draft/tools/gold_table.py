"""Write generated/gold_table.tex from data/gold/gold_reference.csv (one row per gold statement)."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
rows = list(csv.DictReader(open(ROOT / "data" / "gold" / "gold_reference.csv", encoding="utf-8")))


def tex(s: str) -> str:
    return (s.replace("\\", "/").replace("&", "\\&").replace("%", "\\%").replace("_", "\\_")
            .replace("#", "\\#").replace("<", "$<$").replace(">", "$>$").replace("~", " "))


SHORT = {"American Diabetes Association. Standards of Care in Diabetes": "ADA",
         "KDOQI Clinical Practice Guideline for Nutrition in CKD": "KDOQI",
         "KDIGO Clinical Practice Guideline for the Evaluation and Management of CKD": "KDIGO",
         "NASEM/IOM Dietary Reference Intakes": "DRI",
         "KDIGO Clinical Practice Guideline for Diabetes Management in CKD": "KDIGO diabetes and CKD",
         "AHA/ACC Guideline for the Prevention, Detection, Evaluation, and Management of High Blood Pressure in Adults": "AHA/ACC blood pressure",
         "ACC/AHA Guideline for the Prevention, Detection, Evaluation, and Management of High Blood Pressure in Adults": "ACC/AHA blood pressure",
         "AHA/ACC Guideline on Lifestyle Management to Reduce Cardiovascular Risk": "AHA/ACC lifestyle",
         "ACC/AHA Multisociety Guideline on the Management of Dyslipidemia": "ACC/AHA dyslipidaemia",
         "BHOF Clinician's Guide to Prevention and Treatment of Osteoporosis": "BHOF",
         "ACG Guidelines Update: Diagnosis and Management of Celiac Disease": "ACG coeliac",
         "AHA/ACC/HFSA Guideline for the Management of Heart Failure": "AHA/ACC/HFSA heart failure",
         "ACR Guideline for the Management of Gout": "ACR gout",
         "NIH Office of Dietary Supplements, Vitamin K Fact Sheet for Health Professionals": "NIH vitamin K fact sheet"}
out = ["\\begin{longtable}{@{}>{\\raggedright\\arraybackslash}p{0.11\\textwidth}>{\\raggedright\\arraybackslash}p{0.11\\textwidth}"
       ">{\\raggedright\\arraybackslash}p{0.18\\textwidth}>{\\raggedright\\arraybackslash}p{0.235\\textwidth}"
       ">{\\raggedright\\arraybackslash}p{0.12\\textwidth}l@{}}",
       "\\caption{Gold reference rows, combining step and verification status.}\\label{tab:gold}\\\\",
       "\\toprule ID & Scope & Rule & Source, version, statement & Step & Verified \\\\ \\midrule \\endfirsthead",
       "\\toprule ID & Scope & Rule & Source, version, statement & Step & Verified \\\\ \\midrule \\endhead",
       "\\bottomrule \\endfoot"]
for r in rows:
    rule = f"{r['nutrient_id'] or 'foods'} {r['sense']} {r['value']} {r['unit']} {r['basis']}".strip()
    if r["applies"]:
        rule += " (" + r["applies"].replace(";", "; ").replace("(", "( ").replace("( ", "(") + ")"
    if r["overrides"]:
        rule += f"; replaces {r['overrides']}"
    src = SHORT.get(r["source"], r["source"])
    out.append(" & ".join(tex(x) for x in [r["gold_id"], r["scope"].replace("+", " + "), rule,
                                            f"{src} ({r['version']}); {r['statement']}",
                                            r["procedure_step"], r["verified"]]) + " \\\\")
out.append("\\end{longtable}")
(Path(__file__).resolve().parents[1] / "generated" / "gold_table.tex").write_text("\n".join(out) + "\n", encoding="utf-8")
print(len(rows), "rows")
