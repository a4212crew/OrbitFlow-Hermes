"""Backend HTTP foundation. Saved reads perform no transport operations.

Only implemented resources are registered. This module is not yet the complete
approved backend program; jobs/configuration routes must not be inferred.
"""
import hmac
import time
from uuid import uuid4
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.exceptions import HTTPException

from orbitflow.logging import module_logger
from .security import Accounts, digest, audit
from orbitflow.inventory.sqlite_store import SqliteInventoryStore
from orbitflow.models import DeviceContext
from .projection import ProjectionService
from .schemas import SavedObservation, SavedInterface, SavedForwarding, SavedVlanObject


class Login(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=1024)


class TargetUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: SecretStr = Field(min_length=1, max_length=1024)
    password: SecretStr = Field(min_length=1, max_length=1024)
    secret: SecretStr | None = Field(default=None, max_length=1024)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    management_ips: list[str] = Field(min_length=1, max_length=1500)


class TargetList(BaseModel):
    items: list[str]


class JobOutcome(BaseModel):
    position: int
    management_ip: str
    status: Literal['refreshed', 'failed']
    stage: str
    error_category: Literal['device_failure'] | None
    attempted_at: str


class InventoryJob(BaseModel):
    job_id: str
    state: Literal['queued', 'running', 'completed', 'partial', 'failed', 'interrupted']
    run_path: str | None
    error_category: Literal['refresh_failed'] | None
    outcomes: list[JobOutcome]
    succeeded: int
    failed: int
    requested: int
    completed: int
    unfinished: int
    collection_state: Literal['not_started', 'collecting', 'complete', 'incomplete']


class Identity(BaseModel):
    user_id: str
    role: str


class LoginResult(BaseModel):
    csrf_token: str
    expires_in: int = 28800


class PublicError(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorEnvelope(BaseModel):
    error: PublicError


class APIError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def create_app(database, *, log_root='outputs/logs', secure_cookies=True, workbook='data/input/devices.xlsx'):
    """Create one managed ASGI worker using an explicitly initialized database.

    Secure cookies require HTTPS; disable only in loopback deterministic tests.
    Neither import nor a saved GET initializes inventory or connects to a device.
    """
    app = FastAPI(title='OrbitFlow backend foundation (unreleased)', version='0.1.0', docs_url=None, redoc_url=None,
                  responses={code: {'model': ErrorEnvelope} for code in (401, 403, 404, 422, 500, 503)})
    accounts = Accounts(database)

    def log_failure(request, channel):
        # This secondary diagnostic never changes a committed public outcome.
        # Protected mutations have their own mandatory same-transaction audit.
        try:
            with database.transaction() as connection:
                audit(connection, getattr(request.state, 'actor_id', '-'),
                      channel + '_log_unavailable', request.state.request_id, 'failed')
        except Exception:
            pass

    def authentication_event(request, event, result):
        try:
            with module_logger('security', 'authentication', log_root=log_root) as (logger, _):
                logger.info(event, extra={'request_id': request.state.request_id,
                                         'actor_id': getattr(request.state, 'actor_id', '-'),
                                         'result': result, 'run_diagnostic': True})
        except Exception:
            log_failure(request, 'authentication')

    def error(request, status, code, message):
        request.state.error_code = code
        return JSONResponse({'error': {'code': code, 'message': message,
                                       'request_id': request.state.request_id}}, status_code=status)

    @app.exception_handler(APIError)
    async def known(request, exc):
        return error(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return error(request, 422, 'INVALID_INPUT', 'Request validation failed.')

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error(request, exc.status_code, 'HTTP_ERROR', 'Request could not be completed.')

    @app.middleware('http')
    async def access(request, call_next):
        request.state.request_id = str(uuid4())
        started = time.monotonic()
        # Detect an unavailable access sink before dispatching a mutation.
        try:
            with module_logger('api', 'access', log_root=log_root) as (logger, _):
                logger.info('request_started', extra={'event': 'request_started',
                            'request_id': request.state.request_id, 'run_diagnostic': True})
        except Exception:
            log_failure(request, 'access')
            response = error(request, 503, 'LOGGING_UNAVAILABLE', 'Access recording is unavailable.')
            response.headers['X-Request-ID'] = request.state.request_id
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Content-Type-Options'] = 'nosniff'
            return response
        try:
            response = await call_next(request)
        except Exception as exc:
            exception_id = str(uuid4())
            try:
                with module_logger('api', 'exceptions', log_root=log_root) as (logger, _):
                    logger.error('HTTP operation failed', exc_info=(type(exc), exc, exc.__traceback__),
                                 extra={'request_id': request.state.request_id, 'exception_id': exception_id,
                                        'run_diagnostic': True})
            except Exception:
                # Never let a logger failure reach Uvicorn's raw traceback logger.
                response = error(request, 503, 'LOGGING_UNAVAILABLE', 'Diagnostic recording is unavailable.')
            else:
                response = error(request, 500, 'INTERNAL_ERROR', 'Operation failed. Contact an administrator.')
        response.headers['X-Request-ID'] = request.state.request_id
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        route = request.scope.get('route')
        try:
            with module_logger('api', 'access', log_root=log_root) as (logger, _):
                logger.info('request_completed', extra={
                    'event': 'request_completed', 'request_id': request.state.request_id,
                    'method': request.method if request.method in {'GET','POST','PUT','PATCH','DELETE','OPTIONS','HEAD'} else 'OTHER',
                    'route': route.path if route else '[unmatched]', 'http_status': response.status_code,
                    'duration_ms': round((time.monotonic() - started) * 1000, 3),
                    'actor_id': getattr(request.state, 'actor_id', '-'),
                    'error_code': getattr(request.state, 'error_code', '-'),
                    'result': 'success' if response.status_code < 400 else 'rejected' if response.status_code < 500 else 'failed',
                    'run_diagnostic': True})
        except Exception:
            log_failure(request, 'access')
            response.headers['X-Logging-Status'] = 'degraded'
        return response

    def authorize(request, *, admin=False):
        token = request.cookies.get('__Host-orbitflow' if secure_cookies else 'orbitflow', '')
        actor = accounts.resolve(token)
        if actor is None:
            raise APIError(401, 'AUTHENTICATION_REQUIRED', 'Sign in to continue.')
        request.state.actor_id = actor[0]
        if admin and actor[1] != 'admin':
            raise APIError(403, 'PERMISSION_DENIED', 'Administrator permission is required.')
        if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
            supplied = request.headers.get('X-CSRF-Token', '')
            if not hmac.compare_digest(digest(supplied), actor[2]):
                raise APIError(403, 'CSRF_REQUIRED', 'A valid CSRF token is required.')
        return actor

    @app.post('/api/v1/auth/login', response_model=LoginResult)
    async def login(body: Login, request: Request):
        result = accounts.login(body.username, body.password.get_secret_value())
        if result is None:
            authentication_event(request, 'login_rejected', 'rejected')
            raise APIError(401, 'INVALID_CREDENTIALS', 'Sign in failed.')
        token, csrf = result
        request.state.actor_id = accounts.resolve(token)[0]
        authentication_event(request, 'login_succeeded', 'success')
        response = JSONResponse({'csrf_token': csrf, 'expires_in': 28800})
        response.set_cookie('__Host-orbitflow' if secure_cookies else 'orbitflow', token,
                            secure=secure_cookies, httponly=True, samesite='strict', max_age=28800, path='/')
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/api/v1/auth/me', response_model=Identity)
    async def me(request: Request):
        actor = authorize(request)
        return {'user_id': actor[0], 'role': actor[1]}

    @app.post('/api/v1/auth/logout', status_code=204)
    async def logout(request: Request):
        actor = authorize(request)
        cookie = '__Host-orbitflow' if secure_cookies else 'orbitflow'
        accounts.logout(request.cookies.get(cookie, ''), actor[0])
        from fastapi import Response
        response = Response(status_code=204)
        response.delete_cookie(cookie, path='/', secure=secure_cookies, httponly=True, samesite='strict')
        return response

    @app.get('/api/v1/devices')
    async def devices(request: Request):
        # Until device scopes are implemented, saved observations are admin-only.
        authorize(request, admin=True)
        from orbitflow.inventory.store import _serialize
        return {'items': [_serialize(context) for context in SqliteInventoryStore(database).contexts()]}

    @app.get('/api/v1/targets', response_model=TargetList)
    async def targets(request: Request):
        authorize(request, admin=True)
        from .workbook import WorkbookTargets
        try:
            return {'items': WorkbookTargets(database, workbook).addresses()}
        except (ValueError, OSError):
            raise APIError(503, 'WORKBOOK_UNAVAILABLE', 'Target workbook requires operator review.')

    @app.put('/api/v1/targets/{management_ip}', status_code=204,
             responses={409: {'model': ErrorEnvelope, 'description': 'Publication outcome unknown; reconcile before resubmitting credentials'}})
    async def update_target(management_ip: str, body: TargetUpdate, request: Request):
        actor = authorize(request, admin=True)
        from .workbook import WorkbookTargets, PublicationUnknown
        try:
            WorkbookTargets(database, workbook).put(actor[0], management_ip,
                body.username.get_secret_value(), body.password.get_secret_value(),
                body.secret.get_secret_value() if body.secret is not None else None)
        except PublicationUnknown:
            raise APIError(409, 'PUBLICATION_UNKNOWN', 'Reconciliation required: read targets and request operator journal review before resubmitting credentials.')
        except (ValueError, OSError):
            raise APIError(422, 'INVALID_TARGET', 'Target update failed; review workbook and audit status.')
        from fastapi import Response
        return Response(status_code=204)

    @app.post('/api/v1/inventory-refresh-jobs', response_model=InventoryJob, status_code=202)
    async def refresh_job(body: RefreshRequest, request: Request):
        actor = authorize(request, admin=True)
        from .jobs import InventoryJobs, QueueFull
        jobs = InventoryJobs(database, workbook, log_root=log_root)
        try:
            job_id = jobs.submit(actor[0], body.management_ips)
        except QueueFull:
            raise APIError(503, 'QUEUE_FULL', 'Inventory queue is full; retry later.')
        except (ValueError, OSError):
            raise APIError(422, 'INVALID_TARGETS', 'Select unique authorized workbook targets.')
        return jobs.get(job_id)

    @app.get('/api/v1/inventory-refresh-jobs/{job_id}', response_model=InventoryJob)
    async def refresh_job_status(job_id: str, request: Request):
        authorize(request, admin=True)
        from .jobs import InventoryJobs
        result = InventoryJobs(database, workbook).get(job_id)
        if result is None:
            raise APIError(404, 'JOB_NOT_FOUND', 'Inventory refresh job was not found.')
        return result

    @app.get('/api/v1/inventory-refresh-jobs/{job_id}/events', response_class=Response,
             responses={200: {'content': {'text/event-stream': {}},
                              'description': 'Bounded durable SSE replay; reconnect using Last-Event-ID.'}})
    async def refresh_job_events(job_id: str, request: Request):
        import json
        from .jobs import InventoryJobs
        authorize(request, admin=True)
        jobs = InventoryJobs(database, workbook)
        if jobs.get(job_id) is None:
            raise APIError(404, 'JOB_NOT_FOUND', 'Inventory refresh job was not found.')
        try:
            cursor = int(request.headers.get('Last-Event-ID', '0'))
            if cursor < 0 or cursor > 9223372036854775807:
                raise ValueError()
        except ValueError:
            raise APIError(422, 'INVALID_EVENT_CURSOR', 'Use a nonnegative event ID.')
        events = jobs.events(job_id, cursor)
        body = 'retry: 1000\n\n' + ''.join(
            f"id: {item['event_id']}\nevent: {item['kind']}\ndata: {json.dumps(item)}\n\n" for item in events)
        return Response(body, media_type='text/event-stream',
                        headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})

    @app.get('/api/v1/system/health')
    async def health(request: Request):
        authorize(request, admin=True)
        with database.engine.connect() as connection:
            connection.exec_driver_sql('SELECT 1').scalar_one()
        return {'status': 'ok'}

    def require_device(device_id):
        with database.engine.connect() as connection:
            row = connection.exec_driver_sql('SELECT facts FROM devices WHERE device_id=?', (device_id,)).first()
        if row is None:
            raise APIError(404, 'DEVICE_NOT_FOUND', 'Saved device was not found.')
        return row[0]

    @app.get('/api/v1/devices/{device_id}', response_model=DeviceContext)
    async def device(device_id: str, request: Request):
        authorize(request, admin=True)
        import json
        return json.loads(require_device(device_id))

    def saved(request, device_id, capability):
        authorize(request, admin=True)
        require_device(device_id)
        return ProjectionService(database).saved(device_id, capability)

    @app.get('/api/v1/devices/{device_id}/interfaces', response_model=SavedObservation[SavedInterface])
    async def interfaces(device_id: str, request: Request):
        return saved(request, device_id, 'interfaces')

    @app.get('/api/v1/devices/{device_id}/forwarding', response_model=SavedObservation[SavedForwarding])
    async def forwarding(device_id: str, request: Request):
        return saved(request, device_id, 'forwarding')

    @app.get('/api/v1/devices/{device_id}/vlan-objects', response_model=SavedObservation[SavedVlanObject])
    async def vlan_objects(device_id: str, request: Request):
        return saved(request, device_id, 'vlan_objects')

    return app
