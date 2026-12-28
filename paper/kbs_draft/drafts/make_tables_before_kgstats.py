"""Write generated/*.tex (tables and number macros) from results/*/runs.csv.

Every number quoted in the Results section is a macro defined here, so text, tables and the run
files cannot drift apart. Run from the repository root:  python paper/kbs_draft/tools/make_tables.py
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from kgdiet.experiment import read_csv  # noqa: E402
from kgdiet.stats import bootstrap_ci, holm, mcnemar_exact, wilcoxon  # noqa: E402

GEN = Path(__file__).resolve().parents[1] / "generated"
GEN.mkdir(exist_ok=True)
# v6 results (results_v6/) are the current, complete run; results/ is the stale v5 output.
RES = ROOT / "results_v6"
PROFILES = ROOT / "profiles" / "v6"
ORDER = ["nutrient_table", "flat_table", "kg_no_hierarchy", "kg_no_context", "kg_full", "strict_milp"]
NAME = {"nutrient_table": "\\texttt{nutrient\\_table}", "flat_table": "\\texttt{flat\\_table}",
        "kg_no_hierarchy": "\\texttt{kg\\_no\\_closure}", "kg_no_context": "\\texttt{kg\\_no\\_conditions}",
        "kg_full": "\\texttt{kg\\_full}", "strict_milp": "\\texttt{strict}"}
MAC = {"nutrient_table": "Nut", "flat_table": "Flat", "kg_no_hierarchy": "NoClos", "kg_no_context": "NoCond",
       "kg_full": "Full", "strict_milp": "Strict"}
macros: dict[str, str] = {}


DIGITS = {"0": "Zero", "1": "One", "2": "Two", "3": "Three", "4": "Four", "5": "Five", "6": "Six",
          "7": "Seven", "8": "Eight", "9": "Nine"}


def m(name: str, value) -> None:
    """Register a macro; digits and hyphens are spelled out (TeX control words are letters only)."""
    clean = "".join(DIGITS.get(ch, ch) for ch in name if ch != "-")
    macros[clean] = str(value)


def pct(x: float, d: int = 1) -> str:
    return f"{100 * x:.{d}f}"


def fmt_p(p: float) -> str:
    return "$<$0.001" if p < 0.001 else f"{p:.3f}"


def key(r):
    return (r["seed"], r["profile"])


def med(v):
    v = sorted(v)
    return v[len(v) // 2] if v else float("nan")


def ladder() -> None:
    rows = read_csv(RES / "ladder" / "runs.csv")
    ref = {key(r): r for r in rows if r["system"] == "kg_full"}
    feas_n = sum(1 for r in ref.values() if not r["expect_infeasible"])
    m("nProfiles", len(ref))
    m("nFeasible", feas_n)
    m("nConflict", len(ref) - feas_n)
    lines, pvals, bc = [], {}, {}
    stats = {}
    for s in ORDER:
        rs = [r for r in rows if r["system"] == s]
        feas = [r for r in rs if not r["expect_infeasible"] and r["planned"]]
        nop = [r for r in rs if not r["expect_infeasible"] and not r["planned"]]
        ci = bootstrap_ci([r["svr_ext"] for r in feas], n_boot=10_000)
        fams = {f: sum(r[f"viol_{f}_ext"] for r in feas) for f in ("allergy", "diet", "drug", "condition")}
        f1 = [r["rule_f1_ext"] for r in rs if r.get("rule_f1_ext") is not None and not r["expect_infeasible"]]
        prec = [r["rule_p_ext"] for r in rs if r.get("rule_p_ext") is not None and not r["expect_infeasible"]]
        rec = [r["rule_r_ext"] for r in rs if r.get("rule_r_ext") is not None and not r["expect_infeasible"]]
        det = sum(bool(r["detection_correct"]) for r in rs)
        stats[s] = dict(n=len(feas), ci=ci, fams=fams, f1=sum(f1) / len(f1) if f1 else float("nan"),
                        prec=sum(prec) / len(prec) if prec else float("nan"),
                        rec=sum(rec) / len(rec) if rec else float("nan"), det=det, ndet=len(rs),
                        short=sum(r["shortfall"] for r in feas) / len(feas) if feas else float("nan"),
                        cost=sum(r["cost"] for r in feas) / len(feas) if feas else float("nan"),
                        foods=sum(r["n_foods"] for r in feas) / len(feas) if feas else float("nan"),
                        ms=med([r["solve_ms"] for r in rs]), nop=len(nop),
                        energy=sum(bool(r["energy_ok"]) for r in feas), ul=sum(r["ul_violations"] for r in feas),
                        excl=med([r["n_exclusions"] for r in rs if not r["expect_infeasible"]]))
        if s != "kg_full":
            pairs = [r for r in feas if key(r) in ref and ref[key(r)]["planned"]]
            b = sum(1 for r in pairs if r["svr_ext"] and not ref[key(r)]["svr_ext"])
            c = sum(1 for r in pairs if not r["svr_ext"] and ref[key(r)]["svr_ext"])
            pvals[s] = mcnemar_exact(b, c)
            bc[s] = (b, c)
    adj = holm({s: p for s, p in pvals.items() if s != "strict_milp"})
    for s in ORDER:
        st = stats[s]
        mm = MAC[s]
        mv, lo, hi = st["ci"]
        m(f"svr{mm}", pct(mv))
        m(f"svr{mm}CI", f"{pct(lo)}--{pct(hi)}")
        m(f"n{mm}", st["n"])
        m(f"fone{mm}", f"{st['f1']:.3f}")
        m(f"prec{mm}", f"{st['prec']:.3f}")
        m(f"rec{mm}", f"{st['rec']:.3f}")
        m(f"short{mm}", pct(st["short"]))
        m(f"cost{mm}", f"{st['cost']:.2f}")
        m(f"foods{mm}", f"{st['foods']:.1f}")
        m(f"nop{mm}", st["nop"])
        m(f"det{mm}", st["det"])
        m(f"ms{mm}", f"{st['ms']:.0f}")
        m(f"energy{mm}", st["energy"])
        m(f"ul{mm}", st["ul"])
        for f, v in st["fams"].items():
            m(f"fam{f.capitalize()}{mm}", v)
        if s in bc:
            m(f"b{mm}", bc[s][0])
            m(f"c{mm}", bc[s][1])
        if s in adj:
            m(f"p{mm}", fmt_p(adj[s]))
        fam = " & ".join(str(st["fams"][f]) for f in ("allergy", "diet", "drug", "condition"))
        p = fmt_p(adj[s]) if s in adj else "--"
        b_c = f"{bc[s][0]}/{bc[s][1]}" if s in bc else "--"
        f1 = f"{st['f1']:.3f}" if not math.isnan(st["f1"]) else "--"
        lines.append(f"{NAME[s]} & {st['n']} & {pct(mv)} [{pct(lo)}, {pct(hi)}] & {b_c} & {p} & {fam} & {f1} & "
                     f"{pct(st['short'])} & {st['cost']:.2f} & {st['nop']} \\\\")
    (GEN / "tab_ladder.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # tiers
    tl = []
    for s in ORDER[:5]:
        cells = []
        for t in ("T1", "T2", "T3"):
            rs = [r for r in rows if r["system"] == s and r["tier"] == t and not r["expect_infeasible"] and r["planned"]]
            cells.append(f"{pct(sum(r['svr_ext'] for r in rs) / len(rs), 0)}" if rs else "--")
        tl.append(f"{NAME[s]} & " + " & ".join(cells) + " \\\\")
    (GEN / "tab_tiers.tex").write_text("\n".join(tl) + "\n", encoding="utf-8")

    # continuous outcomes vs kg_full (Wilcoxon, Holm over the four comparisons per metric)
    for metric, short in (("shortfall", "Short"), ("cost", "Cost"), ("n_foods", "Foods")):
        ps = {}
        for s in ORDER[:4]:
            ra = {key(r): r for r in rows if r["system"] == s and r["planned"] and not r["expect_infeasible"]}
            rb = {key(r): r for r in rows if r["system"] == "kg_full" and r["planned"] and not r["expect_infeasible"]}
            ks = sorted(set(ra) & set(rb))
            p, n = wilcoxon([float(ra[k][metric]) for k in ks], [float(rb[k][metric]) for k in ks])
            ps[s] = p
            ma = sum(float(ra[k][metric]) for k in ks) / len(ks)
            mb = sum(float(rb[k][metric]) for k in ks) / len(ks)
            if metric == "shortfall":
                ma, mb = 100 * ma, 100 * mb
            m(f"pm{short}{MAC[s]}", f"{ma:.2f}")
            m(f"pmFull{short}{MAC[s]}", f"{mb:.2f}")
            m(f"pn{short}{MAC[s]}", len(ks))
        for s, p in holm(ps).items():
            m(f"w{short}{MAC[s]}", fmt_p(p))

    # conflicts
    cl = []
    for s in ("kg_full", "flat_table", "kg_no_context", "strict_milp"):
        for t in ("T4", "T4-G", "T4-S"):
            rs = [r for r in rows if r["system"] == s and r["tier"] == t]
            if not rs:
                continue
            fl = sum(bool(r["flagged_infeasible"]) for r in rs)
            rel = [r for r in rs if r["status"] == "infeasible_relaxed"]

            def rate(k):
                v = [r[k] for r in rel if r.get(k) is not None]
                return (sum(map(bool, v)), len(v))
            mn, ex, pr, inj = rate("mcs_minimum"), rate("mcs_exact"), rate("mcs_preferred"), rate("injected_recall")
            size = sum(r["mcs_size"] for r in rel) / len(rel) if rel else float("nan")
            tag = MAC[s] + t.replace("-", "")
            m(f"fl{tag}", fl)
            m(f"n{tag}", len(rs))
            m(f"min{tag}", mn[0])
            m(f"exact{tag}", ex[0])
            m(f"pref{tag}", pr[0])
            m(f"inj{tag}", inj[0])
            m(f"injn{tag}", inj[1])
            m(f"size{tag}", f"{size:.2f}" if not math.isnan(size) else "--")
            m(f"rel{tag}", len(rel))
            cl.append(f"{NAME[s]} & {t} & {len(rs)} & {fl} & {len(rel)} & {mn[0]}/{mn[1]} & {ex[0]}/{ex[1]} & "
                      f"{pr[0]}/{pr[1]} & " + (f"{inj[0]}/{inj[1]}" if inj[1] else "--") +
                      f" & {size:.2f} \\\\" if not math.isnan(size) else
                      f"{NAME[s]} & {t} & {len(rs)} & {fl} & 0 & -- & -- & -- & -- & -- \\\\")
    (GEN / "tab_conflicts.tex").write_text("\n".join(cl) + "\n", encoding="utf-8")
    fa = [r for r in rows if r["system"] == "kg_full" and not r["expect_infeasible"]]
    m("falseAlarms", sum(bool(r["flagged_infeasible"]) for r in fa))
    full = [r for r in rows if r["system"] == "kg_full"]
    m("medCompileMs", f"{med([r['compile_ms'] for r in full]):.1f}")
    m("maxCompileMs", f"{max(r['compile_ms'] for r in full):.1f}")
    m("medSolveFull", f"{med([r['solve_ms'] for r in full]) / 1000:.1f}")
    m("provenFull", sum(bool(r["proven_optimal"]) for r in full))
    m("costRise", pct(stats["kg_full"]["cost"] / stats["nutrient_table"]["cost"] - 1, 0))
    for s_ in ORDER:
        rs_ = [r for r in rows if r["system"] == s_]
        m(f"proven{MAC[s_]}", sum(bool(r["proven_optimal"]) for r in rs_))
        for st_ in ("1", "2", "3"):   # per-stage proof (runs from 15 Dec 2026 on)
            v_ = [r.get(f"proven{st_}") for r in rs_ if r["status"] in ("optimal", "infeasible_relaxed")]
            if any(x is not None and x != "" for x in v_):
                m(f"proven{MAC[s_]}Stage{st_}", sum(bool(x) for x in v_))
        m(f"pninety{MAC[s_]}", f"{sorted(r['solve_ms'] for r in rs_)[int(0.9 * len(rs_))] / 1000:.1f}")
        m(f"maxMs{MAC[s_]}", f"{max(r['solve_ms'] for r in rs_) / 1000:.1f}")
    nc_ = [r for r in rows if r["system"] == "kg_no_context" and not r["expect_infeasible"] and r["planned"]]
    m("precNoCondCount", sum(1 for r in nc_ if r.get("rule_p_ext") is not None and r["rule_p_ext"] < 1))
    ts_ = [r for r in rows if r["system"] == "flat_table" and r["tier"] == "T4-S" and r["status"] == "optimal"]
    m("tsPlannedFlat", len(ts_))
    m("tsViolFlat", sum(1 for r in ts_ if r["viol_ext"]))
    for s_ in ORDER:
        fe_ = [r for r in rows if r["system"] == s_ and not r["expect_infeasible"]]
        m(f"falseAlarm{MAC[s_]}", sum(bool(r["flagged_infeasible"]) for r in fe_))
    import json as _json
    # v6 profiles are a flat folder (single implicit seed), unlike v5's seed1/seed2/seed3 layout.
    dial_ids = {_p.stem for _p in PROFILES.glob("*.json")
                if "dialysis" in _json.loads(_p.read_text(encoding="utf-8")).get("conditions", [])}
    def _isdial(r):
        return r["profile"] in dial_ids
    m("nDialysis", sum(1 for r in rows if r["system"] == "kg_full" and not r["expect_infeasible"] and _isdial(r)))
    for s_ in ORDER:
        rs_ = [r for r in rows if r["system"] == s_ and not r["expect_infeasible"] and _isdial(r)]
        m(f"dialFlag{MAC[s_]}", sum(bool(r["flagged_infeasible"]) for r in rs_))
        m(f"dialViol{MAC[s_]}", sum(1 for r in rs_ if r["planned"] and r["svr_ext"]))
        m(f"dialPlanned{MAC[s_]}", sum(1 for r in rs_ if r["planned"]))
    m("nAll", len([r for r in rows if r["system"] == "kg_full"]))
    m("unverifiedProfiles", sum(1 for r in full if r.get("unverified_gold_rows")))
    m("medVars", med([r["n_vars"] for r in full if r.get("n_vars")]))
    m("medRows", med([r["n_model_rows"] for r in full if r.get("n_model_rows")]))
    # per seed
    sl = []
    for seed in sorted({r["seed"] for r in rows}):
        cells = []
        for s in ("nutrient_table", "flat_table", "kg_no_hierarchy", "kg_no_context", "kg_full"):
            rs = [r for r in rows if r["system"] == s and r["seed"] == seed and not r["expect_infeasible"] and r["planned"]]
            cells.append(pct(sum(r["svr_ext"] for r in rs) / len(rs)))
        sl.append(f"{seed} & " + " & ".join(cells) + " \\\\")
    (GEN / "tab_seeds.tex").write_text("\n".join(sl) + "\n", encoding="utf-8")


def solvers() -> None:
    path = RES / "solvers" / "runs.csv"
    if not path.exists():
        return
    rows = read_csv(path)
    svs = ["highs", "cbc", "cpsat", "jaya"]
    by = {sv: {r["profile"]: r for r in rows if r["solver"] == sv} for sv in svs}
    ref = by["highs"]
    keys = sorted(ref)
    feas = [k for k in keys if not ref[k]["expect_infeasible"]]
    rel = [k for k in keys if ref[k]["status"] == "infeasible_relaxed"]
    out = []
    labels = {"highs": "HiGHS", "cbc": "CBC", "cpsat": "CP-SAT", "jaya": "Jaya"}
    for sv in svs:
        d = by[sv]
        planned = [k for k in feas if k in d and d[k]["planned"]]
        viol = sum(d[k]["svr_ext"] for k in planned)
        same = sum(d[k]["status"] == ref[k]["status"] for k in keys if k in d)
        sameq = sum(d[k]["correction_set"] == ref[k]["correction_set"] for k in rel if k in d)
        both = [k for k in keys if k in d and d[k]["status"] == ref[k]["status"] == "optimal"
                and d[k]["phi1"] is not None and ref[k]["phi1"] is not None]
        eq = sum(abs(d[k]["phi1"] - ref[k]["phi1"]) <= 1e-3 + 0.01 * abs(ref[k]["phi1"]) for k in both)
        dphi = (sum(d[k]["phi1"] - ref[k]["phi1"] for k in both) / len(both)) if both else float("nan")
        # a heuristic proves nothing: only plans of an exact back end count (Jaya's "infeasible" is not a proof)
        proven = sum(bool(d[k]["proven_optimal"]) for k in keys
                     if k in d and d[k]["status"] in ("optimal", "infeasible_relaxed") and sv != "jaya")
        tms = sorted(d[k]["solve_ms"] / 1000 for k in keys if k in d)
        p90 = tms[int(0.9 * (len(tms) - 1))] if tms else float("nan")
        cost = sum(d[k]["cost"] for k in planned) / len(planned) if planned else float("nan")
        mac = labels[sv].replace("-", "")
        m(f"sv{mac}Planned", len(planned))
        m(f"sv{mac}Viol", viol)
        m(f"sv{mac}Same", same)
        m(f"sv{mac}SameQ", sameq)
        m(f"sv{mac}PhiEq", eq)
        m(f"sv{mac}PhiN", len(both))
        m(f"sv{mac}Proven", proven)
        m(f"sv{mac}Med", f"{med(tms):.1f}")
        m(f"sv{mac}Pninety", f"{p90:.1f}")
        m(f"sv{mac}Cost", f"{cost:.2f}")
        m(f"sv{mac}Dphi", f"{dphi:.3f}" if not math.isnan(dphi) else "--")
        m(f"sv{mac}Energy", sum(not d[k]["energy_ok"] for k in planned))
        inf = [k for k in keys if ref[k]["expect_infeasible"]]
        flag = sum(bool(d[k]["flagged_infeasible"]) for k in inf if k in d)
        mcs = sum(bool(d[k]["mcs_exact"]) for k in rel if k in d)
        nop = sum(1 for k in feas if k in d and not d[k]["planned"])
        m(f"sv{mac}Flag", flag)
        m(f"sv{mac}Mcs", mcs)
        m(f"sv{mac}Nop", nop)
        m("svInfeasible", len(inf))
        out.append(f"{labels[sv]} & {len(planned)}/{len(feas)} & {viol} & {flag}/{len(inf)} & {same}/{len(keys)} & "
                   f"{mcs}/{len(rel)} & {sameq}/{len(rel)} & {eq}/{len(both)} & " + (f"{dphi:.3f}" if not math.isnan(dphi) else "--") +
                   f" & {proven} & {med(tms):.1f} & {p90:.1f} & {cost:.2f} \\\\")
    # agreement where both runs are proven, and proof per stage (proven1-3 exist for runs from 15 Dec 2026 on)
    stage_cols = all(f"proven{i}" in rows[0] for i in (1, 2, 3))

    def prov(r):
        if stage_cols:
            return bool(r["proven1"]) and (bool(r["proven2"]) or r["proven2"] is None)
        return bool(r["proven_optimal"])
    pl = []
    for sv in svs:
        d = by[sv]
        both = [k for k in keys if k in d and d[k]["status"] == ref[k]["status"] == "optimal" and sv != "jaya"
                and d[k]["phi1"] is not None and ref[k]["phi1"] is not None and prov(d[k]) and prov(ref[k])]
        eq = sum(abs(d[k]["phi1"] - ref[k]["phi1"]) <= 1e-3 + 0.01 * abs(ref[k]["phi1"]) for k in both)
        mac = labels[sv].replace("-", "")
        m(f"sv{mac}PhiEqProven", eq)
        m(f"sv{mac}PhiNProven", len(both))
        cells = []
        for st in ("1", "2", "3"):
            if stage_cols and sv != "jaya":
                runs = [d[k] for k in keys if k in d and d[k]["status"] in ("optimal", "infeasible_relaxed")]
                n_ok = sum(bool(r[f"proven{st}"]) for r in runs)
                m(f"sv{mac}ProvenStage{st}", n_ok)
                cells.append(f"{n_ok}/{len(runs)}")
            else:
                cells.append("--")
        pl.append(f"{labels[sv]} & " + " & ".join(cells) + (f" & {eq}/{len(both)}" if sv != "jaya" else " & --") + " \\\\")
    (GEN / "tab_solvers_proof.tex").write_text("\n".join(pl) + "\n", encoding="utf-8")
    m("svProfiles", len(keys))
    m("svFeasible", len(feas))
    m("svRelaxed", len(rel))
    (GEN / "tab_solvers.tex").write_text("\n".join(out) + "\n", encoding="utf-8")


def scale() -> None:
    path = RES / "scale" / "runs.csv"
    if not path.exists():
        return
    rows = read_csv(path)
    out = []
    for pool, solver in dict.fromkeys((r["pool"], r.get("solver", "highs")) for r in rows):
        rs = [r for r in rows if r["pool"] == pool and r.get("solver", "highs") == solver]
        lab = {"highs": "HiGHS", "cpsat": "CP-SAT"}[solver]
        n = rs[0]["n_foods_pool"]
        cm = med([r["compile_ms"] for r in rs])
        sm = med([r["solve_ms"] for r in rs]) / 1000
        mx = max(r["solve_ms"] for r in rs) / 1000
        pv = sum(bool(r["proven_optimal"]) for r in rs)
        pl = sum(r["status"] in ("optimal", "infeasible_relaxed") for r in rs)
        vars_ = med([r["n_model_vars"] for r in rs if r.get("n_model_vars")])
        out.append(f"{n:,} & {lab} & {cm:.1f} & {vars_} & {sm:.1f} & {mx:.1f} & {pv}/{len(rs)} & {pl}/{len(rs)} \\\\")
        tag = f"{pool}{lab.replace('-', '')}"
        m(f"sc{tag.replace('n', 'N', 1) if tag[0] == 'n' else tag}Med", f"{sm:.1f}")
        m(f"sc{tag.replace('n', 'N', 1) if tag[0] == 'n' else tag}Comp", f"{cm:.1f}")
        m(f"sc{tag.replace('n', 'N', 1) if tag[0] == 'n' else tag}Planned", pl)
        m(f"sc{tag.replace('n', 'N', 1) if tag[0] == 'n' else tag}Proven", pv)
        if any(r.get("proven1") is not None for r in rs):   # adequacy stage proven (runs from 15 Dec 2026 on)
            m(f"sc{tag.replace('n', 'N', 1) if tag[0] == 'n' else tag}ProvenOne", sum(bool(r.get("proven1")) for r in rs))
    (GEN / "tab_scale.tex").write_text("\n".join(out) + "\n", encoding="utf-8")


def sensitivity() -> None:
    path = RES / "sensitivity" / "runs.csv"
    if not path.exists():
        return
    rows = read_csv(path)
    from kgdiet.experiment import load_profiles
    from kgdiet.kg import KG
    from kgdiet.spec import UserSpec
    kg = KG.load()
    pref = {p["id"]: {f.split(":", 1)[1] for f in UserSpec.from_dict(p).resolve(kg).preferred_ids}
            for p in load_profiles(PROFILES) if p.get("preferred_foods")}
    out = []
    for st in dict.fromkeys(r["setting"] for r in rows):
        rs = [r for r in rows if r["setting"] == st and r["planned"]]
        used = sum(len(pref.get(r["profile"], set()) & set(json.loads(r["servings"]))) for r in rs) / len(rs)
        obj, d, w = st.split()
        lab = (f"weighted, $w={w[2:]}$" if obj == "weighted" else f"lexicographic, $\\delta={d[2:]}$")
        out.append(f"{lab} & {len(rs)} & {sum(r['svr_ext'] for r in rs)} & {pct(sum(r['shortfall'] for r in rs) / len(rs), 2)}"
                   f" & {used:.2f} & {sum(r['cost'] for r in rs) / len(rs):.2f} \\\\")
        key = ("W" + w[2:] if obj == "weighted" else "Lex" + d[2:]).replace(".", "p")
        m(f"sens{key}Short", pct(sum(r['shortfall'] for r in rs) / len(rs), 2))
        m(f"sens{key}Pref", f"{used:.2f}")
        m(f"sens{key}Cost", f"{sum(r['cost'] for r in rs) / len(rs):.2f}")
    m("sensN", len([r for r in rows if r["setting"] == rows[0]["setting"]]))
    (GEN / "tab_sensitivity.tex").write_text("\n".join(out) + "\n", encoding="utf-8")


def pareto() -> None:
    path = RES / "pareto" / "frontier.csv"
    if not path.exists():
        return
    rows = read_csv(path)
    for pid, tag in (("v6_frontier_t2dm_ckd3", "DmCkd"), ("v6_011_T2", "Dial"), ("v6_052_T3", "Vegan"),
                     ("v6_005_T1", "Preg")):
        allp = sorted((r for r in rows if r["profile"] == pid), key=lambda r: (r["cost"], r["phi1"]))
        # keep only non-dominated points: a point stays if it improves adequacy over every cheaper point
        # (points ended at the time limit can be beaten by a cheaper proven point; those are not frontier points)
        rs, best = [], float("inf")
        for r in allp:
            if r["phi1"] < best - 1e-6:
                rs.append(r)
                best = r["phi1"]
        if rs:
            m(f"par{tag}Points", len(rs))
            m(f"par{tag}Dropped", len(allp) - len(rs))
            m(f"par{tag}Proven", sum(bool(r["proven"]) for r in rs))
            m(f"par{tag}CostLo", f"{rs[0]['cost']:.2f}")
            m(f"par{tag}CostHi", f"{rs[-1]['cost']:.2f}")
            m(f"par{tag}PhiLo", f"{rs[0]['phi1']:.2f}")
            m(f"par{tag}PhiHi", f"{rs[-1]['phi1']:.2f}")


def recheck() -> None:
    path = RES / "recheck.txt"
    if path.exists():
        last = [ln for ln in path.read_text().splitlines() if ln.startswith("TOTAL")]
        if last:
            a, b = last[0].split(":")[1].strip().split("/")
            m("recheckAgree", a)
            m("recheckTotal", b)


def gold() -> None:
    rows = list(csv.DictReader(open(ROOT / "data" / "gold" / "gold_reference.csv", encoding="utf-8")))
    m("goldRows", len(rows))
    m("goldVerified", sum(r["verified"] == "yes" for r in rows))
    m("goldValues", sum(r["verified"] == "values-confirmed" for r in rows))
    m("goldSecondary", sum(r["verified"] == "secondary" for r in rows))
    m("goldDerived", sum(r["verified"] == "derived" for r in rows))
    m("goldNumeric", sum(r["sense"] in ("min", "max", "range") for r in rows))


def main() -> None:
    gold()
    ladder()
    solvers()
    scale()
    sensitivity()
    pareto()
    recheck()
    txt = "% generated by tools/make_tables.py; do not edit\n" + "\n".join(
        f"\\newcommand{{\\r{k[0].upper() + k[1:]}}}{{{v}}}" for k, v in sorted(macros.items())) + "\n"
    (GEN / "numbers.tex").write_text(txt, encoding="utf-8")
    print(f"{len(macros)} macros -> {GEN / 'numbers.tex'}")


if __name__ == "__main__":
    main()
