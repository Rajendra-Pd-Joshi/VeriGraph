# Repair agent

Workflow:

```text
get_case_context
  -> get_source_evidence
  -> submit_proposal
  -> validate_proposal
  -> auto_accept_candidate | human_review | rejected_by_validator
```

Guardrails:

- Tools propose and validate; they never write canonical graph facts.
- Every non-trivial repair needs evidence.
- Invalid actions, targets or confidence values are rejected deterministically.
- False-merge and wrong-affiliation repairs route to human review.
- Provider choice is behind an adapter. The deterministic hybrid provider is the default; an OpenAI-compatible provider can be configured through environment variables for the LLM baseline.

The compiled LangGraph workflow uses `StateGraph`, conditional edges, `MemorySaver` checkpointing and `interrupt()`/`Command(resume=...)` for human review. The FastAPI surface is read-only in Phase A: health, violations, repair proposals and review queue.
