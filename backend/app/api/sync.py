from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import require_client
from app.db import get_session
from app.services.indexer import get_state, summarize
from app.services.sync import SyncAlreadyRunning, SyncService

router = APIRouter(prefix="/api/sync", tags=["sync"])


def _svc(request: Request) -> SyncService:
    return request.app.state.sync


@router.post("", status_code=202)
async def start_sync(full: bool = False, svc: SyncService = Depends(_svc), _=Depends(require_client)) -> dict:
    try:
        svc.start_background(full=full)
    except SyncAlreadyRunning as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return svc.status


@router.get("/status")
async def sync_status(svc: SyncService = Depends(_svc)) -> dict:
    return svc.status


@router.get("/summary")
def sync_summary(s: Session = Depends(get_session)) -> dict:
    last = get_state(s, "last_report")
    return {
        "last_sync_at": get_state(s, "last_sync_at"),
        "last_message_id": int(get_state(s, "last_message_id", "0") or 0),
        "summary": summarize(s),
        "last_report": json.loads(last)["report"] if last else None,
    }
