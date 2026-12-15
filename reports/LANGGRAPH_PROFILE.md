# LangGraph profile

The repair workflow now runs as a compiled LangGraph `StateGraph`:

```text
START
  -> get_context
  -> get_evidence
  -> submit_proposal
  -> validate_proposal
       -> rejected_by_validator
       -> auto_accept_candidate
       -> human_review interrupt
  -> END
```

- Conditional edges route after deterministic validation.
- `MemorySaver` checkpoints each case thread.
- Human review uses `interrupt()` and resumes with `Command(resume=...)`.
- Benchmark run: 600 cases, 400 auto-accept candidates, 200 human-review interrupts, 0 validator rejections.
- Tests: 20 passing, including interrupt/resume.
