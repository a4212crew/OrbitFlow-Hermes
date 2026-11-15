"""Nonwaiting per-service/per-account admission for bounded live SSE resources."""
from threading import Lock

from fastapi.responses import StreamingResponse


class StreamAdmission:
    def __init__(self, limit=32, per_actor=8):
        if type(limit) is not int or not 1 <= limit <= 256 or type(per_actor) is not int or not 1 <= per_actor <= limit:
            raise ValueError('Invalid stream admission limits')
        self.limit,self.per_actor=limit,per_actor
        self._lock=Lock()
        self._actors={}
        self._active=0

    def acquire(self, actor_id):
        """Return an idempotent release callback, or None without queueing waiters."""
        with self._lock:
            if self._active >= self.limit or self._actors.get(actor_id,0) >= self.per_actor:
                return None
            self._active+=1
            self._actors[actor_id]=self._actors.get(actor_id,0)+1
        released=False
        def release():
            nonlocal released
            with self._lock:
                if released:
                    return
                released=True
                self._active-=1
                remaining=self._actors[actor_id]-1
                if remaining:
                    self._actors[actor_id]=remaining
                else:
                    del self._actors[actor_id]
        return release


class AdmittedStream(StreamingResponse):
    """Release admission even if ASGI send fails before body iteration starts."""
    def __init__(self, *args, release, **kwargs):
        super().__init__(*args,**kwargs)
        self._release=release

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope,receive,send)
        finally:
            self._release()
