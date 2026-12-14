"""CLI entry point. Defaults and all verification commands are offline."""

import argparse
import json
import os
import sys
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent / "source"))

from execution import Ledger, collect, execute, plan, save_once, status
from project import DESIGN, DOMAINS, MODELS, ROOT, SEEDS, Archive, require, verify_files
from quality import evaluate
from report import export_results, paired_changes
from review import kit, summarize_ratings
from scoring import score, verify_scoring, versions
from statistics_v32 import analyze, verify_baseline
from workflow import atomic_json, digest, read_json
from writing import ROUTES, STYLES, Roles, flow, make_jobs


def show(data):
    print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))


def ledger(args):
    cap = getattr(args, "max_calls", 0)
    if args.command in ("run", "flow"):
        require(args.live and cap > 0, "Use --live and --max-calls for a paid run.")
    area = "custom" if args.command == "flow" else "experiments"
    return Ledger(ROOT / "local" / area, limit=cap, retry=getattr(args, "retry", False))


def branches(route):
    return ("cross", "style") if route == "both" else (route,)


def workdir(route, n):
    return ROOT / "experiments" / route / f"n{n:02d}"


def prepare(a, route, n):
    jobs = make_jobs(a, route, n)
    directory = workdir(route, n)
    info = plan(directory, jobs, n)
    preview = [
        j
        for j in jobs
        if (j["domain"], j["task_id"], j["model"], j["seed"])
        == (DOMAINS[0], a.ids[DOMAINS[0]][0], MODELS[0], SEEDS[0])
    ]
    save_once(directory / "example_requests.json", preview)
    return directory, jobs, info


def baseline(a, *, forms=False):
    stats = analyze(a, "baseline", 40)
    check = verify_baseline(stats)
    folder = ROOT / "analysis/baseline"
    pairs = []
    for k, row in a.ai.items():
        if k[-1] == "M":
            draft = a.ai[*k[:-1], "D"]
            pairs.append(
                dict(
                    row,
                    id=digest(["historical", k]),
                    source="D",
                    variant="M",
                    source_finish=draft["finish"],
                )
            )
    qc = evaluate(a, pairs)
    export_results(folder, stats, qc)
    atomic_json(folder / "results/quality.json", qc)
    atomic_json(folder / "results/paired_changes.json", list(paired_changes(a, pairs)))
    if forms:
        check["blind_kit"] = kit(a, pairs, folder / "review")
    return check


def verify(a, args):
    report = dict(
        files=verify_files(args.assets),
        versions=versions(),
        baseline=baseline(a),
        protocol=DESIGN["protocol_sha256"],
        reserved={d: len(DESIGN["reserve"][d]) for d in DOMAINS},
        incomplete_sources=[list(k) for k, r in a.ai.items() if r["finish"] != "stop"],
        plans={},
    )
    for n in (5, 40):
        info, seen = {}, set()
        for route in ROUTES:
            if route == "style" and n != 5:
                continue  # Both Style iterations used the same five questions per domain.
            directory, jobs, meta = prepare(a, route, n)
            hashes = {j["request_sha256"] for j in jobs}
            info[route] = dict(
                tasks=len(jobs),
                distinct_payloads=len(hashes),
                plan_sha256=digest(read_json(directory / "plan.json")),
            )
            if route == "empty":
                info[route]["new_after_cross"] = len(hashes - seen)
                require(len(hashes - seen) == (22 if n == 5 else 246), "Unexpected duplicate controls")
            seen.update(hashes)
        report["plans"][str(n)] = info
    if args.detectors:
        result = verify_scoring(a, args.device)
        atomic_json(ROOT / "verification/results/detectors.json", result)
        report["max_errors"] = {k: r["max_abs_error"] for k, r in result["detectors"].items()}
    atomic_json(ROOT / "verification/results/checks.json", report)
    show(report)


def custom(a, args):
    client = ledger(args)
    roles = Roles(**read_json(args.roles))
    d = args.domain
    require(1 <= args.index <= 40, "Use a baseline question index from 1 to 40")
    q = a.ids[d][args.index - 1]
    result = flow(
        a.questions[d][q]["question"],
        args.seed,
        roles,
        client.send,
        arm=args.arm,
        passages=a.evidence(d, q),
        style=args.style,
    )
    result.update(domain=d, task_id=q, roles=vars(roles))
    path = ROOT / "experiments/custom/results" / (digest(result) + ".json")
    save_once(path, result)
    show(
        dict(path=path.relative_to(ROOT).as_posix(), calls=client.attempts, answer=result["final_text"])
    )


def process(a, args):
    if args.command == "ratings" and args.route == "baseline":
        require(not args.rest35, "Use --rest35 with --route cross only.")
        result = summarize_ratings(ROOT / "analysis/baseline/review", args.file)
        show(dict(mode=result["mode"], groups=len(result["groups"])))
        return
    if args.command == "ratings" and args.rest35:
        require(args.route == "cross", "Use --rest35 with --route cross only.")
        folder = ROOT / "experiments/cross/rest35/review"
        result = summarize_ratings(folder, args.file)
        show(dict(cohort="rest35", mode=result["mode"], groups=len(result["groups"])))
        return
    client = ledger(args)
    prepared = [prepare(a, r, args.n) for r in branches(args.route)]
    for directory, jobs, meta in prepared:
        route = meta["route"]
        if args.command == "plan":
            show(meta)
        elif args.command == "status":
            show(dict(route=route, **status(jobs, client)))
        elif args.command == "run":
            execute(jobs, client)
            show(dict(route=route, **status(jobs, client)))
        elif args.command == "ratings":
            result = summarize_ratings(directory / "review", args.file)
            show(dict(mode=result["mode"], groups=len(result["groups"])))
        else:
            records = collect(jobs, client)
            qc = evaluate(a, records)
            atomic_json(directory / "results/quality.json", qc)
            if args.forms:
                kit(a, records, directory / "review")
            if args.command == "evaluate":
                scored = score(a, records, directory / "results", args.device)
                stats = analyze(a, route, args.n, scored)
                stats.update(
                    plan_sha256=digest(read_json(directory / "plan.json")),
                    scored_sha256=digest(scored),
                    versions=versions(),
                    device=args.device,
                )
                export_results(directory, stats, qc, scored, a)
            show(dict(route=route, records=len(records), directory=directory.relative_to(ROOT).as_posix()))
    if args.command == "run":
        show(dict(submitted=client.attempts, reused=client.hits))


def payment(parser):
    parser.add_argument("--live", required=True, action="store_true", help="允许向百炼提交生成请求")
    parser.add_argument("--max-calls", type=int, required=True, help="本次运行新增 HTTP 请求上限")
    parser.add_argument(
        "--retry", action="store_true", help="明确重试上次未确认或失败的请求，可能再次计费"
    )


def device(parser):
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")


def cli():
    parser = argparse.ArgumentParser(description="AI Text Detection v32 · Harness 扩展研究")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("verify", help="复算基线，检查小试及全量清单")
    p.add_argument("--assets", action="store_true", help="核对模型、语料和辅助文件哈希")
    p.add_argument("--detectors", action="store_true", help="逐条复原检测视图并用六个模型重评控制样本")
    device(p)
    p = commands.add_parser("baseline", help="复算 96 组指标、144 个配对区间并输出 HTML")
    p.add_argument("--forms", action="store_true", help="额外导出空白表单")
    for name, help_text in [
        ("plan", "冻结离线清单与示例请求"),
        ("status", "查看已完成和待生成任务"),
        ("run", "付费生成，按请求断点续跑"),
        ("quality", "生成全文质量检查"),
        ("evaluate", "生成质量检查、本地检测分数和统计报告"),
        ("ratings", "汇总一套已完成的盲评"),
    ]:
        p = commands.add_parser(name, help=help_text)
        p.add_argument(
            "--route",
            choices=(*ROUTES, "baseline") if name == "ratings" else (*ROUTES, "both"),
            default=None if name == "ratings" else "both",
            required=name == "ratings",
        )
        p.add_argument("--n", type=int, default=5, help="每域题数，默认 5，最大 40")
        if name == "run":
            payment(p)
        if name in ("quality", "evaluate"):
            p.add_argument("--forms", action="store_true", help="额外导出空白表单")
        if name == "evaluate":
            device(p)
        if name == "ratings":
            p.add_argument("--file", type=Path, required=True)
            p.add_argument("--rest35", action="store_true", help="交叉修订第 6 至 40 题的盲评套件")
    p = commands.add_parser("flow", help="按五角色配置运行一条自定义写作链")
    payment(p)
    p.add_argument("--roles", type=Path, default=ROOT / "experiments/roles.json")
    p.add_argument("--domain", choices=DOMAINS, default="ASQA")
    p.add_argument("--index", type=int, default=1)
    p.add_argument("--seed", type=int, choices=SEEDS, default=SEEDS[0])
    p.add_argument("--arm", choices=["D", "R", "S", "M", "RS", "RM", "SM", "RSM"], default="M")
    p.add_argument("--style", choices=STYLES)
    return parser.parse_args()


def main():
    args = cli()
    a = Archive()
    if args.command == "verify":
        verify(a, args)
    elif args.command == "baseline":
        show(baseline(a, forms=args.forms))
    elif args.command == "flow":
        custom(a, args)
    else:
        process(a, args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError) as e:
        raise SystemExit(str(e))
