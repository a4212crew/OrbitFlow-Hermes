"""Pull-based live journal delivery; no collector or per-client event queue."""
import asyncio
import json
import time

from starlette.concurrency import run_in_threadpool


async def stream_events(jobs, job_id, cursor, request, authorize, *,
                        poll_seconds=1, lifetime_seconds=60, on_error=None):
    """Deliver a fixed recoverable stream error without exposing journal exceptions.

    Diagnostic callbacks receive the exception only for sanitized module logging.
    A failed diagnostic sink never escapes into an uncontrolled ASGI traceback.
    No journal ID is invented; reconnect resumes at the client's last committed ID.
    """
    try:
        async for chunk in _stream_events(jobs,job_id,cursor,request,authorize,
                poll_seconds=poll_seconds,lifetime_seconds=lifetime_seconds):
            yield chunk
    except Exception as exc:
        if on_error is not None:
            try:
                await run_in_threadpool(on_error,exc)
            except Exception:
                pass
        yield 'event: stream_error\ndata: {"code":"EVENT_STREAM_UNAVAILABLE","retryable":true}\n\n'


async def _stream_events(jobs, job_id, cursor, request, authorize, *,
                        poll_seconds=1, lifetime_seconds=60):
    """Replay then tail committed events, closing after terminal drain or 60s.

    Each pull holds at most one 1000-row page; slow clients exert backpressure
    through ASGI send. Connections never hold a transaction while waiting.
    Revalidate authorization per page/poll, without returning auth exceptions
    after response headers have been sent. Clients reconnect with the last ID.
    """
    deadline = time.monotonic() + lifetime_seconds
    yield 'retry: 1000\n\n'
    while time.monotonic() < deadline:
        if await request.is_disconnected():
            return
        try:
            await run_in_threadpool(authorize)
        except Exception:
            yield 'event: authorization_expired\ndata: {}\n\n'
            return
        page = await run_in_threadpool(jobs.events, job_id, cursor)
        if page:
            for event in page:
                if await request.is_disconnected():
                    return
                cursor = event['event_id']
                yield f"id: {cursor}\nevent: {event['kind']}\ndata: {json.dumps(event)}\n\n"
            continue
        state = await run_in_threadpool(jobs.get, job_id)
        if state is None:
            return
        if state['state'] not in {'queued', 'running'}:
            # Terminal transition may have committed between page and status
            # reads. Drain it before closing; no more outcomes follow terminal.
            if await run_in_threadpool(jobs.events, job_id, cursor):
                continue
            return
        yield ': heartbeat\n\n'
        await asyncio.sleep(poll_seconds)
