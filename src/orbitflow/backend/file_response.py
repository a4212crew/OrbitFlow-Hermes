"""Descriptor-owning binary response, including failures before body iteration."""
from starlette.responses import StreamingResponse
from starlette.requests import ClientDisconnect


class FileStreamResponse(StreamingResponse):
    def __init__(self,file,size,*,filename='protected-artifact.bin',media_type='application/octet-stream',on_error=None,content=None,authorize=None):
        self.file,self.on_error,self.authorize=file,on_error,authorize
        def chunks():
            for block in iter(lambda:file.read(65536),b''):
                if authorize is not None:authorize()
                yield block
        super().__init__(chunks() if content is None else content,media_type=media_type,headers={'Cache-Control':'no-store',
            'X-Content-Type-Options':'nosniff','Content-Length':str(size),
            'Content-Disposition':'attachment; filename="'+filename+'"'})

    async def __call__(self,scope,receive,send):
        if self.authorize is not None:
            scope.setdefault('state',{})['_download_guard']=(self.authorize,self.on_error)
        try:await super().__call__(scope,receive,send)
        except Exception as exc:
            if self.on_error is not None:
                try:self.on_error(exc)
                except Exception:pass
            # Do not let a raw storage/transport exception reach server tracebacks.
            raise ClientDisconnect() from None
        finally:self.file.close()


class LiveDownloadAuthorization:
    """Guard the final ASGI send, beyond BaseHTTPMiddleware's internal buffering.

    The descriptor-owning response also checks before yield. This outer check
    prevents a previously prepared chunk escaping after a slow send and revocation.
    No secret-bearing exception is allowed to reach an uncontrolled server logger.
    """
    def __init__(self,app):
        self.app=app

    async def __call__(self,scope,receive,send):
        from starlette.concurrency import run_in_threadpool
        async def guarded_send(message):
            guard=scope.get('state',{}).get('_download_guard')
            if message['type']=='http.response.body' and message.get('body') and guard is not None:
                authorize,on_error=guard
                try:await run_in_threadpool(authorize)
                except Exception as exc:
                    if on_error is not None:
                        try:await run_in_threadpool(on_error,exc)
                        except Exception:pass
                    raise ClientDisconnect() from None
            await send(message)
        await self.app(scope,receive,guarded_send)
