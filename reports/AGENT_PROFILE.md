# Repair-agent profile

Benchmark cases processed: 600

- Auto-accept candidates: 400
- Human-review queue: 200
- Rejected by validator: 0

Actions:

- Replace: 300
- Merge: 100
- Split: 100
- Reject: 100

The agent workflow is context retrieval, evidence retrieval, proposal submission, deterministic validation, then auto-accept candidate or human review. Tools cannot write canonical graph facts.

The deterministic hybrid provider is active by default. An OpenAI-compatible provider adapter is available for the LLM baseline once model, endpoint and budget are chosen.
