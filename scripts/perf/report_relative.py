"""Render the retained paired measurements; incomplete scenes always say INCONCLUSIVE."""
import argparse
import json
from pathlib import Path

from run_relative import SCENES


def number(v, places=3):
    return "—" if v is None else f"{v:.{places}f}"


def render(out):
    print("| Comparison | Workload | Valid pairs / 5 | Metric | Median A / B | Paired changes (%) | Median change | Range (spread), pp | Verdict |")
    print("|---|---|---:|---|---:|---|---:|---:|---|")
    groups = [("AA","f0-forced")] + [("AB",s) for s in SCENES]
    for stage,scene in groups:
        path=out/f"{stage}-{scene}"/"summary.json"
        result=json.loads(path.read_text()) if path.exists() else {"qualified":0}
        metrics=[(k,v) for k,v in result.items() if k!="qualified"]
        if not metrics:
            print(f"| {stage} | {scene} | 0 | — | — | — | — | — | INCONCLUSIVE |")
        for name,v in metrics:
            c=v["changes_pct"]
            print(f"| {stage} | {scene} | {result['qualified']} | {name} | "
                  f"{number(v['A']['median'],7)} / {number(v['B']['median'],7)} | "
                  f"{', '.join(number(x,2) for x in c['values'])} | {c['median']:.2f}% | "
                  f"{c['minimum']:.2f}…{c['maximum']:.2f} ({c['spread']:.2f}) | {v['verdict']} |")
    print("\n| Comparison / workload / pair.try | Order | Outcome | Preflight background (% of one core) | Thermal |")
    print("|---|---|---|---|---|")
    for stage,scene in groups:
        path=out/f"{stage}-{scene}"/"pairs.json"
        if not path.exists(): continue
        for p in json.loads(path.read_text()):
            pre=' / '.join(f"{x.get('arm','')} {number(x['one_core_percent'],2)}".strip() for x in p["preflight"]) or "—"
            thermal=p["thermal"][-1].replace("\n"," / ") if p["thermal"] else "See reason"
            print(f"| {stage} {scene} {p['slot']}.{p['attempt']} | {p['order']} | "
                  f"{p.get('reason','qualified')} | {pre} | {thermal} |")
    print("\n| Comparison / workload / pair.try | Arm | Seconds | Ops / draws / attempts / presents | "
          "App user / system s | Process CPU ms/op | Latency median / p95 ms (samples) | Background / WindowServer / kernel_task % | Config SHA-256 |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---|")
    for stage,scene in groups:
        path=out/f"{stage}-{scene}"/"pairs.json"
        if not path.exists(): continue
        for p in json.loads(path.read_text()):
            for arm,r in p["arms"].items():
                latency=r.get("display_latency",{})
                med=r.get("operation_median_ms",latency.get("median_ms"))
                high=r.get("operation_p95_ms",latency.get("p95_ms"))
                n=latency.get("samples",r["operations"])
                v=r["process_s_per_op"]
                load=" / ".join(number(r["load"][x],2) for x in ("one_core_percent","window_server_one_core_percent","kernel_task_one_core_percent"))
                print(f"| {stage} {scene} {p['slot']}.{p['attempt']} | {arm} | {r['elapsed_s']:.4f} | "
                      f"{r['operations']} / {r['frames']} / {r['attempts']} / {r['presents']} | "
                      f"{r['user_s']:.4f} / {r['system_s']:.4f} | {number(1000*v if v is not None else None)} | "
                      f"{number(med)} / {number(high)} ({n}) | {load} | {r.get('config',{}).get('sha256','not recorded')} |")
    first=out/"AA-f0-forced/pairs.json"
    if first.exists():
        samples=[s for p in json.loads(first.read_text()) for s in p["preflight"]]
        if samples:
            print("\nTop five background processes during the first 10 s sample, in percent of one core.\n")
            for cpu,pid,name in samples[0]["top5"]:
                print(f"- {Path(name).name} (PID {pid}), {cpu:.2f}%")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results",type=Path)
    render(parser.parse_args().results)
