"""Bound decoded ASGI request bodies before JSON validation or secret processing."""
from starlette.responses import JSONResponse
from threading import Lock
import asyncio
import math


class RequestBodyLimit:
    """One bounded body buffer; Content-Length is never trusted as the sole bound."""
    def __init__(self, app, limit=16*1024*1024, concurrency=64,body_timeout=30):
        self.validate(limit,concurrency,body_timeout)
        self.body_timeout=body_timeout
        self.app,self.limit=app,limit
        self.concurrency,self.active,self.lock=concurrency,0,Lock()

    @staticmethod
    def validate(limit,concurrency,body_timeout):
        if type(limit) is not int or not 1<=limit<=64*1024*1024:
            raise ValueError('Invalid request byte limit')
        if type(concurrency) is not int or not 1<=concurrency<=1024:raise ValueError('Invalid request admission limit')
        if type(body_timeout) not in (int,float) or not math.isfinite(body_timeout) or not 0<body_timeout<=300:raise ValueError('Invalid body read timeout')

    async def __call__(self, scope, receive, send):
        if scope['type']!='http':
            return await self.app(scope,receive,send)
        with self.lock:
            admitted=self.active<self.concurrency
            if admitted:self.active+=1
        if not admitted:
            state=scope.setdefault('state',{});state['error_code']='REQUEST_LIMIT'
            return await JSONResponse({'error':{'code':'REQUEST_LIMIT','message':'Service request capacity is full; retry later.','request_id':state.get('request_id','-')}},status_code=503)(scope,receive,send)
        try:return await self._request(scope,receive,send)
        finally:
            with self.lock:self.active-=1

    async def _request(self,scope,receive,send):
        lengths=[value for name,value in scope.get('headers',[]) if name.lower()==b'content-length']
        transfer=any(name.lower()==b'transfer-encoding' for name,_ in scope.get('headers',[]))
        async def reject(status,code):
            state=scope.setdefault('state',{})
            state['error_code']=code
            response=JSONResponse({'error':{'code':code,'message':'Request body exceeds the service limit.' if status==413 else 'Request body deadline exceeded.' if status==408 else 'Invalid request framing.',
                'request_id':state.get('request_id','-')}},status_code=status)
            await response(scope,receive,send)
        if len(lengths)>1 or (lengths and (not lengths[0].isdigit() or transfer)):
            return await reject(400,'INVALID_REQUEST_FRAMING')
        if lengths and (len(lengths[0])>10 or int(lengths[0])>self.limit):
            return await reject(413,'REQUEST_TOO_LARGE')
        body=bytearray()
        deadline=asyncio.get_running_loop().time()+self.body_timeout
        while True:
            remaining=deadline-asyncio.get_running_loop().time()
            if remaining<=0:return await reject(408,'REQUEST_TIMEOUT')
            try:message=await asyncio.wait_for(receive(),remaining)
            except TimeoutError:return await reject(408,'REQUEST_TIMEOUT')
            if message['type']=='http.disconnect':return
            chunk=message.get('body',b'')
            if len(body)+len(chunk)>self.limit:
                return await reject(413,'REQUEST_TOO_LARGE')
            body.extend(chunk)
            if not message.get('more_body',False):break
        if lengths and len(body)!=int(lengths[0]):
            return await reject(400,'INVALID_REQUEST_FRAMING')
        delivered=False
        async def bounded_receive():
            nonlocal delivered
            if delivered:return await receive()
            delivered=True
            return dict(type='http.request',body=bytes(body),more_body=False)
        await self.app(scope,bounded_receive,send)
