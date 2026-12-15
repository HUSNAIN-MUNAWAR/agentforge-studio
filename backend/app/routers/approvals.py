from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models import ApprovalRequest, Run, TraceSpan
from backend.app.schemas import ApprovalAction
from backend.app.services.queue_service import enqueue_or_execute
from backend.app import metrics
import uuid

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _claim_pending_approval(
    db: Session,
    approval_id: str,
    *,
    status: str,
    resolved_at: datetime,
    tool_input: dict | None = None,
) -> bool:
    """Atomically move a pending approval to its terminal decision.

    The in-memory status check is useful for the normal error message, but it
    is not sufficient when two operators submit a decision at the same time.
    The conditional UPDATE makes exactly one request the winner.
    """
    values = {"status": status, "resolved_at": resolved_at}
    if tool_input is not None:
        values["tool_input"] = tool_input
    result = db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == approval_id, ApprovalRequest.status == "pending")
        .values(**values)
    )
    if result.rowcount != 1:
        db.rollback()
        return False
    return True


@router.get("")
def list_approvals(db: Session = Depends(get_db)):
    return db.query(ApprovalRequest).order_by(ApprovalRequest.created_at.desc()).all()


@router.post("/{approval_id}/approve")
def approve(
    approval_id: str,
    payload: ApprovalAction | None = None,
    db: Session = Depends(get_db),
):
    item = db.get(ApprovalRequest, approval_id)
    if not item:
        raise HTTPException(404, "Approval not found")
    if item.status != "pending":
        raise HTTPException(409, f"Approval is already {item.status}")
    run = db.get(Run, item.run_id)
    if not run or run.status != "waiting_approval":
        raise HTTPException(
            409, "Approval is not attached to a run waiting for approval"
        )
    if not _claim_pending_approval(
        db,
        approval_id,
        status="approved",
        resolved_at=datetime.utcnow(),
        tool_input=payload.edited_tool_input
        if payload and payload.edited_tool_input is not None
        else None,
    ):
        raise HTTPException(409, "Approval is already resolved")
    db.refresh(item)
    run.status = "queued"
    db.add(
        TraceSpan(
            span_id=str(uuid.uuid4()),
            run_id=run.id,
            event_type="approval_decision",
            agent_id=item.agent_id,
            tool_name=item.tool_name,
            tool_input=item.tool_input,
            policy_decision="approved",
            risk_level=item.risk_level,
            output_summary="Human approved tool action; run queued for resume.",
        )
    )
    db.commit()
    metrics.approvals_total.labels(status="approved").inc()
    enqueue_or_execute(db, run, run.file_ids or [], resume=True)
    return {"status": item.status, "run_status": run.status if run else None}


@router.post("/{approval_id}/reject")
def reject(approval_id: str, db: Session = Depends(get_db)):
    item = db.get(ApprovalRequest, approval_id)
    if not item:
        raise HTTPException(404, "Approval not found")
    if item.status != "pending":
        raise HTTPException(409, f"Approval is already {item.status}")
    if not _claim_pending_approval(
        db, approval_id, status="rejected", resolved_at=datetime.utcnow()
    ):
        raise HTTPException(409, "Approval is already resolved")
    db.refresh(item)
    run = db.get(Run, item.run_id)
    if run and run.status == "waiting_approval":
        run.status = "rejected"
        run.error_message = f"Human rejected approval for {item.tool_name}"
        run.finished_at = datetime.utcnow()
        db.add(
            TraceSpan(
                span_id=str(uuid.uuid4()),
                run_id=run.id,
                event_type="approval_decision",
                agent_id=item.agent_id,
                tool_name=item.tool_name,
                tool_input=item.tool_input,
                policy_decision="rejected",
                risk_level=item.risk_level,
                status="blocked",
                output_summary="Human rejected tool action; run stopped.",
            )
        )
    db.commit()
    metrics.approvals_total.labels(status="rejected").inc()
    return {"status": item.status, "run_status": run.status if run else None}
