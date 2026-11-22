# Runtime evidence

Run from the repository root:

```bash
python scripts/generate_runtime_evidence.py
```

The script executes the real AgentForge workflow runner twice:

1. `customer-feedback-proof` runs the Customer Feedback pack against the
   checked-in CSV, including the real CSV analyzer, Markdown report writer,
   JSON exporter, workflow traversal, and trace events.
2. `research-approval-proof` runs the Research pack until its real policy
   engine creates the required human-approval request for `web_search`.

Outputs:

- `agent-runtime-trace.json` and `.csv` — measured workflow/tool/policy events;
- `agent-runtime-trace.mp4` and `agent-runtime-trace-poster.jpg` — an animation
  rendered from those measured events;
- `summary.json` — run results, provider boundary, video metadata, and hashes;
- `run_outputs/` — the actual Markdown and JSON files written by tools.

The provider is explicitly `MockProvider`: no authorized OpenAI-compatible key
or local Ollama model was available during validation. The evidence therefore
does not claim real LLM generation; it proves the local workflow, tool, policy,
approval, trace, and artifact paths without disguising mock text as model output.
