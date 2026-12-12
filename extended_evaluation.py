import copy
import datetime
import os
import platform
import re
import statistics
import sys
import time
from pathlib import Path
import django

# Desactivar API externa para medir solo el motor determinista + fallback local
os.environ.pop("DEEPSEEK_API_KEY", None)


def detect_settings_module():
    manage_py = Path(__file__).resolve().parent / "manage.py"
    if manage_py.exists():
        content = manage_py.read_text(encoding="utf-8", errors="ignore")
        match = re.search(
            r"DJANGO_SETTINGS_MODULE['\"],\s*['\"]([^'\"]+)['\"]", content
        )
        if match:
            return match.group(1)
    raise RuntimeError(
        "No se pudo detectar DJANGO_SETTINGS_MODULE en manage.py."
    )


os.environ.setdefault("DJANGO_SETTINGS_MODULE", detect_settings_module())
django.setup()

from django.contrib.auth import get_user_model
from algorithm.capa1 import Capa1
from algorithm.capa2 import Capa2
from algorithm.capa3 import Capa3
from algorithm.engine import CLChronosEngine
from capa1.academics.models import Subject
from capa3.occupation.models import Occupation
from capa3.routine.models import DailyRoutine
from capa3.schedule.models import ClassSchedule

User = get_user_model()

DAYS = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]
DECAY = {
    "Monday": 1.00,
    "Tuesday": 0.95,
    "Wednesday": 0.85,
    "Thursday": 0.80,
    "Friday": 0.70,
    "Saturday": 1.00,
    "Sunday": 1.00,
}


def to_min(t_obj):
    return t_obj.hour * 60 + t_obj.minute


def min_to_time(m):
    m = max(0, min(1439, int(m)))
    return datetime.time(m // 60, m % 60)


def audit_blocks(user, blocks, demand_h):
    """Calcula métricas objetivas de calidad sobre una lista de bloques aprobados."""
    assigned_h = 0.0
    late_logic = 0
    same_subj_violations = 0
    zero_buf_transitions = 0

    by_day = {d: [] for d in DAYS}
    for b in blocks:
        s_m = to_min(b["start"])
        e_m = to_min(b["end"])
        assigned_h += max(0.0, (e_m - s_m) / 60.0)
        if b.get("cognitive_type") == "logic_math" and e_m > 21 * 60:
            late_logic += 1
        by_day[b["day"]].append(b)

    classes = list(ClassSchedule.objects.filter(user=user))
    occs = list(Occupation.objects.filter(user=user))

    for d in DAYS:
        day_blocks = sorted(by_day[d], key=lambda x: to_min(x["start"]))
        fixed_ends = [
            to_min(x.end_time)
            for x in classes
            if x.day_of_week == d and x.end_time > x.start_time
        ] + [
            to_min(x.end_time)
            for x in occs
            if x.day_of_week == d and x.end_time > x.start_time
        ]

        prev_b = None
        for b in day_blocks:
            b_start = to_min(b["start"])
            if prev_b is not None:
                if prev_b["subject"] == b["subject"]:
                    same_subj_violations += 1
                if 0 <= (b_start - to_min(prev_b["end"])) < 15:
                    zero_buf_transitions += 1
            for f_end in fixed_ends:
                if 0 <= (b_start - f_end) < 30:
                    zero_buf_transitions += 1
                    break
            prev_b = b

    assigned_h = round(assigned_h, 2)
    pruned_h = round(max(0.0, demand_h - assigned_h), 2)
    return {
        "assigned_h": assigned_h,
        "assigned_pct": round((assigned_h / demand_h) * 100.0, 1) if demand_h else 100.0,
        "pruned_h": pruned_h,
        "late_logic": late_logic,
        "same_subj": same_subj_violations,
        "buf_viol": zero_buf_transitions,
    }


def run_cl_variant(
    user,
    ks_scale=1.0,
    L_override=None,
    break_override=None,
    decomp_override=None,
    disable_energy_brake=False,
):
    """Ejecuta Capas 1-3 con parámetros controlados sin modificar el código fuente."""
    c1 = Capa1(user)
    recs = copy.deepcopy(c1.generar_recomendaciones())
    demand_h = round(sum(r["recommended_hours"] for r in recs), 2)

    for r in recs:
        r["energy_cost_per_hour"] = r["energy_cost_per_hour"] * ks_scale

    c2 = Capa2(user, recs)
    orig_L = L_override if L_override is not None else c2.daily_energy_limit
    if L_override is not None:
        c2.daily_energy_limit = L_override
    if disable_energy_brake:
        c2.daily_energy_limit = 100000.0
    if break_override is not None:
        c2.break_length = break_override

    prelim, st2 = c2.generar_bloques()

    if disable_energy_brake:
        offset_L = 100000.0 - orig_L
        real_finals = {
            d: val - offset_L * DECAY[d]
            for d, val in st2["final_battery_status"].items()
        }
        peak_debt = round(min(0.0, min(real_finals.values())), 2)
    else:
        peak_debt = round(st2["peak_energy_debt"], 2)

    c3 = Capa3(user, prelim)
    if break_override is not None:
        c3.base_break_minutes = break_override
    if decomp_override is not None:
        c3.decompression_minutes = decomp_override

    approved, st3 = c3.generar_horario_final()
    stats = audit_blocks(user, approved, demand_h)
    stats["collision_h"] = round(st3["missing_hours"], 2)
    stats["peak_debt"] = peak_debt
    stats["demand_h"] = demand_h
    return stats


def run_unconstrained_greedy(user):
    """Baseline: greedy por prioridad/EDF sin C_d, sin E_min, sin interleaving, sin buffers y sin corte 21:00."""
    c1 = Capa1(user)
    recs = copy.deepcopy(c1.generar_recomendaciones())
    demand_h = round(sum(r["recommended_hours"] for r in recs), 2)
    c2_helper = Capa2(user, recs)

    queue = [
        {
            "name": r["name"],
            "hours_left": float(r["recommended_hours"]),
            "cognitive_type": r["cognitive_type"],
            "k_s": float(r["energy_cost_per_hour"]),
        }
        for r in recs
    ]

    classes = list(ClassSchedule.objects.filter(user=user))
    occs = list(Occupation.objects.filter(user=user))
    routines = list(DailyRoutine.objects.filter(user=user))

    blocks = []
    peak_debt = 0.0

    for d in DAYS:
        # Intervalos ocupados por clases, ocupaciones y rutinas fijas (incl. sueño)
        busy = []
        for ev in [x for x in classes if x.day_of_week == d] + [
            x for x in occs if x.day_of_week == d
        ] + [x for x in routines if x.day_of_week == d]:
            s_m, e_m = to_min(ev.start_time), to_min(ev.end_time)
            if e_m <= s_m:  # cruza medianoche
                busy.append((s_m, 1440))
                busy.append((0, e_m))
            else:
                busy.append((s_m, e_m))

        # Ventana operativa despierto (06:30 a 22:30)
        busy.sort()
        free = []
        cursor = 6 * 60 + 30
        day_end = 22 * 60 + 30
        for s_m, e_m in busy:
            if e_m <= cursor or s_m >= day_end:
                continue
            if s_m > cursor:
                free.append((cursor, min(s_m, day_end)))
            cursor = max(cursor, e_m)
        if cursor < day_end:
            free.append((cursor, day_end))

        # Simular energía del día con Ecuaciones (8)-(9)
        fixed_tl = c2_helper._compilar_linea_tiempo_fija(d)
        L_day = 100.0 * DECAY[d]
        energy = L_day
        fc = {"logic_math": 0, "creative": 0, "reading_memory": 0, "passive": 0}

        def apply_fixed_until(m_limit):
            nonlocal energy, peak_debt
            hhmm = f"{m_limit // 60:02d}:{m_limit % 60:02d}"
            done = [ev for ev in fixed_tl if ev["end_time"] <= hhmm]
            for ev in done:
                energy = min(L_day, energy + ev["impact"])
                peak_debt = min(peak_debt, energy)
                fixed_tl.remove(ev)

        for f_start, f_end in free:
            t = f_start
            while t + 20 <= f_end:
                subj = next((q for q in queue if q["hours_left"] > 0.001), None)
                if not subj:
                    break
                dur_min = min(60, f_end - t, max(20, round(subj["hours_left"] * 60)))
                dur_min = max(20, round(dur_min / 10.0) * 10)
                if t + dur_min > f_end:
                    break

                apply_fixed_until(t)
                dur_h = dur_min / 60.0
                cost = dur_h * subj["k_s"] * (1.0 + 0.15 * fc[subj["cognitive_type"]])
                energy -= cost
                peak_debt = min(peak_debt, energy)
                fc[subj["cognitive_type"]] += 1

                blocks.append({
                    "day": d,
                    "start": min_to_time(t),
                    "end": min_to_time(t + dur_min),
                    "subject": subj["name"],
                    "cognitive_type": subj["cognitive_type"],
                })
                subj["hours_left"] = max(0.0, subj["hours_left"] - dur_h)
                t += dur_min

    stats = audit_blocks(user, blocks, demand_h)
    stats["collision_h"] = 0.0
    stats["peak_debt"] = round(peak_debt, 2)
    stats["demand_h"] = demand_h
    return stats


def run_scalability_benchmark(template_user):
    """Mide latencia determinista para |S| in {5, 10, 20, 50} materias."""
    bench_username = "__cl_chronos_scale_bench__"
    User.objects.filter(username=bench_username).delete()
    profiles = ["logic_math", "creative", "reading_memory", "passive"]
    results = []

    try:
        for n_subjects in [5, 10, 20, 50]:
            User.objects.filter(username=bench_username).delete()
            bench_user = User.objects.create_user(
                username=bench_username, password="bench_password_123"
            )

            created_subjects = []
            for i in range(n_subjects):
                created_subjects.append(
                    Subject.objects.create(
                        user=bench_user,
                        name=f"ScaleSubject_{i+1}",
                        cognitive_type=profiles[i % 4],
                        requires_study=True,
                    )
                )

            # Clonar eventos fijos realistas desde template_user (clases, labs y sueño)
            for c in ClassSchedule.objects.filter(user=template_user):
                c.pk = None
                c.user = bench_user
                c.subject = created_subjects[0]
                c.save()
            for o in Occupation.objects.filter(user=template_user):
                o.pk = None
                o.user = bench_user
                o.save()
            for r in DailyRoutine.objects.filter(user=template_user):
                r.pk = None
                r.user = bench_user
                r.save()

            engine = CLChronosEngine(bench_user)
            for _ in range(3):
                engine.generate_full_schedule()

            times_ms = []
            last_res = None
            for _ in range(20):
                t0 = time.perf_counter()
                last_res = engine.generate_full_schedule()
                t1 = time.perf_counter()
                times_ms.append((t1 - t0) * 1000.0)

            demand_h = sum(
                x["recommended_hours"] for x in last_res["subject_analytics"]
            )
            results.append({
                "n_subjects": n_subjects,
                "demand_h": round(demand_h, 2),
                "mean_ms": statistics.mean(times_ms),
                "sd_ms": statistics.stdev(times_ms),
                "median_ms": statistics.median(times_ms),
                "max_ms": max(times_ms),
            })
    finally:
        User.objects.filter(username=bench_username).delete()

    return results


def main():
    print("=== ENVIRONMENT ===")
    print(f"OS: {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"Python: {sys.version.split()[0]} | Django: {django.get_version()}\n")

    user_c = User.objects.get(username="scenario_c")

    # 1. ABLATION STUDY (Scenario C)
    print("=== 1. ABLATION STUDY (SCENARIO C) ===")
    ablation_runs = [
        ("Unconstrained Priority-Greedy", run_unconstrained_greedy(user_c)),
        ("CL-CHRONOS w/o Energy Brake", run_cl_variant(user_c, disable_energy_brake=True)),
        ("CL-CHRONOS w/o Friction Buffers", run_cl_variant(user_c, break_override=0, decomp_override=0)),
        ("Full CL-CHRONOS (4 Layers)", run_cl_variant(user_c)),
    ]
    for name, s in ablation_runs:
        print(
            f"{name:32s} | Demand: {s['demand_h']:5.2f}h | Assigned: {s['assigned_h']:5.2f}h ({s['assigned_pct']:5.1f}%) | "
            f"Pruned: {s['pruned_h']:5.2f}h | PeakDebt: {s['peak_debt']:8.2f} pts | "
            f"LateMath: {s['late_logic']:2d} | SameSubj: {s['same_subj']:2d} | BufViol: {s['buf_viol']:2d}"
        )

    # 2. SENSITIVITY ANALYSIS (+/- 20% on Scenario C)
    print("\n=== 2. SENSITIVITY ANALYSIS (SCENARIO C) ===")
    sens_runs = [
        ("Depletion k_s -20% (Tolerant)", run_cl_variant(user_c, ks_scale=0.80)),
        ("Baseline (k_s=100%, L=100, b=15/30)", run_cl_variant(user_c)),
        ("Depletion k_s +20% (Strict)", run_cl_variant(user_c, ks_scale=1.20)),
        ("Daily Capacity L = 80 (-20%)", run_cl_variant(user_c, L_override=80.0)),
        ("Daily Capacity L = 120 (+20%)", run_cl_variant(user_c, L_override=120.0)),
        ("Buffers -20% (12 / 24 min)", run_cl_variant(user_c, break_override=12, decomp_override=24)),
        ("Buffers +20% (18 / 36 min)", run_cl_variant(user_c, break_override=18, decomp_override=36)),
    ]
    for name, s in sens_runs:
        print(
            f"{name:36s} | Assigned: {s['assigned_h']:5.2f}h ({s['assigned_pct']:5.1f}%) | "
            f"Pruned: {s['pruned_h']:5.2f}h | CollLoss: {s['collision_h']:4.2f}h | "
            f"PeakDebt: {s['peak_debt']:8.2f} pts"
        )

    # Restaurar sesiones limpias de scenario_c en la BD
    CLChronosEngine(user_c).generate_full_schedule()

    # 3. SCALABILITY BENCHMARK
    print("\n=== 3. SCALABILITY BENCHMARK (3 warmup + 20 runs) ===")
    scale_res = run_scalability_benchmark(user_c)
    for r in scale_res:
        print(
            f"|S| = {r['n_subjects']:2d} | Demand: {r['demand_h']:6.2f}h | "
            f"Mean: {r['mean_ms']:6.2f} ms | SD: {r['sd_ms']:5.2f} ms | "
            f"Median: {r['median_ms']:6.2f} ms | Max: {r['max_ms']:6.2f} ms"
        )


if __name__ == "__main__":
    main()