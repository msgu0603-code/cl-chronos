import os
import re
import sys
import time
import platform
import statistics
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
        "No se pudo detectar DJANGO_SETTINGS_MODULE en manage.py. "
        "Reemplaza os.environ.setdefault(...) manualmente con tu módulo de settings."
    )


os.environ.setdefault("DJANGO_SETTINGS_MODULE", detect_settings_module())
django.setup()

from django.contrib.auth import get_user_model
from capa1.academics.models import Subject
from algorithm.engine import CLChronosEngine

User = get_user_model()

WARMUP_RUNS = 5
MEASURED_RUNS = 100


def run_benchmark():
    print("=== EXECUTION ENVIRONMENT ===")
    print(f"OS: {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"CPU: {platform.processor() or 'N/A'}")
    print(f"Python: {sys.version.split()[0]}")
    print(f"Django: {django.get_version()}")
    print(f"Protocol: {WARMUP_RUNS} warmup + {MEASURED_RUNS} measured runs/scenario\n")

    users = [u for u in User.objects.all() if Subject.objects.filter(user=u).exists()]
    if not users:
        print(
            "No se encontraron usuarios con materias en la base de datos.\n"
            "Ejecuta primero 'python reproduce_scenarios.py' y vuelve a correr este script."
        )
        return

    print("=== DETERMINISTIC LATENCY RESULTS (ms) ===")
    for user in users:
        engine = CLChronosEngine(user)

        for _ in range(WARMUP_RUNS):
            engine.generate_full_schedule()

        times_ms = []
        last_result = None
        for _ in range(MEASURED_RUNS):
            t0 = time.perf_counter()
            last_result = engine.generate_full_schedule()
            t1 = time.perf_counter()
            times_ms.append((t1 - t0) * 1000.0)

        mean_ms = statistics.mean(times_ms)
        std_ms = statistics.stdev(times_ms)
        median_ms = statistics.median(times_ms)
        min_ms = min(times_ms)
        max_ms = max(times_ms)

        demand_h = sum(
            item["recommended_hours"] for item in last_result["subject_analytics"]
        )
        debt = last_result["metrics"]["energy_debt_peak"]

        print(
            f"User: {user.username:22s} | Demand: {demand_h:5.2f}h | Debt: {debt:7.2f} pts | "
            f"Mean: {mean_ms:6.2f} ms | SD: {std_ms:5.2f} ms | "
            f"Median: {median_ms:6.2f} ms | Min: {min_ms:6.2f} ms | Max: {max_ms:6.2f} ms"
        )


if __name__ == "__main__":
    run_benchmark()