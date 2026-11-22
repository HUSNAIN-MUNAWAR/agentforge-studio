"""Run the local AgentForge engine and render its measured event trace.

The workflow, tool, and policy engine are real.  The provider is explicitly
forced to the repository's MockProvider because this validation host has no
authorized OpenAI-compatible key and no local Ollama model.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_engine.pack_schema import validate_pack_yaml  # noqa: E402
from agent_engine.runner import AgentGraphRunner, RunContext  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run_pack(
    pack_path: Path, run_id: str, storage_dir: Path, uploaded_files: list[dict]
) -> dict:
    pack = validate_pack_yaml(pack_path.read_text(encoding="utf-8"))
    trace: list[dict] = []
    approvals: list[dict] = []
    storage_dir.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    context = RunContext(
        run_id=run_id,
        user_input="Analyze the provided customer feedback and produce an evidence-backed executive summary.",
        uploaded_files=uploaded_files,
        storage_dir=storage_dir,
        provider_settings={"llm_provider": "mock", "web_search_endpoint": ""},
        trace_writer=trace.append,
        approval_writer=lambda request: (
            approvals.append(request) or f"approval-{len(approvals)}"
        ),
        memory_corpus=[],
        max_steps=32,
        max_cost=1.0,
    )
    result = AgentGraphRunner().run(pack, context)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
    for index, event in enumerate(trace, start=1):
        event["sequence"] = index
        event["run_id"] = run_id
    return {
        "run_id": run_id,
        "pack": pack.name,
        "provider": "mock",
        "result": {
            "waiting_for_approval": result.waiting_for_approval,
            "error": result.error,
            "steps": result.steps,
            "used_tools": result.used_tools,
            "output_bytes": len(result.output.encode("utf-8")),
        },
        "approval_count": len(approvals),
        "trace": trace,
        "elapsed_ms": elapsed_ms,
    }


def write_trace_csv(runs: list[dict], path: Path) -> None:
    fields = [
        "run_id",
        "sequence",
        "event_type",
        "agent_id",
        "node_id",
        "tool_name",
        "policy_decision",
        "status",
        "latency_ms",
        "output_summary",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for run in runs:
            for event in run["trace"]:
                writer.writerow({field: event.get(field, "") for field in fields})


def render_video(runs: list[dict], path: Path) -> tuple[int, int, float, int]:
    events = [event for run in runs for event in run["trace"]]
    width, height, fps = 1280, 720, 2.0
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        raise RuntimeError(f"Could not open video writer for {path}")
    for event in events:
        frame = np.full((height, width, 3), (18, 24, 38), dtype=np.uint8)
        run_id = event.get("run_id", "")
        event_type = event.get("event_type", "unknown")
        decision = event.get("policy_decision") or "-"
        status = event.get("status") or "ok"
        cv2.putText(
            frame,
            "AGENTFORGE STUDIO | REAL ENGINE TRACE",
            (52, 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (230, 236, 248),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"run: {run_id}   event {event['sequence']}",
            (53, 112),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.72,
            (150, 170, 198),
            2,
            cv2.LINE_AA,
        )
        cv2.rectangle(frame, (52, 165), (1228, 330), (35, 46, 68), -1)
        cv2.putText(
            frame,
            "event type",
            (80, 210),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.68,
            (150, 170, 198),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            event_type,
            (80, 270),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            (240, 244, 250),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"agent={event.get('agent_id') or '-'}   node={event.get('node_id') or '-'}",
            (80, 315),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (180, 190, 205),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"tool: {event.get('tool_name') or '-'}",
            (80, 425),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.85,
            (140, 210, 180),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"policy: {decision}",
            (80, 480),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.85,
            (230, 190, 100),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"status: {status}   latency: {event.get('latency_ms') or '-'} ms",
            (80, 535),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.82,
            (180, 190, 205),
            2,
            cv2.LINE_AA,
        )
        summary = str(event.get("output_summary") or "")[:105].replace("\n", " ")
        cv2.putText(
            frame,
            summary,
            (80, 620),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.63,
            (200, 208, 220),
            2,
            cv2.LINE_AA,
        )
        writer.write(frame)
    writer.release()
    return width, height, fps, len(events)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "docs/runtime_evidence"
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output_runs = args.output_dir / "run_outputs"
    if output_runs.exists():
        shutil.rmtree(output_runs)

    input_path = ROOT / "sample_data/customer_feedback.csv"
    uploaded = [{"path": str(input_path), "size_bytes": input_path.stat().st_size}]
    customer = run_pack(
        ROOT / "packs/customer_feedback_team/pack.yaml",
        "customer-feedback-proof",
        output_runs / "customer-feedback",
        uploaded,
    )
    research = run_pack(
        ROOT / "packs/research_team/pack.yaml",
        "research-approval-proof",
        output_runs / "research-approval",
        [],
    )
    runs = [customer, research]

    trace_json = args.output_dir / "agent-runtime-trace.json"
    trace_json.write_text(json.dumps(runs, indent=2), encoding="utf-8")
    trace_csv = args.output_dir / "agent-runtime-trace.csv"
    write_trace_csv(runs, trace_csv)
    video = args.output_dir / "agent-runtime-trace.mp4"
    width, height, fps, frames = render_video(runs, video)
    capture = cv2.VideoCapture(str(video))
    decoded_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    ok, poster = capture.read()
    capture.release()
    if not ok:
        raise RuntimeError("Could not decode the first evidence frame")
    poster_path = args.output_dir / "agent-runtime-trace-poster.jpg"
    cv2.imwrite(str(poster_path), poster)

    summary = {
        "status": "completed",
        "provider": "mock",
        "provider_boundary": "No authorized OpenAI-compatible key or local Ollama model was available; MockProvider is explicitly selected. Tool execution, policy decisions, workflow traversal, trace writing, and report/export files are real.",
        "runs": [
            {
                "run_id": run["run_id"],
                "pack": run["pack"],
                "waiting_for_approval": run["result"]["waiting_for_approval"],
                "steps": run["result"]["steps"],
                "used_tools": run["result"]["used_tools"],
                "trace_events": len(run["trace"]),
                "approval_count": run["approval_count"],
                "elapsed_ms": run["elapsed_ms"],
            }
            for run in runs
        ],
        "video": {
            "width": width,
            "height": height,
            "fps": fps,
            "rendered_frames": frames,
            "decoded_frames": decoded_frames,
        },
        "artifacts": {
            path.name: {"bytes": path.stat().st_size, "sha256": sha256(path)}
            for path in (trace_json, trace_csv, video, poster_path)
        },
    }
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
