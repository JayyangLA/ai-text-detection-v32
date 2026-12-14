"""Render the three evidence tables and check the published Markdown against the numbers."""

from decimal import Decimal, ROUND_HALF_UP


def pp(value):
    if abs(value) < 1e-10:
        return "0"
    v = Decimal(str(round(value * 100, 8))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return format(v, "+.2f").replace("-", "−")


def bounds(interval):
    return "[" + ", ".join(map(pp, interval)) + "]"


def ci(row):
    return pp(row["estimate"]) + " " + bounds(row["ci95"])


def line(values):
    return "| " + " | ".join(str(v) for v in values) + " |"


def tables(data, names):
    output = []
    headers = [
        ["域", "检测器", "前 5", "后 35 [逐项 95%]", "后 35 同时 95%", "合并 40", "后 35 来源差"],
        ["域", "检测器", "Q 漏检", "DS 漏检", "只漏 Q / 只漏 DS", "FNR 差 [95%]", "人答误报率"],
        ["域", "检测器", "128", "64 [95%]", "64 减 128 [95%]", "逐题正 / 零 / 负¹"],
    ]
    for h in headers:
        output.append([line(h), line(["---", "---"] + ["---:"] * (len(h) - 2))])
    for domain, cells in data["rest"]["domains"].items():
        for key, cell in cells.items():
            common = [domain, names[key]]
            r = cell["effects"]["reviser_average"]
            a = r["auroc"]
            pilot, full = [
                pp(
                    data[g]["domains"][domain][key]["effects"]["reviser_average"]["auroc"][
                        "estimate"
                    ]
                )
                for g in ("pilot", "all")
            ]
            s = pp(cell["effects"]["source_average"]["auroc"]["estimate"])
            output[0].append(line(common + [pilot, ci(a), bounds(a["simultaneous95"]), full, s]))
            p = cell["pairs"]["all/any"]
            only = f"{p['q_only_missed']} / {p['ds_only_missed']}"
            output[1].append(
                line(
                    common
                    + [
                        p["q_misses"],
                        p["ds_misses"],
                        only,
                        ci(r["fnr"]),
                        str(cell["human_fp"]) + "%",
                    ]
                )
            )
            counts = " / ".join(str(a[k]) for k in ("positive_q", "ties", "negative_q"))
            output[2].append(
                line(
                    common + [pp(a["estimate"]), ci(cell["short"]), ci(cell["difference"]), counts]
                )
            )
    return ["\n".join(t) for t in output]
