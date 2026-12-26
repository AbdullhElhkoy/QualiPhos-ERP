"""analysis_views: moved verbatim out of dcp/views.py."""

import random
from collections import OrderedDict, defaultdict
from datetime import timedelta
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _t
from dcp import charts, production, rotation, stats
from dcp.classification import evaluate
from dcp.exports import analysis_workbook
from dcp.models import CLASS_CHOICES, DISPOSITION, DISPOSITION_LABELS, PROPERTIES, PROPERTY_CODES, PROPERTY_LABELS, PROPERTY_UNITS, SILO_CHOICES, SHIFT_CHOICES, SHIFT_GROUP_CHOICES, Bag, Cycle, SpecLimit
from .common_views import _as_date


def _filters(request):
    q = request.GET
    today = timezone.localdate()
    date_from = q.get("date_from") or str(today - timedelta(days=30))
    date_to = q.get("date_to") or str(today)
    return {
        "date_from": date_from,
        "date_to": date_to,
        "cycle": q.get("cycle") or "",
        "shift_no": q.get("shift_no") or "",
        "silo": q.get("silo") or "",
        "classification": q.get("classification") or "",
        "window_days": q.get("window_days") or "30",
    }



def _rows_from_db(filters):
    qs = Bag.objects.select_related("group", "report", "cycle", "batch").filter(
        report__date__gte=filters["date_from"],
        report__date__lte=filters["date_to"],
    )
    if filters["cycle"]:
        qs = qs.filter(cycle__number=filters["cycle"])
    if filters["shift_no"]:
        qs = qs.filter(report__shift_no=filters["shift_no"])
    if filters["silo"]:
        qs = qs.filter(silo=filters["silo"])
    if filters["classification"]:
        qs = qs.filter(classification=filters["classification"])

    rows = []
    for bag in qs.order_by("report__date", "report__shift_no", "number"):
        rows.append({
            "date": bag.report.date,
            "shift_no": bag.report.shift_no,
            "shift_group": bag.report.shift_group,
            "silo": bag.silo,
            "group_id": bag.group_id,
            "group_code": bag.group.code if bag.group_id else "",
            "values": bag.group.values if bag.group_id else {},
            "classification": bag.classification,
            "weight_kg": float(bag.weight_kg or 0),
            "batch": bag.batch.code if bag.batch_id else "",
            "number": bag.number,
        })
    return rows



def _demo_rows():
    """بيانات تجريبية للمعاينة بس — مش بتتحفظ في قاعدة البيانات.

    نفس شكل تقرير المصنع: 12 عينة مركبة في الوردية، وكل عينة 5 بجزات.
    """
    rng = random.Random(20261221)
    rows = []
    today = timezone.localdate()
    group_seq = 4800
    for day_offset in range(27, -1, -1):
        day = today - timedelta(days=day_offset)
        for shift_no in (1, 2, 3):
            # المجموعة بتتحدد من دورة الورديات الحقيقية — زي الشغل الفعلي
            shift_start, _shift_end = rotation.shift_bounds(day, shift_no)
            shift_group = rotation.shift_at(shift_start)["group"] if shift_start else "C"
            for _ in range(12):
                group_seq += 1
                # خواص مترابطة زي الكيمياء الحقيقية: الرطوبة بتنزّل P2O5،
                # والكثافة بتطلع مع الرطوبة، والكلور بيعلى مع الرطوبة.
                mc = round(rng.gauss(2.4, 0.35), 2)
                p2o5 = round(41.3 - 1.6 * (mc - 2.4) + rng.gauss(0, 0.28), 2)
                ca = round(26.6 + 0.9 * (p2o5 - 41.3) + rng.gauss(0, 0.30), 2)
                cl = round(abs(0.35 + 0.45 * (mc - 1.8) + rng.gauss(0, 0.07)), 3)
                f_ppm = int(1480 - 210 * (p2o5 - 41.3) + rng.gauss(0, 70))
                bd = round(1.02 + 0.03 * (mc - 2.4) + rng.gauss(0, 0.012), 3)
                values = {"MC": mc, "P2O5": p2o5, "F": f_ppm, "CL": cl, "BD": bd, "CA": ca}
                silo = rng.choice("ABCS")
                height = rng.choice([98, 104, 108, 112])
                classification, _ = evaluate(values, height)
                for k in range(5):
                    rows.append({
                        "date": day,
                        "shift_no": shift_no,
                        "shift_group": shift_group,
                        "silo": silo,
                        "group_id": f"demo-{group_seq}",
                        "group_code": f"{shift_group}({group_seq}){silo}",
                        "values": values,
                        "classification": classification,
                        "weight_kg": 1000.0,
                        "batch": f"B{day.strftime('%d%m')}{shift_no}",
                        "number": group_seq * 5 + k,
                    })
    return rows



class _DemoLimit:
    """حد مواصفة للمعاينة بس."""

    def __init__(self, min_value, max_value, effective_from):
        self.min_value = min_value
        self.max_value = max_value
        self.effective_from = effective_from



DEMO_LIMITS = {
    "MC": _DemoLimit(0, 3, "2026-01-01"),
    "P2O5": _DemoLimit(39, 41.5, "2026-01-01"),
    "F": _DemoLimit(0, 1600, "2026-01-01"),
    "CL": _DemoLimit(0, 1, "2026-01-01"),
    "BD": _DemoLimit(0, 1.1, "2026-01-01"),
    "CA": _DemoLimit(26, 27, "2026-01-01"),
}



def _p_text(p):
    """احتمال بصيغة مقروءة."""
    if p is None:
        return "—"
    if p < 0.001:
        return "أقل من 0.001"
    return f"{p:.3f}"



def build_phase2(ordered_groups):
    """المرحلة التانية: مقارنة الورديات والسيلوهات، الارتباطات، والزمن والميزان."""
    # ---- المقارنة: وردية وسايلو وتصنيف ----
    def _compare(key, labels, order=None):
        out = []
        for code in PROPERTY_CODES:
            labeled = []
            buckets = OrderedDict()
            for group in ordered_groups:
                value = group["values"].get(code)
                if value is None:
                    continue
                label = group.get(key) or ""
                buckets.setdefault(label, []).append(value)
            for label in (order or sorted(buckets.keys())):
                if label in buckets:
                    labeled.append((label, buckets[label]))
            result = stats.compare_groups(labeled)
            anova = result.get("anova")
            kruskal = result.get("kruskal")
            out.append({
                "code": code,
                "label": PROPERTY_LABELS[code],
                "unit": PROPERTY_UNITS[code],
                "result": result,
                "verdict": result["verdict"],
                "primary": ("ANOVA" if result.get("primary") == "anova" else
                            (_t("كروسكال-واليس") if result.get("primary") == "kruskal" else "—")),
                "all_normal": result.get("all_normal"),
                "anova_text": (f"F = {anova['f']:.2f} · df {anova['df1']}/{anova['df2']} · p = {_p_text(anova['p'])}"
                               if anova else "—"),
                "kruskal_text": (f"H = {kruskal['h']:.2f} · df {kruskal['df']} · p = {_p_text(kruskal['p'])}"
                                 if kruskal else "—"),
                "svg": charts.box_svg(
                    [{"label": g["label"], "box": g["box"]} for g in result["groups"]],
                    unit=PROPERTY_UNITS[code],
                ) if result["groups"] else "",
                "anova_p": _p_text(result["anova"]["p"]) if result.get("anova") else "—",
                "kruskal_p": _p_text(result["kruskal"]["p"]) if result.get("kruskal") else "—",
            })
        return out

    shift_order = [code for code, _label in SHIFT_GROUP_CHOICES]
    silo_order = [code for code, _label in SILO_CHOICES]
    class_order = [code for code, _label in CLASS_CHOICES]
    compare_shift = _compare("shift_group", None, shift_order)
    compare_silo = _compare("silo", None, silo_order)
    compare_class = _compare("classification", None, class_order)

    # ---- الارتباطات ----
    series = {}
    for code in PROPERTY_CODES:
        series[code] = [g["values"].get(code) for g in ordered_groups]

    pairs = []
    for i, code_a in enumerate(PROPERTY_CODES):
        for code_b in PROPERTY_CODES[i + 1:]:
            pe = stats.pearson(series[code_a], series[code_b])
            sp = stats.spearman(series[code_a], series[code_b])
            pairs.append({
                "a": PROPERTY_LABELS[code_a],
                "b": PROPERTY_LABELS[code_b],
                "r": pe["r"],
                "r_text": f"{pe['r']:.3f}" if pe["r"] is not None else "—",
                "p_text": _p_text(pe["p"]),
                "rho": sp["rho"],
                "rho_text": f"{sp['rho']:.3f}" if sp["rho"] is not None else "—",
                "rho_p_text": _p_text(sp["p"]),
                "n": pe["n"],
                "strength": stats.strength(pe["r"]),
                "significant": (pe["p"] is not None and pe["p"] < 0.05),
            })
    pairs_sorted = sorted(
        [p for p in pairs if p["r"] is not None],
        key=lambda p: -abs(p["r"]),
    )
    scatters = []
    for pair in pairs_sorted[:3]:
        code_a = next(c for c in PROPERTY_CODES if PROPERTY_LABELS[c] == pair["a"])
        code_b = next(c for c in PROPERTY_CODES if PROPERTY_LABELS[c] == pair["b"])
        scatters.append({
            "a": pair["a"],
            "b": pair["b"],
            "r_text": pair["r_text"],
            "svg": charts.scatter_svg(
                [(x, y) for x, y in zip(series[code_a], series[code_b]) if x is not None and y is not None],
                x_label=pair["a"], y_label=pair["b"],
            ),
        })

    correlations = {
        "pairs": pairs_sorted,
        "all_pairs": len(pairs),
        "scatters": scatters,
        "enough": len(ordered_groups) >= 3,
        "note": "" if len(ordered_groups) >= 3 else "أقل من 3 عينات ممثلة — الارتباط مش محسوب.",
    }

    # ---- الزمن وميزان المواد: اللي ينفع النهارده واللي مستني بيانات ----
    timing = {
        "available": False,
        "have": [
            _t("وقت إنشاء كل بجزة (تاريخ الوردية ووقتها) — بيتسجل من أول يوم."),
        ],
        "needs": [
            _t("وقت التعبئة لكل بجزة (لما البجزة تتفتح للتعبئة)."),
            _t("وقت التسليم للمخزن لكل بجزة أو شكارة."),
            _t("وقت التجهيز لكل بجزة."),
            _t("وقت التحميل لكل بجزة أو شكارة، مع العميل والدولة."),
        ],
        "note": _t("من غير أوقات الحركات الأربعة مفيش زمن دورة يتحسب، ومفيش عمر للرصيد الراكد."),
    }
    balance = {
        "available": False,
        "needs": [
            _t("المسلَّم للمخزن (بجزات وطن)."),
            _t("المعبأ (شكاير وطن)."),
            _t("المحمّل (بجزات وشكاير وطن، بالعميل والدولة)."),
            _t("الكنسة ككمية منفصلة: منتجة، محمّلة، ومسلَّمة لمصنع تاني."),
        ],
        "note": _t("المنتج بيتحسب من البجزات المسجلة. باقي أطراف الميزان محتاجة حركات التسليم والتعبئة والتحميل والكنسة، ودي لسه مش موجودة في البرنامج."),
    }

    return {
        "compare_shift": compare_shift,
        "compare_silo": compare_silo,
        "compare_class": compare_class,
        "correlations": correlations,
        "timing": timing,
        "balance": balance,
    }



def build_analysis(rows, filters, demo=False):
    """يبني كل أقسام التحليل من صفوف البجزات — نفس الكود للبيانات الحقيقية والتجريبية."""
    date_to = _as_date(filters["date_to"])
    limits_for_day = DEMO_LIMITS if demo else SpecLimit.limits_for_date(date_to)

    # العينة الممثلة عينة واحدة: قيمة واحدة لكل مجموعة
    groups = OrderedDict()
    for row in rows:
        key = row["group_id"]
        if key is None or key == "":
            continue
        if key not in groups:
            groups[key] = {
                "date": row["date"],
                "shift_no": row["shift_no"],
                "shift_group": row.get("shift_group") or "",
                "silo": row["silo"],
                "code": row["group_code"],
                "values": row["values"],
                "classification": row.get("classification") or "",
            }

    ordered_groups = sorted(groups.values(), key=lambda g: (g["date"], g["shift_no"], g["code"] or ""))

    property_rows = []
    for code in PROPERTY_CODES:
        values = [g["values"].get(code) for g in ordered_groups]
        values = [v for v in values if v is not None]
        desc = stats.describe(values)
        suff = stats.sufficiency(desc["n"])
        chart = stats.imr(values) if suff["show_stats"] else None
        limit = limits_for_day.get(code)
        property_rows.append({
            "code": code,
            "label": PROPERTY_LABELS[code],
            "unit": PROPERTY_UNITS[code],
            "stats": desc,
            "suff": suff,
            "imr": chart,
            "svg": charts.line_svg(
                [{"name": code, "values": chart["values"], "color": "#1e448d"}] if chart else [],
                labels=[str(g["date"]) for g in ordered_groups][:len(chart["values"])] if chart else None,
                center=chart["center"] if chart else None,
                ucl=chart["ucl"] if chart else None,
                lcl=chart["lcl"] if chart else None,
                sigma_lines=[chart["center"] + 2 * chart["sigma_within"], chart["center"] - 2 * chart["sigma_within"]] if chart and chart.get("sigma_within") else (),
                alerts=chart["alert_points"] if chart else (),
                unit=PROPERTY_UNITS[code],
            ) if chart else "",
            "limit": limit,
        })

    # المطابقة: نسبة التصدير من إجمالي البجزات
    total_bags = len(rows)
    disp_counts = defaultdict(int)
    for row in rows:
        disp_counts[DISPOSITION.get(row["classification"], "")] += 1
    conforming = disp_counts.get("EXP", 0)
    conformance = (conforming / total_bags) if total_bags else None

    # القدرة: على اليوم كله بس، ومن 21 عينة وطالع
    by_day_groups = defaultdict(list)
    for group in ordered_groups:
        by_day_groups[group["date"]].append(group)

    capability_rows = []
    for day, day_groups in sorted(by_day_groups.items(), key=lambda kv: kv[0]):
        n = len(day_groups)
        row = {"date": day, "n": n, "suff": stats.sufficiency(n), "properties": []}
        for code in PROPERTY_CODES:
            values = [g["values"].get(code) for g in day_groups if g["values"].get(code) is not None]
            limit = limits_for_day.get(code)
            cap = None
            if row["suff"]["show_capability"] and limit is not None and values:
                cap = stats.capability(values, limit.min_value, limit.max_value)
            row["properties"].append({
                "code": code,
                "label": PROPERTY_LABELS[code],
                "cap": cap,
            })
        capability_rows.append(row)

    # باريتو التصنيفات
    pareto = stats.pareto([row["classification"] for row in rows])

    # خريطة p لنسبة غير G — لكل يوم
    day_bad = defaultdict(int)
    day_n = defaultdict(int)
    for row in rows:
        day_n[row["date"]] += 1
        if row["classification"] != "G":
            day_bad[row["date"]] += 1
    p_rows = [(str(day), day_bad[day], day_n[day]) for day in sorted(day_n.keys())]
    pchart = stats.p_chart(p_rows)

    # الإنتاج: يوم / وردية / سايلو / باتش
    def _tons(predicate):
        return sum(r["weight_kg"] for r in rows if predicate(r)) / 1000.0

    day_tons = defaultdict(float)
    shift_tons = defaultdict(float)
    silo_tons = defaultdict(float)
    batch_tons = defaultdict(float)
    for row in rows:
        tons = row["weight_kg"] / 1000.0
        day_tons[row["date"]] += tons
        shift_tons[row["shift_no"]] += tons
        silo_tons[row["silo"]] += tons
        batch_tons[row["batch"] or _t("بدون باتش")] += tons

    day_series = sorted(day_tons.items(), key=lambda kv: kv[0])
    fit = stats.trend([v for _d, v in day_series])

    month_tons = defaultdict(float)
    for day, tons in day_tons.items():
        month_tons[day.strftime("%Y-%m")] += tons
    month_rows = sorted(month_tons.items())

    production = {
        "total": _tons(lambda r: True),
        "by_day": [{"label": str(d), "value": v} for d, v in day_series],
        "by_shift": [{"label": str(dict(SHIFT_CHOICES).get(s, s)), "value": shift_tons[s]} for s in (1, 2, 3)],
        "by_silo": [{"label": s, "value": silo_tons[s]} for s, _ in SILO_CHOICES],
        "by_batch": sorted(
            [{"label": b, "value": v} for b, v in batch_tons.items()],
            key=lambda r: -r["value"],
        )[:12],
        "trend_svg": charts.trend_svg([str(d) for d, _v in day_series],
                                      [v for _d, v in day_series], fit["points"], unit="طن"),
        "month_rows": [{"label": m, "value": v} for m, v in month_rows],
        "month_change": None,
    }
    if len(month_rows) >= 2:
        last, prev = month_rows[-1][1], month_rows[-2][1]
        if prev:
            production["month_change"] = (last - prev) / prev

    phase2 = build_phase2(ordered_groups)

    return {
        "groups_count": len(ordered_groups),
        "bags_count": total_bags,
        "properties": property_rows,
        "conformance": conformance,
        "conforming": conforming,
        "disp_counts": dict(disp_counts),
        "disp_labels": DISPOSITION_LABELS,
        "capability_rows": capability_rows,
        "pareto": pareto,
        "pareto_svg": charts.bars_svg(pareto["rows"]),
        "pchart": pchart,
        "pchart_svg": charts.pchart_svg(pchart["rows"], pchart["center"]),
        "production": production,
        "limits": limits_for_day,
        "limits_missing": [c for c in PROPERTY_CODES if c not in limits_for_day],
        "phase2": phase2,
        "produced_tons": production["total"],
        "produced_bags": total_bags,
    }



@login_required(login_url="dcp:login")
def analysis(request):
    filters = _filters(request)
    demo = request.GET.get("demo") == "1"
    rows = _demo_rows() if demo else _rows_from_db(filters)
    data = build_analysis(rows, filters, demo=demo)
    context = {
        "filters": filters,
        "data": data,
        "demo": demo,
        "properties": PROPERTIES,
        "shift_choices": SHIFT_CHOICES,
        "silo_choices": SILO_CHOICES,
        "class_choices": [("G", "G"), ("Y", "Y"), ("GY", "G+Y"), ("B", "B"), ("W", "W"), ("R", "R")],
        "cycles": Cycle.objects.order_by("number"),
        "has_data": bool(rows),
    }
    return render(request, "dcp/analysis.html", context)



@login_required(login_url="dcp:login")
def analysis_xlsx(request):
    filters = _filters(request)
    demo = request.GET.get("demo") == "1"
    rows = _demo_rows() if demo else _rows_from_db(filters)
    data = build_analysis(rows, filters, demo=demo)
    payload = analysis_workbook(data, filters, demo=demo)
    response = HttpResponse(
        payload,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    name = f"dcp-analysis-{filters['date_from']}_{filters['date_to']}.xlsx"
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response



@login_required(login_url="dcp:login")
def analysis_print(request):
    filters = _filters(request)
    demo = request.GET.get("demo") == "1"
    rows = _demo_rows() if demo else _rows_from_db(filters)
    data = build_analysis(rows, filters, demo=demo)
    return render(request, "dcp/analysis_print.html", {
        "filters": filters, "data": data, "demo": demo, "properties": PROPERTIES,
    })

