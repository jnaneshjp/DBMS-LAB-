"""Turns docs/results/*.json into docs/results/results.md. It adds no numbers of its own."""
import json

from common import ROOT

R = ROOT / "docs" / "results"
E = json.loads((R / "evaluation.json").read_text(encoding="utf-8"))
S = json.loads((R / "speed.json").read_text(encoding="utf-8"))
pc = lambda x: "none" if x is None else f"{x * 100:.1f}%"
row = lambda name, which, x: (f"| {name} | {which} | {pc(x['precision'])} | {pc(x['recall_high'])} | {pc(x['recall_medium'])} | "
                              f"{x['f1']:.3f} | {x['innocent_high']} | {x['innocent_medium']} |")
HEAD = ["| Rings | Rules | Precision at HIGH | Recall at HIGH | Recall at MEDIUM or above | F1 | Innocent at HIGH | Innocent at MEDIUM or above |",
        "|---|---|---|---|---|---|---|---|"]
F, D, T = E["full"], E["diagnosis"], E["full"]["trace"]

out = ["# Results", "", f"Measured on {E['date']} on {E['cpu']}, with PostgreSQL 16 in Docker. All data is synthetic.", "",
       "## What the first rules missed", "",
       f"Standard rings, seed 42, {D['payments']:,} payments: {D['ring_high']} of {D['ring']} ring accounts were HIGH.", "",
       "| Below HIGH | Role | Score | Rules that fired |", "|---|---|---|---|"]
out += [f"| {m['accounts']} | {m['role']} | {m['score']} | {m['rules']} |" for m in D["missed"]]
out += ["", "## First rules and improved rules", "",
        f"{E['note']} Payments per dataset: {E['payments_per_dataset'][0]:,} to {E['payments_per_dataset'][1]:,}. "
        "The rules were not changed after these results.", "", *HEAD]
for r in E["rings"]:
    out += [row(r["name"], "First", r["first"]), row(r["name"], "Improved", r["improved"])]
out += ["", "### What still beats the improved rules", "", "| Rings | Accounts below HIGH | Role | Score | Rules that fired |", "|---|---|---|---|---|"]
for r in E["rings"]:
    out += [f"| {r['name']} | {m['accounts']} | {m['role']} | {m['score']} | {m['rules']} |" for m in r["still_missed"]]
out += ["", "## The full dataset", "", f"{F['accounts']:,} accounts, {F['payments']:,} payments, {T['rings']} standard rings, seed 42.", "", *HEAD,
        row("Full, standard", "First", F["first"]), row("Full, standard", "Improved", F["improved"]), "",
        f"`trace_funds` reached {T['accounts_reached']} of {T['ring_accounts']} ring accounts, and every account of "
        f"{T['rings_fully_reached']} of {T['rings']} rings. The rings withdrew ₹{T['withdrawn']:,.0f}, and the trace "
        f"marks ₹{T['withdrawn_traced']:,.0f} of it as stolen.", "",
        "## Speed", "", f"{S['note']} Indexes dropped for the slow side: {', '.join(S['indexes'])}.", "",
        "| Query | Without indexes | With indexes | Times faster |", "|---|---|---|---|"]
out += [f"| {q['name']} | {q['without']['ms']:,} ms, {q['without']['blocks']:,} blocks | {q['with']['ms']:,} ms, {q['with']['blocks']:,} blocks | {q['times_faster']:,} |"
        for q in S["queries"]]
P = S["posting"]
out += ["", f"Posting one payment, with detection and commit: median {P['median_ms']} ms, 95th percentile {P['p95_ms']} ms, over {P['payments']} payments."]
(R / "results.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print("Wrote docs/results/results.md")
