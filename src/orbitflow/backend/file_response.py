"""Descriptor-owning binary response, including failures before body iteration."""
from starlette.responses import StreamingResponse
from starlette.requests import ClientDisconnect


class FileStreamResponse(StreamingResponse):
    def __init__(self,file,size,*,filename='protected-artifact.bin',media_type='application/octet-stream',on_error=None,content=None):
        self.file,self.on_error=file,on_error
        def chunks():
            for block in iter(lambda:file.read(65536),b''):yield block
        super().__init__(chunks() if content is None else content,media_type=media_type,headers={'Cache-Control':'no-store',
            'X-Content-Type-Options':'nosniff','Content-Length':str(size),
            'Content-Disposition':'attachment; filename="'+filename+'"'})

    async def __call__(self,scope,receive,send):
        try:await super().__call__(scope,receive,send)
        except Exception as exc:
            if self.on_error is not None:
                try:self.on_error(exc)
                except Exception:pass
            # Do not let a raw storage/transport exception reach server tracebacks.
            raise ClientDisconnect() from None
        finally:self.file.close()
