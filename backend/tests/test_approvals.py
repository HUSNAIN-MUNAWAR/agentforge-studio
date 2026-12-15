import uuid

import pytest
from fastapi import HTTPException

from backend.app.database import SessionLocal
from backend.app.models import AgentPack, ApprovalRequest, Run
from backend.app.routers import approvals


def _create_waiting_approval() -> tuple[str, str]:
    run_id = str(uuid.uuid4())
    approval_id = str(uuid.uuid4())
    with SessionLocal() as db:
        pack = db.query(AgentPack).first()
        assert pack is not None
        db.add(
            Run(
                id=run_id,
                pack_id=pack.id,
                pack_version=pack.version,
                input_text="approval race regression",
                status="waiting_approval",
                model_provider="mock",
                model_name="mock-agent",
                file_ids=[],
            )
        )
        db.add(
            ApprovalRequest(
                id=approval_id,
                run_id=run_id,
                agent_id="reviewer",
                tool_name="web_search",
                requested_action="Execute web_search",
                reason="requires review",
                tool_input={"query": "initial"},
                risk_level="medium",
                status="pending",
            )
        )
        db.commit()
    return run_id, approval_id


def test_stale_approval_decision_cannot_overwrite_first_decision(monkeypatch):
    run_id, approval_id = _create_waiting_approval()
    first = SessionLocal()
    stale = SessionLocal()
    stale.expire_on_commit = False
    monkeypatch.setattr(approvals, "enqueue_or_execute", lambda *args, **kwargs: None)
    try:
        # Load both sessions before the first decision to model two operators
        # submitting from the same pending queue view.
        assert first.get(ApprovalRequest, approval_id).status == "pending"
        assert stale.get(ApprovalRequest, approval_id).status == "pending"
        # Release SQLite's read transaction while preserving the stale object
        # attributes in this session for the second decision attempt.
        stale.commit()

        result = approvals.approve(approval_id, None, first)
        assert result["status"] == "approved"

        with pytest.raises(HTTPException) as exc_info:
            approvals.reject(approval_id, stale)
        assert exc_info.value.status_code == 409

        with SessionLocal() as db:
            item = db.get(ApprovalRequest, approval_id)
            run = db.get(Run, run_id)
            assert item.status == "approved"
            assert item.tool_input == {"query": "initial"}
            assert run.status == "queued"
    finally:
        first.close()
        stale.close()
        with SessionLocal() as db:
            db.query(ApprovalRequest).filter_by(id=approval_id).delete()
            db.query(Run).filter_by(id=run_id).delete()
            db.commit()
