# CL-CHRONOS: Cognitive-Load & Chronobiological Heuristic Resource Optimization Network Operating Scheduler

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](https://www.python.org/)
[![Django 6.0](https://img.shields.io/badge/Django-6.0-092E20.svg)](https://www.djangoproject.com/)
[![ORCID](https://img.shields.io/badge/ORCID-0009--0008--1196--5154-A6CE39.svg)](https://orcid.org/0009-0008-1196-5154)
[![DOI](https://zenodo.org/badge/1457355754.svg)](https://doi.org/10.5281/zenodo.24223241)
[![Preprint DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24223577.svg)](https://doi.org/10.5281/zenodo.24223577)

**CL-CHRONOS** is an open-source, four-layer algorithmic scheduling engine written in Python/Django. Unlike conventional static planners (e.g., Google Calendar, Notion, Trello) that treat physical time as a uniform container and assume an infinite mental reserve, CL-CHRONOS models **cognitive energy as a finite heuristic budget**—an engineering abstraction inspired by Cognitive Load Theory, ultradian rest-activity cycles, and circadian executive constraints.

> **📄 Associated Research Manuscript:**
> * **Title:** *CL-CHRONOS: An Open-Source Four-Layer Heuristic Scheduling Engine and Explainable AI Architecture for Cognitive Load and Chronobiological Optimization* (Submitted to *Software*, MDPI)
> * **Authors:** Martín Sebastián Guevara Ulloa, David Omar Guevara Aulestia
> * **Earlier Preprints:** Zenodo ([10.5281/zenodo.24223577](https://doi.org/10.5281/zenodo.24223577)) | EdArXiv (`6hjka_v1`)

---

## 🧠 Four-Layer Mathematical Architecture

The engine conceptualizes academic planning as a constraint-based scheduling problem over a discrete daily temporal domain $T = \{0, 1, \dots, 1439\}$ across days $D = \{1, \dots, 7\}$, structured into four deterministic sequential layers plus a decoupled explainability post-processor:

### 1. Layer 1: Priority Model and Workload Inflation (`algorithm/capa1.py`)
* **Normalized Academic Performance ($a_s \in [0, 1]$):** Evaluates historical grades within the active academic period and assigns a discrete weakness factor $r_s \in \{1, 3, 5\}$.
* **Hybrid Urgency ($u_s$) & Academic Protection Floor:** Implements an *Earliest Deadline First (EDF)* heuristic across pending exams and projects, enforcing a minimum urgency floor ($u_s \ge 3$) whenever a subject is at risk of failing ($a_s < 0.6$).
* **Asymmetric Multi-Criteria Priority ($w_s, p_s$):** Computes continuous weight $w_s = 0.2 r_s + 0.5 u_s + 0.3 d_s$ (with neutral baseline structural complexity $d_s = 3$) and clamps it to a discrete priority $p_s \in [1, 5]$.
* **Supplementary Filter & Piecewise Project Inflation:** Assigns $0.0\text{ h}$ to supplementary courses to preserve cognitive reserve, while scaling core subject and project workloads via a piecewise function with a $1.5\times$ heuristic inflation weight for critical deadlines ($\delta_j \le 3\text{ days}$).

### 2. Layer 2: Cognitive Energy & Chronobiological Allocation (`algorithm/capa2.py`)
* **Protected Daily Capacity ($C_d$):** Truncates autonomous study to a maximum of $2.0\text{ h/day}$ whenever fixed external workloads (classes + occupational shifts) exceed $5.0\text{ h}$.
* **Weekly Decay ($\alpha_d$) & Upper Saturation:** Scales the daily energy ceiling ($L = 100\text{ pts}$) by a weekday decay factor $\alpha_d \in [0.70, 1.00]$ and clamps recovery via $E_d(t) \leftarrow \min(E_d(t), L \cdot \alpha_d)$.
* **Dynamic Intraday Fatigue Scaling:** Models block energy expenditure by cognitive profile ($k_s \in \{35.0, 25.0, 20.0, 10.0\}\text{ pts/h}$) scaled by prior same-profile sessions $f_c$ on day $d$:
  $$E_{cost}(f_c) = \Delta t \cdot k_s \cdot (1 + 0.15 \cdot f_c)$$
* **Preventive Anti-Burnout Brakes & Graceful Degradation:** Enforces priority-dependent minimum energy reserve thresholds ($E_{min} \in \{-50.0, -150.0, -300.0\}\text{ pts}$), triggering a two-level microblock degradation protocol and *Snap-to-Grid* human-symmetric rounding (nearest 10-minute multiple, 20-minute floor).
* **Interleaved Greedy Selection:** Enforces strict subject alternation $s(b_k) \neq s(b_{k-1})$ between consecutive study blocks unless operating under single-queue or critical survival exceptions (`AUTO_CRUNCH_CRAMMING`).

### 3. Layer 3: Sliding-Window Collision Resolution (`algorithm/capa3.py`)
* **Biological Friction Buffers ($\beta$):** Shifts colliding blocks forward in time ($t_{start} = t_{end}^{collision} + \beta$), injecting $\beta = l_{dec} = 30\text{ min}$ after classes, work shifts, or passive routines, and $\beta = l_{br} = 15\text{ min}$ after active/deep recovery or prior study sessions to account for task-switching costs and ultradian recovery.
* **Hard Circadian Wind-Down & Midnight Invariance:** Restricts logical-mathematical (`logic_math`) sessions to conclude strictly by `21:00` (`9:00 p.m.`, unless under `AUTO_CRUNCH_CRAMMING`) and prevents any block from crossing the `23:59` boundary.

### 4. Layer 4: Semantic Rendering & Explainable AI (`algorithm/capa4.py`, `algorithm/ia_engine.py`)
* **Midnight Carryover & Gap Interpolation:** Carries over nocturnal routines crossing midnight (`00:00` start) and interpolates calendar voids into structured slots (`Rest & Sleep`, `Morning Routine / Prep`, `Break / Decompression`, `Adaptive Slot / Flex Time`, and `Wind-down / Sleep Prep`).
* **Decoupled XAI Post-Processor:** Connects to a configurable external JSON-constrained LLM provider (v1.0 reference implementation: `deepseek-v4-flash`, temperature `0.3`, 15-second timeout, static offline fallback) governed by non-intervention rules to translate scalar telemetry (`energy_debt_peak`, `burnout_prevention_hours`, `survival_mode_activations`) into a natural-language summary (`ai_insight`).

---

## 📂 Repository Structure

```text
cl-chronos/
├── algorithm/                  # Core 4-layer mathematical engine & XAI module
│   ├── capa1.py                # Layer 1: Priority & piecewise hour calculation
│   ├── capa2.py                # Layer 2: Cognitive energy, fatigue & interleaving
│   ├── capa3.py                # Layer 3: Sliding window & biological friction
│   ├── capa4.py                # Layer 4: Semantic interpolation & carryover
│   ├── engine.py               # Main orchestrator (CLChronosEngine)
│   └── ia_engine.py            # Layer 4 Explainable AI (XAI) post-processor
├── capa1/                      # Layer 1 ORM models (academics, difficulty, projects)
├── capa2/                      # Layer 2 ORM models (planner, preferences, limits)
├── capa3/                      # Layer 3 ORM models (occupation, routine, schedule)
├── users/                      # Custom User model
├── api/                        # REST API serializers, views & endpoints
├── cl_chronos/                 # Django project settings & root URL configuration
├── .env.example                # Environment variable template
├── manage.py                   # Django CLI utility
├── reproduce_scenarios.py      # Reproduces Scenarios A, B, and C (Table 2)
├── benchmark_latency.py        # Deterministic runtime latency benchmark (Table 2)
├── extended_evaluation.py      # Ablation, ±20% sensitivity & scalability (Tables 3–5)
└── requirements.txt            # Reproducible Python dependencies
```

---

## 🧪 Reproducibility & Evaluation Scripts

All computational experiments reported in the manuscript (Scenarios A–C, deterministic latency, component ablation, ±20% parametric sensitivity, and scalability up to 50 active subjects) can be reproduced locally without an external LLM API key (the engine automatically falls back to its offline JSON summary).

### 1. Environment Setup
```bash
git clone [https://github.com/msgu0603-code/cl-chronos.git](https://github.com/msgu0603-code/cl-chronos.git)
cd cl-chronos
python -m venv venv

# Windows:
venv\Scripts\activate
# Linux / macOS:
# source venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
```

### 2. Run the Evaluation Suite (In Order)
```bash
# Step 1: Populate synthetic profiles (Scenarios A, B, and C) and export telemetry (Table 2)
python reproduce_scenarios.py

# Step 2: Run deterministic runtime benchmark (5 warm-up + 100 measured runs/scenario, Table 2)
python benchmark_latency.py

# Step 3: Run ablation study, ±20% sensitivity analysis, and scalability benchmark (Tables 3–5)
python extended_evaluation.py
```

*Note: `benchmark_latency.py` and `extended_evaluation.py` automatically unset `DEEPSEEK_API_KEY` to isolate the deterministic scheduling pipeline and Django ORM persistence from external network latency.*

---

## 📄 Licensing

**CL-CHRONOS** is released as open-source software under the **GNU Affero General Public License v3.0 (GNU AGPLv3)** to support academic scrutiny, full reproducibility, and open-source research. Under AGPLv3, any party that modifies or deploys CL-CHRONOS over a network must disclose the complete corresponding source code under the same license.

As the copyright holder, **Martín Sebastián Guevara Ulloa** retains the right to release the software under separate licensing terms for closed-source integrations (including the **Nexa** mobile ecosystem). For research collaborations or licensing inquiries, contact `msgu0603@gmail.com`.