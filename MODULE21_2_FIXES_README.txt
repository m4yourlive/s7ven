S7VEN MODULE 21.2 FIX BUNDLE

This bundle contains full replacement files for the 21.2 fixes and their regression tests.
It does NOT include 21.2-A filesystem or 21.2-B background worker/lifecycle files because those changes were already applied and confirmed by the user.

Apply from the repository root (E:\Folder M\S7VEN\s7ven-main):
  Expand-Archive -LiteralPath .\S7VEN_MODULE21_2_FIXES.zip -DestinationPath . -Force

Then run:
  uv run pytest tests/core/agents/test_tool_execution_engine.py tests/core/agents/test_tool_concurrency.py tests/core/agents/test_tool_engine_metrics.py tests/core/agents/test_tool_execution_events.py -q
  uv run pytest tests/core/integrations/scheduler -q
  uv run pytest tests/core/voice -q
  uv run pytest -q

Important baseline note:
The source snapshot used to prepare this bundle is S7VEN_AUDIT_MODULE21.zip uploaded on 2026-12-25. The two voice files most recently pasted by the user (voice/assistant.py and voice/detection/voice_activity_monitor.py) were used as the exact source for those replacements. The other audited files were taken from the audit snapshot. If any of those other files were locally edited after that ZIP was created, compare before overwriting them.

Changes included:
- Agent tools: bounded worker creation for execute_many; explicit cancellation event; regression tests for cancellation, tracking, context propagation, and large batches.
- Scheduler: serialize start/shutdown lifecycle; reject non-finite intervals; offload synchronous handler/validator/store calls; move SQLite operations to a worker thread with serialized connection access; preserve cancellation while persisting cancellation records.
- Voice: reset interruption state before new synthesis; validate monitor/VAD inputs; preflight Base64 payload size; retry provider cleanup after failures; ensure both providers are attempted during pipeline close.

Targeted tests passed in the isolated snapshot environment: 49 agent tests, 116 scheduler tests, and 94 voice tests. This was not a full regression run on the user's Windows repository.
