# Phase 1 – Incremental Extraction Plan

This document translates Step 3 of Phase 1 into a point-by-point procedure.  
Goal: shift all business logic out of `main.py` while keeping Bernard runnable after every checkpoint.

---
## A. Preparation
1. **Create feature branch** – `git checkout -b phase1-extraction`.
2. Add global `--dev-mode` CLI flag so we can boot Bernard without sensors or TTS during fast iterations.
3. Configure pre-commit script that runs the smoke test (`python tests/boot.py`) before allowing a commit.

## B. Extraction Order
| Pass | Responsibility | Target Module | Rationale |
|-----:|----------------|---------------|-----------|
| 1 | Speech I/O | `speech_io.py` | Removes blocking mic/TTS loops first. |
| 2 | Intent Routing | `intent_router.py` | Required for every turn, isolate early. |
| 3 | Sensors package | `sensors/` | Decouple threads; still uses old camera for now. |
| 4 | Memory/KB | `memory_manager.py` | DB ops out of main loop. |
| 5 | LLM Client + Prompt | `llm_client.py` | Final big chunk; easier once other APIs stable. |
| 6 | State Manager | `state_manager.py` | Small footprint; hooks into all previous. |

## C. Per-Pass Procedure
For each responsibility in the table:
1. **Copy** relevant code block(s) from `main.py` into the new module.
2. **Wrap** previous call site in `main.py` with thin delegator, e.g.
   ```python
   # OLD:
   text = recognizer.listen(source)
   # NEW:
   from speech_io import speech
   text = await speech.listen()
   ```
3. **Import Stability** – ensure no circular imports; use lazy `import` inside functions when needed.
4. **Run Smoke Test** – `python tests/boot.py` (ensures program starts & reaches prompt).
5. **Commit** with message `Extract <Responsibility> into <module>`.

## D. Validation Matrix
| Check | Tool | Expected Result |
|-------|------|-----------------|
| Boot test | `tests/boot.py` | Exit 0 within 10 s |
| Lint | `ruff` | No new errors |
| Unit subset | `pytest -q tests/unit/<module>` | All pass |
| Runtime latency | `scripts/bench_turn.py` | p95 latency ≤ baseline + 5 % |

## E. Rollback Strategy
* Every pass is an isolated commit; `git revert <hash>` restores previous state.
* Keep a second terminal running `bernard --dev-mode` to eyeball regressions.

## F. Completion Criteria
* `main.py` ≤ 120 lines (imports + `async def main()` + orchestration).
* All new modules are imported, not duplicated in `main.py`.
* Smoke test + full unit test suite green.
* PR merged back into `dev` branch.
