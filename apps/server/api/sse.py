from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from pipelines.events import get_job_status, read_events_since

router = APIRouter(tags=["events"])


@router.get("/events")
async def stream_events(
    request: Request,
    job: str = Query(..., description="ID de la importación o trabajo"),
    last_event_id_q: int | None = Query(default=None, alias="last_event_id"),
    last_event_id_hdr: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    initial_status = get_job_status(job)
    if initial_status is None:
        raise HTTPException(status_code=404, detail="Trabajo no encontrado.")

    last_seq = 0
    if last_event_id_q is not None and last_event_id_q > 0:
        last_seq = last_event_id_q
    elif last_event_id_hdr and last_event_id_hdr.isdigit():
        last_seq = int(last_event_id_hdr)

    async def event_generator() -> AsyncIterator[str]:
        cursor = last_seq
        heartbeat_ticks = 0
        while True:
            if await request.is_disconnected():
                break

            events = await asyncio.to_thread(read_events_since, job, cursor)
            if events:
                heartbeat_ticks = 0
                for evt in events:
                    seq = int(evt["seq"])
                    cursor = max(cursor, seq)
                    data = json.dumps(evt, ensure_ascii=False)
                    yield f"id: {seq}\ndata: {data}\n\n"
                    if evt.get("type") == "job.done":
                        return
            else:
                status = await asyncio.to_thread(get_job_status, job)
                if status in ("done", "partial", "error"):
                    # Drenar cualquier evento final recién escrito antes de cerrar
                    tail = await asyncio.to_thread(read_events_since, job, cursor)
                    for evt in tail:
                        seq = int(evt["seq"])
                        cursor = max(cursor, seq)
                        data = json.dumps(evt, ensure_ascii=False)
                        yield f"id: {seq}\ndata: {data}\n\n"
                    return
                heartbeat_ticks += 1
                if heartbeat_ticks >= 30:
                    heartbeat_ticks = 0
                    yield ": keep-alive\n\n"

            await asyncio.sleep(0.35)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
