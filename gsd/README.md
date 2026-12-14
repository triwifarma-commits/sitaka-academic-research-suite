# Sitaka GSD Suite (`gsd/`)

Bundled Get-Shit-Done (GSD) execution methodology for **Sitaka Academic Research Suite**: **27 workflows**, **12 methodology skills**, and **5 subagent specs**.

```text
gsd/
├── README.md                 # This index
├── workflows/                # 27 GSD workflows
├── skills/                   # 12 GSD methodology skills
└── agents/                   # 5 GSD subagent specs
```

## 1. Workflows (`gsd/workflows/`, 27)

| Category | Workflows |
|---|---|
| **Project & Milestone** | `new-project.md`, `new-milestone.md`, `audit-milestone.md`, `complete-milestone.md`, `plan-milestone-gaps.md`, `progress.md`, `pause.md`, `resume.md` |
| **Phase & Planning** | `discuss-phase.md`, `list-phase-assumptions.md`, `research-phase.md`, `plan.md`, `add-phase.md`, `insert-phase.md`, `remove-phase.md` |
| **Execution & Proof** | `execute.md`, `sprint.md`, `verify.md`, `debug.md`, `map.md` |
| **Todos & Utilities** | `add-todo.md`, `check-todos.md`, `web-search.md`, `help.md`, `whats-new.md`, `install.md`, `update.md` |

## 2. Methodology Skills (`gsd/skills/`, 12)

- **Planning & Decomposition:** `planner`, `plan-checker`, `codebase-mapper`, `subagent-delegation`
- **Execution & Validation:** `executor`, `verifier`, `empirical-validation`, `debugger`
- **Context & Token Hygiene:** `context-fetch`, `context-compressor`, `context-health-monitor`, `token-budget`

## 3. Subagent Specs (`gsd/agents/`, 5)

- `gsd-researcher.md` — Codebase mapping & technical phase discovery
- `gsd-planner.md` — Atomic `PLAN.md` authoring (2–3 tasks/plan) & plan checking
- `gsd-executor.md` — Wave execution with atomic per-task commits
- `gsd-verifier.md` — Independent empirical verification against must-haves
- `gsd-debugger.md` — Clean-context hypothesis debugging (3-strike rule)

## 4. Runtime Project State (`.gsd/`)

Per-project GSD state lives in `.gsd/` inside your target workspace (`SPEC.md`, `ROADMAP.md`, `STATE.md`, `DECISIONS.md`, `TODO.md`, `phases/`), separate from this bundled `gsd/` suite.
