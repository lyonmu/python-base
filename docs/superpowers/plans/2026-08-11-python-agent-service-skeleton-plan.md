# Python Agent Service Skeleton Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Execute the approved Python Agent Web service skeleton as three independently testable increments.

**Architecture:** Build the ASGI/configuration foundation first, then add pre-registered Agent capability assembly, then add Alert ingestion and post-analysis Channel/Record branches. Each increment preserves the public contracts required by the next and ends with a full regression run.

**Tech Stack:** Python 3.12, Poetry, FastAPI, Uvicorn, Pydantic, AgentScope, structlog, Redis, SQLAlchemy asyncio, unittest.

## Global Constraints

- Execute the linked plans in order; do not parallelize plans because later interfaces consume earlier contracts.
- Do not add dependencies beyond `pyproject.toml`.
- Use `common/`, never `global/` or `global_/`.
- Keep application JSON responses at HTTP `200` with six-digit business codes.
- Use Chinese comments for key classes, functions, and non-obvious steps without narrating self-explanatory code.

## Execution Order

- [ ] **Plan 1: Foundation Web and Configuration**

Execute `docs/superpowers/plans/2026-08-11-foundation-web-config-plan.md` completely. Deliverable: a runnable `/health` FastAPI application, Poetry/Uvicorn CLI, typed configuration, structured logging, common resource managers, unified error responses, and empty `/api/v1` router.

- [ ] **Plan 2: Agent and Capability Registries**

Execute `docs/superpowers/plans/2026-08-11-agent-capability-plan.md` completely. Deliverable: tested Tool/MCP/Skill/Agent registries, injected AgentScope builder boundary, immutable execution contracts, and concurrency-limited pre-registered Agent orchestration.

- [ ] **Plan 3: Alert Processing, Channel, and Record**

Execute `docs/superpowers/plans/2026-08-11-alert-processing-plan.md` completely. Deliverable: `POST /api/v1/alerts`, queue/convergence interfaces, Alert worker/pipeline, independent Channel dispatch, and raw complete conversation Record submission interface.

## Final Acceptance

- [ ] Run `poetry check` and require exit code `0`.
- [ ] Run `poetry run python -m compileall src` and require exit code `0`.
- [ ] Run `poetry run python -m unittest discover -s tests` and require all tests pass.
- [ ] Run `git status --short` and verify only intentional user changes remain.
- [ ] Compare the resulting file tree and behavior against `docs/superpowers/specs/2026-08-11-python-agent-service-skeleton-design.md` before claiming completion.
