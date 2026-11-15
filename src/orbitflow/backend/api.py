"""Integrated backend API v1. Saved reads perform no transport operations.

Protected writes reuse the existing deterministic execution/approval services.
"""
import hmac
import time
import sqlite3
from uuid import uuid4
from typing import Literal

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.exceptions import HTTPException

from orbitflow.logging import module_logger
from .security import Accounts, digest, audit
from orbitflow.inventory.sqlite_store import SqliteInventoryStore
from orbitflow.models import DeviceContext
from .projection import ProjectionService
from .schemas import SavedObservation, SavedInterface, SavedForwarding, SavedVlanObject, SavedMacObservation, SavedVlanMacObservation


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


class BackupRequest(RefreshRequest):
    pass


class CoreRequest(RefreshRequest):
    capabilities: list[Literal['interfaces','forwarding','vlan_objects']] = Field(default_factory=lambda:['interfaces','forwarding','vlan_objects'], min_length=1, max_length=3)
    scopes: dict[Literal['interfaces','forwarding','vlan_objects'], str | None] = Field(default_factory=dict)


class MacRequest(RefreshRequest):
    mac: str | None = Field(default=None,max_length=32)
    vlan: int | None = Field(default=None,strict=True,ge=1,le=4094)
    xr_location: str = Field(default='0/RP0/CPU0',max_length=32)


class ComplianceRequest(RefreshRequest):
    policy: dict


class TargetList(BaseModel):
    items: list[str]


class JobOutcome(BaseModel):
    position: int
    management_ip: str
    status: Literal['refreshed', 'failed']
    stage: str
    error_category: Literal['device_failure','permission_denied','incomplete_scope'] | None
    attempted_at: str


class InventoryJob(BaseModel):
    job_id: str
    state: Literal['queued', 'running', 'completed', 'partial', 'failed', 'interrupted','cancelled']
    cancellation_requested: bool
    run_path: str | None
    error_category: Literal['refresh_failed','collection_failed','cancelled'] | None
    outcomes: list[JobOutcome]
    succeeded: int
    failed: int
    requested: int
    completed: int
    unfinished: int
    collection_state: Literal['not_started', 'collecting', 'complete', 'incomplete']


class CapabilityOutcome(BaseModel):
    position: int
    management_ip: str
    device_id: str | None
    capability: Literal['interfaces','forwarding','vlan_objects','mac','mac_vlan','compliance','backup']
    scope: str | None
    status: Literal['success','failed','incomplete','not_collected']
    projection_status: Literal['pending','published','superseded','failed','incomplete','not_applicable']


class CoreJob(InventoryJob):
    capabilities: list[Literal['interfaces','forwarding','vlan_objects']]
    scopes: dict[str,str | None]
    capability_outcomes: list[CapabilityOutcome]
    projection_state: Literal['not_started','pending','complete','incomplete']


class ComplianceJob(CoreJob):
    kind: Literal['compliance']
    capabilities: list[Literal['compliance']]
    scopes: dict[str,str | None]
    policy_digest: str


class BackupJob(CoreJob):
    kind: Literal['backup']
    capabilities: list[Literal['backup']]


class MacJob(InventoryJob):
    kind: Literal['mac']
    mac: str | None
    vlan: int | None
    xr_location: str
    capabilities: list[Literal['mac','mac_vlan']]
    scopes: dict[str,str | None]
    capability_outcomes: list[CapabilityOutcome]
    projection_state: Literal['not_started','pending','complete','incomplete']


class Identity(BaseModel):
    user_id: str
    role: str


class AccountInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    role: Literal['admin','operator','viewer']
    disabled: bool = Field(default=False, strict=True)
    password: SecretStr | None = None


class Account(Identity):
    username: str
    disabled: bool


class AccountList(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[Account]


class GroupInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_ids: list[str] = Field(default_factory=list, max_length=1000)
    device_ids: list[str] = Field(default_factory=list, max_length=1500)


class DeviceGroup(GroupInput):
    group_id: str
    name: str


class GroupList(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[DeviceGroup]


class DevicePage(BaseModel):
    items: list[DeviceContext]
    total: int
    offset: int
    limit: int


class PlanImport(BaseModel):
    model_config=ConfigDict(extra='forbid')
    content: SecretStr = Field(max_length=8*1024*1024)
    source_run_id: str | None = Field(default=None,max_length=128)


class PlanReview(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_digest: str = Field(pattern=r'^[a-f0-9]{64}$')
    expected_version: int = Field(ge=0)
    decisions: dict[str,Literal['Pending','Approve','Reject']] = Field(max_length=5000)


class PlanReviewInfo(BaseModel):
    decisions: dict[str,Literal['Pending','Approve','Reject']]
    digest: str
    created_at: str


class DraftRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    template_id: str
    inputs: dict
    sheet_order: int = Field(default=0,ge=0,le=22,strict=True)
    row: int | None = Field(default=None,ge=3,le=5002,strict=True)
    row_id: str | None = Field(default=None,max_length=128)
    source_inputs: dict | None = None


class DraftInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    requests: list[DraftRequest] = Field(min_length=1,max_length=5000)
    layout: list[str] | None = Field(default=None,max_length=23)


class DraftVersion(DraftInput):
    expected_version: int = Field(ge=1,strict=True)


class DraftBuild(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_version: int = Field(ge=1,strict=True)
    source_run_id: str | None = Field(default=None,max_length=128)
    max_evidence_age: int = Field(default=3600,ge=1,le=86400,strict=True)


class ConfigurationObservationRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_version: int = Field(ge=1,strict=True)


class ConfigurationObservationOutcome(BaseModel):
    position: int
    management_ip: str
    status: Literal['success','failed']


class ConfigurationObservationJob(BaseModel):
    job_id: str
    draft_id: str
    version: int
    actor_id: str
    requested: int
    state: Literal['queued','running','completed','partial','failed','interrupted','cancelled']
    cancellation_requested: bool
    collection_complete: bool | None
    completed: int
    succeeded: int
    failed: int
    unfinished: int
    run_id: str | None
    outcomes: list[ConfigurationObservationOutcome]
    created_at: str
    updated_at: str


class DraftInfo(BaseModel):
    draft_id: str
    actor_id: str
    version: int
    created_at: str
    updated_at: str
    request_digest: str
    requests: list[dict]
    layout: list[str]


class ConfigurationTemplate(BaseModel):
    template_id: str
    family: str
    function: str
    required: list[str]
    optional: list[str]
    sheet: str
    execution_family_supported: bool


class ConfigurationCatalogue(BaseModel):
    version: str
    items: list[ConfigurationTemplate]


class ExecutionSettings(BaseModel):
    model_config=ConfigDict(extra='forbid')
    max_concurrent_devices: int = Field(default=1,ge=1,le=10,strict=True)
    command_timeout: float = Field(default=30.0,gt=0,le=3600,allow_inf_nan=False)
    save_timeout: float = Field(default=300.0,gt=0,le=3600,allow_inf_nan=False)
    connection_start_interval: float = Field(default=1.0,ge=0,le=60,allow_inf_nan=False)
    connection_retry_delay: float = Field(default=5.0,ge=0,le=60,allow_inf_nan=False)


class ExecutionPreparation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_digest: str = Field(pattern=r'^[a-f0-9]{64}$')
    expected_version: int = Field(ge=1,strict=True)
    settings: ExecutionSettings = Field(default_factory=ExecutionSettings)


class ExecutionConfirmation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    summary_digest: str = Field(pattern=r'^[a-f0-9]{64}$')
    apply: bool = Field(strict=True)


class ConfigurationOperation(BaseModel):
    run_id: str | None
    actor_id: str
    operation_id: str
    plan_id: str
    review_version: int
    plan_digest: str
    state: Literal['preparing','awaiting_confirmation','queued','running','completed','unknown','cancelled','preparation_failed']
    summary_digest: str | None
    summary: dict | None
    cancellation_requested: bool
    requires_review: bool
    started_at: str | None
    created_at: str
    updated_at: str


class ConfigurationRowOutcome(BaseModel):
    row_id: str
    status: str
    error_category: str | None
    verification_status: str | None


class ConfigurationDeviceOutcome(BaseModel):
    position: int
    management_ip: str
    rows: list[ConfigurationRowOutcome]
    save_status: str


class ConfigurationOutcomePage(BaseModel):
    items: list[ConfigurationDeviceOutcome]
    total: int
    limit: int
    offset: int


class ConfigurationOperationEvent(BaseModel):
    event_id: int
    state: str
    created_at: str


class ConfigurationOperationPage(BaseModel):
    items: list[ConfigurationOperation]
    total: int
    limit: int
    offset: int


class ConfigurationPlanInfo(BaseModel):
    plan_id: str
    actor_id: str
    digest: str
    source_run_id: str | None
    version: int
    created_at: str
    execution_authorized: Literal[False]
    review: PlanReviewInfo | None


class ConfigurationPlanContent(ConfigurationPlanInfo):
    content: str


class ComplianceFinding(BaseModel):
    policy_id: str
    rule_id: str
    interface: str | None
    status: Literal['compliant','non_compliant','not_applicable','unable_to_assess']
    configuration_health: Literal['healthy','wrong_configuration','unable_to_assess']
    missing_vlans: list[int]
    missing_objects: list[str]
    reason: str


class ComplianceAssessment(BaseModel):
    assessment_id: str
    source_run_id: str
    position: int
    device_id: str
    policy_id: str
    policy_digest: str
    evidence_digest: str
    observed_at: str
    disposition: Literal['published','superseded','failed','incomplete']
    findings: list[ComplianceFinding]


class ComplianceAttempt(BaseModel):
    observed_at: str
    source_run_id: str
    status: Literal['published','superseded','failed','incomplete']


class SavedCompliance(BaseModel):
    data_available: bool
    policy_id: str
    policy_digest: str
    assessment: ComplianceAssessment | None
    latest_attempt: ComplianceAttempt | None


class ComplianceHistory(BaseModel):
    items: list[ComplianceAssessment]
    total: int
    limit: int
    offset: int


class BackupInfo(BaseModel):
    backup_id: str
    source_run_id: str
    position: int
    device_id: str
    observed_at: str
    sha256: str
    size_bytes: int


class BackupAttempt(BaseModel):
    source_run_id: str
    position: int
    device_id: str
    observed_at: str
    status: Literal['success','failed']
    stage: str


class BackupAttemptPage(BaseModel):
    items: list[BackupAttempt]
    total: int
    limit: int
    offset: int


class BackupPage(BaseModel):
    latest_attempt: BackupAttempt | None
    items: list[BackupInfo]
    total: int
    limit: int
    offset: int


class StorageUsage(BaseModel):
    total_bytes: int
    free_bytes: int


class ProtectedArtifact(BaseModel):
    artifact_id: str
    run_id: str
    kind: str
    sha256: str
    size_bytes: int
    available: bool


class ProtectedArtifactPage(BaseModel):
    items: list[ProtectedArtifact]
    total: int
    limit: int
    offset: int


class RunDiscoveryCandidate(BaseModel):
    candidate_id: str
    source_run_id: str
    task: str
    collection_complete: bool
    fingerprint: str
    registered_run_id: str | None


class RunDiscovery(BaseModel):
    items: list[RunDiscoveryCandidate]
    truncated: bool


class RunAdoption(BaseModel):
    model_config=ConfigDict(extra='forbid')
    candidate_id: str = Field(pattern=r'^[0-9a-f]{64}$')
    fingerprint: str = Field(pattern=r'^[0-9a-f]{64}$')


class LegacyPlanRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    request: dict


class LegacyPlanInfo(BaseModel):
    plan_id: str
    actor_id: str
    digest: str
    created_at: str
    plan: dict
    execution_authorized: Literal[False]


class LegacyDecision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    operation_id: str = Field(pattern=r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
    expected_digest: str = Field(pattern=r'^[0-9a-f]{64}$')
    decision: Literal['approved','rejected','expired']
    expires_at: str | None = Field(default=None,max_length=64)


class LegacyDecisionResult(BaseModel):
    operation_id: str
    plan_id: str
    digest: str
    state: Literal['completed']
    decision: Literal['approved','rejected','expired']
    expires_at: str | None


class LegacyHistory(BaseModel):
    plan_id: str
    digest: str
    items: list[dict]
    total: int
    limit: int
    offset: int


class LegacyVerification(BaseModel):
    plan_id: str
    digest: str
    status: Literal['approved']
    actor: str
    expires_at: str
    execution_authorized: Literal[False]


class ManualRow(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_row: int = Field(ge=2)
    management_ip: str = Field(min_length=1,max_length=45)
    commands: SecretStr = Field(min_length=1,max_length=32767)


class ManualCapture(BaseModel):
    model_config = ConfigDict(extra='forbid',allow_inf_nan=False)
    first_response: float = Field(default=10.0,gt=0,le=300)
    inactivity: float = Field(default=1.0,gt=0,le=300)
    maximum: float = Field(default=30.0,gt=0,le=300)
    setup_timeout: float = Field(default=30.0,gt=0,le=300)
    save_timeout: float = Field(default=60.0,gt=0,le=300)


class ManualPreparation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    rows: list[ManualRow] = Field(min_length=1,max_length=1500)
    password: SecretStr = Field(min_length=1,max_length=1024)
    concurrency: int = Field(default=1,ge=1,le=5)
    settings: ManualCapture = Field(default_factory=ManualCapture)


class ManualConfirmation(ManualPreparation):
    summary_digest: str = Field(pattern=r'^[0-9a-f]{64}$')
    apply: bool = Field(strict=True)


class ManualOutcome(BaseModel):
    source_row: int
    management_ip: str
    status: str
    attempted: int
    total: int
    save: str
    unsafe_cleanup: bool


class ManualOutcomePage(BaseModel):
    items: list[ManualOutcome]
    total: int
    limit: int
    offset: int


class ManualOperation(BaseModel):
    operation_id: str
    actor_id: str
    summary_digest: str
    summary: dict
    state: Literal['awaiting_confirmation','running','completed','partial','unknown','cancelled']
    cancellation_requested: bool
    requires_review: bool
    run_id: str | None
    created_at: str
    updated_at: str
    expires_at: str


class SystemHealth(BaseModel):
    status: Literal['ok','degraded']
    database: Literal['available']
    schema_revision: str
    worker: Literal['running','not_running','unavailable','unsupported']
    jobs: dict[str,int]
    configuration_operations: dict[str,int]
    configuration_observation_jobs: dict[str,int]
    manual_operations: dict[str,int]
    storage: StorageUsage | None


class TeleportReadiness(BaseModel):
    configured: bool
    ready: bool
    reachability_tested: Literal[False]


class RunInfo(BaseModel):
    artifact_count: int
    artifact_size_bytes: int
    module: str
    collection_complete: bool | None
    run_id: str
    source_job_id: str | None
    source_run_id: str
    origin: Literal['cli','backend']
    protected: bool
    deleted_at: str | None
    task: str
    state: str
    projection_state: Literal['pending','complete','incomplete','not_applicable']
    availability: Literal['available','unavailable','deleted']
    size_bytes: int | None
    created_at: str
    updated_at: str


class RunSummary(BaseModel):
    total: int
    available: int
    unavailable: int
    deleted: int
    protected: int
    collection_complete: int
    collection_incomplete: int
    collection_unknown: int
    known_size_bytes: int
    unknown_size_count: int


class RunPage(BaseModel):
    items: list[RunInfo]
    total: int
    limit: int
    offset: int


class ReplayResult(BaseModel):
    run: RunInfo
    processed: int


class RunExport(BaseModel):
    export_id: str
    run_id: str
    state: Literal['started','prepared','ready','failed']
    digest: str | None
    size_bytes: int | None
    created_at: str


class RunExportPage(BaseModel):
    items: list[RunExport]
    total: int
    limit: int
    offset: int


class CleanupSelection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    run_ids: list[str] = Field(min_length=1,max_length=100)


class CleanupConfirmation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmation_digest: str = Field(pattern=r'^[a-f0-9]{64}$')


class CleanupPreviewItem(BaseModel):
    run_id: str
    eligible: bool
    reason: str
    fingerprint: str | None = None


class CleanupPreview(BaseModel):
    operation_id: str
    confirmation_digest: str
    expires_at: float
    items: list[CleanupPreviewItem]


class CleanupResultItem(BaseModel):
    run_id: str
    status: Literal['deleted','denied']
    reason: str


class CleanupResult(BaseModel):
    operation_id: str
    items: list[CleanupResultItem]


class PasswordChange(BaseModel):
    model_config=ConfigDict(extra='forbid')
    current_password: SecretStr = Field(min_length=1,max_length=1024)
    new_password: SecretStr = Field(min_length=12,max_length=1024)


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


def create_app(database, *, log_root='outputs/logs', secure_cookies=True, workbook='data/input/devices.xlsx',
               max_event_streams=32, max_event_streams_per_actor=8,run_roots=None,allowed_origins=(),teleport_readiness=None,manual_profile=None,manual_transport=None,max_request_bytes=16*1024*1024,max_active_requests=64,body_read_timeout=30):
    """Create one managed ASGI worker using an explicitly initialized database.

    Secure cookies require HTTPS; disable only in loopback deterministic tests.
    Neither import nor a saved GET initializes inventory or connects to a device.
    """
    app = FastAPI(title='OrbitFlow Backend API', version='1.0.0', docs_url=None, redoc_url=None,
                  responses={code: {'model': ErrorEnvelope} for code in (400, 401, 403, 404, 408, 413, 422, 500, 503)})
    from urllib.parse import urlsplit
    if not isinstance(allowed_origins,(list,tuple)) or len(allowed_origins)>16:raise ValueError('Invalid CORS origin allowlist')
    for origin in allowed_origins:
        if not isinstance(origin,str) or any(c.isspace() for c in origin):raise ValueError('Invalid CORS origin')
        parsed=urlsplit(origin)
        try:parsed.port
        except ValueError:raise ValueError('Invalid CORS origin port') from None
        if (parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.path or parsed.query or parsed.fragment or origin!=f'https://{parsed.netloc}' or '*' in origin):
            raise ValueError('CORS origins must be exact HTTPS origins')
    if allowed_origins:
        from fastapi.middleware.cors import CORSMiddleware
        # Add before access middleware so even CORS preflights are logged.
        app.add_middleware(CORSMiddleware,allow_origins=list(allowed_origins),allow_credentials=True,
            allow_methods=['GET','POST','PUT','DELETE','OPTIONS'],
            allow_headers=['Content-Type','X-CSRF-Token','Idempotency-Key','Last-Event-ID'],
            expose_headers=['X-Request-ID','X-Logging-Status'])
    from .request_limits import RequestBodyLimit
    # Access middleware is added last/outermost, so rejected bodies are logged.
    RequestBodyLimit.validate(max_request_bytes,max_active_requests,body_read_timeout)
    app.add_middleware(RequestBodyLimit,limit=max_request_bytes,concurrency=max_active_requests,body_timeout=body_read_timeout)
    accounts = Accounts(database)
    from .authorization import AccessPolicy, Administration, AdministrationConflict
    policy, administration = AccessPolicy(database), Administration(database)
    from .stream_admission import StreamAdmission, AdmittedStream
    stream_admission = StreamAdmission(max_event_streams,max_event_streams_per_actor)
    from .runs import RunRegistry,RunConflict,RunUnavailable,ReplayUnrecorded
    run_registry=RunRegistry(database,run_roots)

    def job_response(result, actor):
        # Filesystem provenance is administrative; clients use opaque job IDs.
        return result if actor[1] == 'admin' else dict(result, run_path=None)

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

    def handled_diagnostic(request,exc,code):
        exception_id=str(uuid4())
        try:
            with module_logger('api','exceptions',log_root=log_root) as (logger,_):
                route=request.scope.get('route')
                logger.warning('HTTP operation rejected',exc_info=(type(exc),exc,exc.__traceback__),extra={
                    'request_id':request.state.request_id,'exception_id':exception_id,
                    'actor_id':getattr(request.state,'actor_id','-'),'job_id':getattr(request.state,'job_id','-'),
                    'error_code':code,'workflow':'http_api','stage_id':'handled_error',
                    'route':route.path if route else '[unmatched]','run_diagnostic':True})
        except Exception:log_failure(request,'exceptions')

    @app.exception_handler(APIError)
    async def known(request, exc):
        handled_diagnostic(request,exc,exc.code)
        return error(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        handled_diagnostic(request,exc,'INVALID_INPUT')
        return error(request, 422, 'INVALID_INPUT', 'Request validation failed.')

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        handled_diagnostic(request,exc,'HTTP_ERROR')
        return error(request, exc.status_code, 'HTTP_ERROR', 'Request could not be completed.')

    def cors_headers(request,response):
        # Responses built by outer access/error handling must still expose safe
        # error envelopes to the same configured origins as inner CORS middleware.
        origin=request.headers.get('origin')
        if origin in allowed_origins:
            response.headers['Access-Control-Allow-Origin']=origin
            response.headers['Access-Control-Allow-Credentials']='true'
            response.headers['Access-Control-Expose-Headers']='X-Request-ID, X-Logging-Status'
            response.headers.add_vary_header('Origin')
        return response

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
            return cors_headers(request,response)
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
        if allowed_origins and request.method=='OPTIONS' and response.status_code==400:
            response=error(request,400,'CORS_NOT_ALLOWED','Origin, method or headers are not allowed.')
        response=cors_headers(request,response)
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
                    'job_id': getattr(request.state,'job_id','-'),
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
        from starlette.concurrency import run_in_threadpool
        result = await run_in_threadpool(accounts.login,body.username,body.password.get_secret_value())
        if result is None:
            authentication_event(request, 'login_rejected', 'rejected')
            raise APIError(401, 'INVALID_CREDENTIALS', 'Sign in failed.')
        token, csrf = result
        current = accounts.resolve(token)
        if current is None:
            authentication_event(request, 'login_rejected', 'rejected')
            raise APIError(401, 'INVALID_CREDENTIALS', 'Sign in failed.')
        request.state.actor_id = current[0]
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

    @app.post('/api/v1/auth/password',status_code=204)
    async def change_password(body: PasswordChange,request: Request):
        actor=authorize(request)
        from starlette.concurrency import run_in_threadpool
        try:
            await run_in_threadpool(accounts.change_password,actor[0],body.current_password.get_secret_value(),body.new_password.get_secret_value())
        except PermissionError:raise APIError(403,'PASSWORD_VERIFICATION_FAILED','Current password could not be verified.')
        except ValueError:raise APIError(422,'INVALID_PASSWORD','Choose a different password of 12–1024 characters.')
        response=Response(status_code=204)
        response.delete_cookie('__Host-orbitflow' if secure_cookies else 'orbitflow',path='/',secure=secure_cookies,httponly=True,samesite='strict')
        return response

    @app.post('/api/v1/auth/logout', status_code=204)
    async def logout(request: Request):
        actor = authorize(request)
        cookie = '__Host-orbitflow' if secure_cookies else 'orbitflow'
        accounts.logout(request.cookies.get(cookie, ''), actor[0])
        from fastapi import Response
        response = Response(status_code=204)
        response.delete_cookie(cookie, path='/', secure=secure_cookies, httponly=True, samesite='strict')
        return response

    @app.get('/api/v1/users', response_model=AccountList)
    async def users(request: Request,limit: int=Query(default=100,ge=1,le=500),offset: int=Query(default=0,ge=0,le=2147483647)):
        actor=authorize(request,admin=True)
        from starlette.concurrency import run_in_threadpool
        try:return await run_in_threadpool(administration.page,actor[0],'users',limit,offset)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Administrator permission is required.')

    @app.put('/api/v1/users/{username}', response_model=Account,
             responses={409: {'model': ErrorEnvelope, 'description': 'Last enabled administrator cannot be removed'}})
    async def put_user(username: str, body: AccountInput, request: Request):
        actor = authorize(request, admin=True)
        try:
            from starlette.concurrency import run_in_threadpool
            return await run_in_threadpool(administration.put_user,actor[0], username, body.role, body.disabled,
                                           body.password.get_secret_value() if body.password is not None else None)
        except AdministrationConflict:
            raise APIError(409, 'LAST_ADMIN_REQUIRED', 'Keep at least one enabled administrator.')
        except PermissionError:
            raise APIError(403, 'PERMISSION_DENIED', 'Administrator permission is required.')
        except ValueError:
            raise APIError(422, 'INVALID_ACCOUNT', 'Review account name, role and password requirements.')

    @app.get('/api/v1/device-groups', response_model=GroupList)
    async def groups(request: Request,limit: int=Query(default=100,ge=1,le=500),offset: int=Query(default=0,ge=0,le=2147483647)):
        actor=authorize(request,admin=True)
        from starlette.concurrency import run_in_threadpool
        try:return await run_in_threadpool(administration.page,actor[0],'groups',limit,offset)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Administrator permission is required.')

    @app.put('/api/v1/device-groups/{name}', response_model=DeviceGroup)
    async def put_group(name: str, body: GroupInput, request: Request):
        actor = authorize(request, admin=True)
        try:
            return administration.put_group(actor[0], name, body.user_ids, body.device_ids)
        except PermissionError:
            raise APIError(403, 'PERMISSION_DENIED', 'Administrator permission is required.')
        except ValueError:
            raise APIError(422, 'INVALID_GROUP', 'Select unique existing accounts and saved devices.')

    @app.get('/api/v1/devices', response_model=DevicePage)
    async def devices(request: Request, limit: int = Query(default=100, ge=1, le=500),
                      offset: int = Query(default=0, ge=0, le=2147483647)):
        actor = authorize(request)
        import json
        clause, values = ('', ()) if actor[1] == 'admin' else (
            ' WHERE EXISTS (SELECT 1 FROM group_devices d JOIN group_users u ON d.group_id=u.group_id WHERE d.device_id=devices.device_id AND u.user_id=?)', (actor[0],))
        with database.engine.connect() as connection:
            connection.exec_driver_sql('BEGIN')
            total = connection.exec_driver_sql('SELECT count(*) FROM devices'+clause, values).scalar_one()
            rows = connection.exec_driver_sql('SELECT facts FROM devices'+clause+' ORDER BY device_id LIMIT ? OFFSET ?', (*values,limit,offset)).scalars()
            return {'items':[json.loads(row) for row in rows], 'total':total,'offset':offset,'limit':limit}

    @app.get('/api/v1/targets', response_model=TargetList)
    async def targets(request: Request):
        authorize(request, admin=True)
        from .workbook import WorkbookTargets
        try:
            from starlette.concurrency import run_in_threadpool
            return {'items': await run_in_threadpool(WorkbookTargets(database, workbook).addresses)}
        except (ValueError, OSError):
            raise APIError(503, 'WORKBOOK_UNAVAILABLE', 'Target workbook requires operator review.')

    @app.put('/api/v1/targets/{management_ip}', status_code=204,
             responses={409: {'model': ErrorEnvelope, 'description': 'Publication outcome unknown; reconcile before resubmitting credentials'}})
    async def update_target(management_ip: str, body: TargetUpdate, request: Request):
        actor = authorize(request, admin=True)
        from .workbook import WorkbookTargets, PublicationUnknown
        try:
            from starlette.concurrency import run_in_threadpool
            service=WorkbookTargets(database, workbook,authorize_actor=Administration._admin)
            await run_in_threadpool(service.put,actor[0], management_ip,
                body.username.get_secret_value(), body.password.get_secret_value(),
                body.secret.get_secret_value() if body.secret is not None else None)
        except PermissionError:
            raise APIError(403,'PERMISSION_DENIED','Current administrator authority is required.')
        except PublicationUnknown:
            raise APIError(409, 'PUBLICATION_UNKNOWN', 'Reconciliation required: read targets and request operator journal review before resubmitting credentials.')
        except (ValueError, OSError):
            raise APIError(422, 'INVALID_TARGET', 'Target update failed; review workbook and audit status.')
        from fastapi import Response
        return Response(status_code=204)

    @app.delete('/api/v1/targets/{management_ip}', status_code=204,
                responses={409: {'model': ErrorEnvelope, 'description': 'Publication outcome unknown; reconcile before retry'}})
    async def delete_target(management_ip: str, request: Request):
        actor = authorize(request, admin=True)
        from .workbook import WorkbookTargets, PublicationUnknown
        try:
            from starlette.concurrency import run_in_threadpool
            service=WorkbookTargets(database, workbook,authorize_actor=Administration._admin)
            await run_in_threadpool(service.delete,actor[0], management_ip)
        except PermissionError:
            raise APIError(403,'PERMISSION_DENIED','Current administrator authority is required.')
        except PublicationUnknown:
            raise APIError(409, 'PUBLICATION_UNKNOWN', 'Read targets and request operator journal review before retrying.')
        except (ValueError, OSError):
            raise APIError(422, 'INVALID_TARGET', 'Target deletion failed; review workbook and audit status.')
        return Response(status_code=204)

    @app.post('/api/v1/inventory-refresh-jobs', response_model=InventoryJob, status_code=202,
              responses={409: {'model': ErrorEnvelope, 'description': 'Submission key reused with different ordered targets'}})
    async def refresh_job(body: RefreshRequest, request: Request,
                          idempotency_key: str | None = Header(default=None, description='Optional actor-scoped opaque ASCII key, 1–128 letters/digits or . _ : -. Retry with identical ordered targets to recover the accepted job.')):
        return await submit_job(body,request,idempotency_key)

    @app.post('/api/v1/core-collection-jobs', response_model=CoreJob, status_code=202,
              responses={409:{'model':ErrorEnvelope,'description':'Submission key reused for a different request'}})
    async def core_job(body: CoreRequest, request: Request,
                       idempotency_key: str | None = Header(default=None, description='Optional actor-scoped submission key; same selection/scopes and ordered targets recover one job.')):
        return await submit_job(body,request,idempotency_key)

    @app.post('/api/v1/mac-collection-jobs',response_model=MacJob,status_code=202,
              responses={409:{'model':ErrorEnvelope,'description':'Submission key reused with different filters or job kind'}})
    async def mac_job(body: MacRequest,request: Request,idempotency_key: str | None=Header(default=None)):
        return await submit_job(body,request,idempotency_key)

    @app.post('/api/v1/compliance-collection-jobs',response_model=ComplianceJob,status_code=202)
    async def submit_compliance(body: ComplianceRequest,request: Request,idempotency_key: str | None=Header(default=None,alias='Idempotency-Key')):
        return await submit_job(body,request,idempotency_key)

    @app.post('/api/v1/backup-collection-jobs',response_model=BackupJob,status_code=202)
    async def submit_backup(body: BackupRequest,request: Request,idempotency_key: str | None=Header(default=None,alias='Idempotency-Key')):
        return await submit_job(body,request,idempotency_key)

    async def submit_job(body, request, idempotency_key):
        actor = authorize(request)
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(persist_job,body,request,idempotency_key,actor)

    def persist_job(body, request, idempotency_key, actor):
        if any(not policy.allows(actor[0], management_ip=ip, refresh=True) for ip in body.management_ips):
            raise APIError(403, 'PERMISSION_DENIED', 'Refresh permission is required for every selected target.')
        from .jobs import InventoryJobs, QueueFull, SubmissionConflict
        jobs = InventoryJobs(database, workbook, log_root=log_root)
        try:
            job_id = jobs.submit(actor[0], body.management_ips,
                                 idempotency_key=idempotency_key,
                                 capabilities=body.capabilities if isinstance(body,CoreRequest) else None,
                                 scopes=body.scopes if isinstance(body,CoreRequest) else None,
                                 mac_options=body.model_dump(exclude={'management_ips'}) if isinstance(body,MacRequest) else None,
                                 compliance_options=body.policy if isinstance(body,ComplianceRequest) else None,backup=isinstance(body,BackupRequest))
        except SubmissionConflict:
            raise APIError(409, 'IDEMPOTENCY_CONFLICT', 'Use the original ordered targets or a new submission key.')
        except QueueFull:
            raise APIError(503, 'QUEUE_FULL', 'Inventory queue is full; retry later.')
        except (ValueError, OSError):
            raise APIError(422, 'INVALID_TARGETS', 'Select unique authorized workbook targets.')
        request.state.job_id=job_id
        return job_response(jobs.get(job_id), actor)

    def check_job_kind(request, result):
        route=request.scope['route'].path
        expected='backup' if route.startswith('/api/v1/backup-collection-jobs') else 'compliance' if route.startswith('/api/v1/compliance-collection-jobs') else 'mac' if route.startswith('/api/v1/mac-collection-jobs') else 'core' if route.startswith('/api/v1/core-collection-jobs') else 'inventory'
        actual='backup' if result and result.get('kind')=='backup' else 'compliance' if result and result.get('kind')=='compliance' else 'mac' if result and result.get('kind')=='mac' else 'core' if result and 'capabilities' in result else 'inventory'
        if result is None or expected!=actual:
            raise APIError(404, 'JOB_NOT_FOUND', 'Collection job was not found.')

    @app.get('/api/v1/backup-collection-jobs/{job_id}',response_model=BackupJob)
    @app.get('/api/v1/compliance-collection-jobs/{job_id}',response_model=ComplianceJob)
    @app.get('/api/v1/mac-collection-jobs/{job_id}',response_model=MacJob)
    @app.get('/api/v1/core-collection-jobs/{job_id}', response_model=CoreJob)
    @app.get('/api/v1/inventory-refresh-jobs/{job_id}', response_model=InventoryJob)
    async def refresh_job_status(job_id: str, request: Request):
        actor = authorize(request)
        from .jobs import InventoryJobs
        result = InventoryJobs(database, workbook).get(job_id)
        check_job_kind(request,result)
        if not policy.job_allowed(actor[0], job_id):
            raise APIError(403, 'PERMISSION_DENIED', 'Job access is not permitted.')
        request.state.job_id=job_id
        return job_response(result, actor)

    @app.get('/api/v1/backup-collection-jobs/{job_id}/events',response_class=Response,responses={200:{'content':{'text/event-stream':{}},'description':'Durable backup job events'}})
    @app.get('/api/v1/compliance-collection-jobs/{job_id}/events',response_class=Response,responses={200:{'content':{'text/event-stream':{}},'description':'Durable compliance job events'}})
    @app.get('/api/v1/mac-collection-jobs/{job_id}/events',response_class=Response,
             responses={200:{'content':{'text/event-stream':{}},'description':'Durable MAC job progress; reconnect using Last-Event-ID.'}})
    @app.get('/api/v1/core-collection-jobs/{job_id}/events', response_class=Response,
             responses={200:{'content':{'text/event-stream':{}},'description':'Live durable capability job events; reconnect using Last-Event-ID.'}})
    @app.get('/api/v1/inventory-refresh-jobs/{job_id}/events', response_class=Response,
             responses={200: {'content': {'text/event-stream': {}},
                              'description': 'Live durable SSE with bounded replay; reconnect using Last-Event-ID.'}})
    async def refresh_job_events(job_id: str, request: Request):
        import json
        from .jobs import InventoryJobs
        actor = authorize(request)
        jobs = InventoryJobs(database, workbook)
        check_job_kind(request,jobs.get(job_id))
        def event_authorize():
            current = authorize(request)
            if not policy.job_allowed(current[0], job_id):
                raise APIError(403, 'PERMISSION_DENIED', 'Job access is not permitted.')
        event_authorize()
        try:
            cursor = int(request.headers.get('Last-Event-ID', '0'))
            if cursor < 0 or cursor > 9223372036854775807:
                raise ValueError()
        except ValueError:
            raise APIError(422, 'INVALID_EVENT_CURSOR', 'Use a nonnegative event ID.')
        from starlette.concurrency import run_in_threadpool
        if not await run_in_threadpool(jobs.valid_cursor, job_id, cursor):
            raise APIError(422, 'INVALID_EVENT_CURSOR', 'Use an event ID from this job or zero.')
        from .events import stream_events
        release=stream_admission.acquire(actor[0])
        if release is None:
            raise APIError(503,'STREAM_LIMIT','Too many event streams; close a stream and reconnect later.')
        def stream_failed(exc):
            try:
                with module_logger('api','exceptions',log_root=log_root) as (logger,_):
                    logger.error('Event stream journal failed',exc_info=(type(exc),exc,exc.__traceback__),extra={
                        'request_id':request.state.request_id,'actor_id':actor[0],'job_id':job_id,
                        'error_category':type(exc).__name__,'run_diagnostic':True})
            except Exception:
                log_failure(request,'event_stream')
        try:
            return AdmittedStream(
                stream_events(jobs, job_id, cursor, request,event_authorize,on_error=stream_failed),
                release=release,media_type='text/event-stream',
                headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})
        except BaseException:
            release()
            raise

    async def export_action(request,method,*args):
        actor=authorize(request)
        from starlette.concurrency import run_in_threadpool
        from .run_exports import ExportService
        service=ExportService(run_registry)
        try:
            return await run_in_threadpool(getattr(service,method),actor[0],*args)
        except PermissionError:
            raise APIError(403,'PERMISSION_DENIED','Current run ownership and target scope are required.')
        except RunConflict:
            raise APIError(409,'EXPORT_CONFLICT','Evidence is busy, protected, incomplete or publication requires recovery.')
        except (RunUnavailable,OSError,ValueError,sqlite3.Error):
            raise APIError(503,'EXPORT_UNAVAILABLE','Export is unavailable; review retained export history for recovery.')

    @app.post('/api/v1/runs/{run_id}/exports',response_model=RunExport,responses={409:{'model':ErrorEnvelope,'description':'Protected, busy, incomplete or unavailable lifecycle transition'}})
    async def create_export(run_id: str,request: Request):
        return await export_action(request,'create',run_id)

    @app.get('/api/v1/runs/{run_id}/exports',response_model=RunExportPage,responses={409:{'model':ErrorEnvelope,'description':'Protected, busy, incomplete or unavailable lifecycle transition'}})
    async def list_exports(run_id: str,request: Request,limit: int=Query(default=100,ge=1,le=500),offset: int=Query(default=0,ge=0,le=2147483647)):
        return await export_action(request,'list',run_id,limit,offset)

    @app.get('/api/v1/run-exports/{export_id}',response_model=RunExport,responses={409:{'model':ErrorEnvelope,'description':'Protected, busy, incomplete or unavailable lifecycle transition'}})
    async def export_detail(export_id: str,request: Request):
        return await export_action(request,'get',export_id)

    @app.post('/api/v1/run-exports/{export_id}/recover',response_model=RunExport,responses={409:{'model':ErrorEnvelope,'description':'Protected, busy, incomplete or unavailable lifecycle transition'}})
    async def recover_export(export_id: str,request: Request):
        return await export_action(request,'recover',export_id)

    @app.get('/api/v1/run-exports/{export_id}/download',response_class=Response,
             responses={200:{'description':'Integrity-checked scoped report workbook',
                             'content':{'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':{'schema':{'type':'string','format':'binary'}}}},
                        409:{'model':ErrorEnvelope,'description':'Export publication incomplete'}})
    async def download_export(export_id: str,request: Request):
        file=await export_action(request,'download',export_id)
        actor_id=request.state.actor_id
        def permission():
            from .run_exports import ExportService
            current=accounts.resolve(request.cookies.get('__Host-orbitflow' if secure_cookies else 'orbitflow',''))
            if current is None or current[0]!=actor_id:
                raise PermissionError('Download authorization expired')
            ExportService(run_registry).get(actor_id,export_id)
        def chunks():
            try:
                while True:
                    block=file.read(1024*1024)
                    if not block:break
                    permission()
                    yield block
            finally:file.close()
        from .file_response import FileStreamResponse
        import os
        return FileStreamResponse(file,os.fstat(file.fileno()).st_size,content=chunks(),authorize=permission,
            filename='report.xlsx',media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            on_error=lambda exc:handled_diagnostic(request,exc,'EXPORT_STREAM_UNAVAILABLE'))

    @app.post('/api/v1/runs/cleanup/preview',response_model=CleanupPreview)
    async def preview_cleanup(body: CleanupSelection,request: Request):
        actor=authorize(request,admin=True)
        from starlette.concurrency import run_in_threadpool
        from .run_cleanup import CleanupService
        try:
            return await run_in_threadpool(CleanupService(run_registry).preview,actor[0],body.run_ids)
        except PermissionError:
            raise APIError(403,'PERMISSION_DENIED','Administrator permission is required.')
        except ValueError:
            raise APIError(422,'INVALID_SELECTION','Select 1–100 unique registered run IDs.')

    @app.post('/api/v1/runs/cleanup/{operation_id}/confirm',response_model=CleanupResult,
              responses={409:{'model':ErrorEnvelope,'description':'Confirmation mismatch or expired preview'}})
    async def confirm_cleanup(operation_id: str,body: CleanupConfirmation,request: Request):
        actor=authorize(request,admin=True)
        from starlette.concurrency import run_in_threadpool
        from .run_cleanup import CleanupService
        try:
            return await run_in_threadpool(CleanupService(run_registry).confirm,actor[0],operation_id,body.confirmation_digest)
        except PermissionError:
            raise APIError(403,'PERMISSION_DENIED','Administrator permission is required throughout cleanup.')
        except RunConflict:
            raise APIError(409,'CLEANUP_CONFIRMATION_INVALID','Cleanup confirmation is invalid or expired; preview again.')
        except (OSError,ValueError,sqlite3.Error):
            raise APIError(503,'CLEANUP_UNAVAILABLE','Cleanup requires operator review; retry the same confirmed operation for recovery.')

    async def catalog_query(request,summary,limit,offset,filters):
        actor=authorize(request)
        from starlette.concurrency import run_in_threadpool
        try:
            if summary:return await run_in_threadpool(run_registry.summary_for,actor[0],**filters)
            return await run_in_threadpool(run_registry.list_for,actor[0],limit,offset,**filters)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Run history requires administrator or scoped operator permission.')
        except ValueError:raise APIError(422,'INVALID_RUN_FILTER','Catalog filter is invalid.')

    @app.get('/api/v1/runs/summary',response_model=RunSummary)
    async def run_summary(request: Request,task: str | None=None,module: str | None=None,
                          origin: Literal['cli','backend'] | None=None,state: str | None=None,
                          projection_state: Literal['pending','complete','incomplete','not_applicable'] | None=None,
                          availability: Literal['available','unavailable','deleted'] | None=None,
                          protected: bool | None=None,collection_complete: bool | None=None):
        return await catalog_query(request,True,100,0,dict(task=task,module=module,origin=origin,state=state,
            projection_state=projection_state,availability=availability,protected=protected,collection_complete=collection_complete))

    @app.get('/api/v1/runs',response_model=RunPage)
    async def runs(request: Request,limit: int=Query(default=100,ge=1,le=500),offset: int=Query(default=0,ge=0,le=2147483647),
                   task: str | None=None,module: str | None=None,origin: Literal['cli','backend'] | None=None,state: str | None=None,
                   projection_state: Literal['pending','complete','incomplete','not_applicable'] | None=None,
                   availability: Literal['available','unavailable','deleted'] | None=None,
                   protected: bool | None=None,collection_complete: bool | None=None):
        return await catalog_query(request,False,limit,offset,dict(task=task,module=module,origin=origin,state=state,
            projection_state=projection_state,availability=availability,protected=protected,collection_complete=collection_complete))

    async def reconciliation_action(request,method,*args):
        actor=authorize(request,admin=True)
        from .run_reconciliation import RunReconciliation
        from starlette.concurrency import run_in_threadpool
        try:return await run_in_threadpool(getattr(RunReconciliation(run_registry),method),actor[0],*args)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Administrator permission is required.')
        except RunUnavailable:raise APIError(404,'DISCOVERY_UNAVAILABLE','Candidate unavailable; request a fresh discovery.')
        except (RunConflict,BlockingIOError):raise APIError(409,'DISCOVERY_CONFLICT','Evidence changed, is active or conflicts with historical identity.')
        except OSError:raise APIError(503,'DISCOVERY_STORAGE_UNAVAILABLE','Discovery/audit storage requires operator review.')

    @app.post('/api/v1/runs/discovery',response_model=RunDiscovery)
    async def discover_runs(request: Request):
        return await reconciliation_action(request,'discover')

    @app.post('/api/v1/runs/adoptions',response_model=RunInfo)
    async def adopt_run(body: RunAdoption,request: Request):
        return await reconciliation_action(request,'adopt',body.candidate_id,body.fingerprint)

    async def protected_artifact_action(request,method,*args):
        actor=authorize(request,admin=True)
        from .protected_artifacts import ProtectedArtifacts
        from starlette.concurrency import run_in_threadpool
        try:return await run_in_threadpool(getattr(ProtectedArtifacts(run_registry),method),actor[0],*args)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Current administrator permission is required.')
        except (RunConflict,BlockingIOError):raise APIError(409,'ARTIFACT_CONFLICT','Owner is active or artifact inventory exceeds a bound.')
        except (RunUnavailable,OSError):raise APIError(404,'ARTIFACT_UNAVAILABLE','Protected artifact unavailable or changed; reconcile explicitly.')

    @app.post('/api/v1/runs/{run_id}/artifacts/reconcile',response_model=ProtectedArtifactPage)
    async def reconcile_artifacts(run_id: str,request: Request):
        return await protected_artifact_action(request,'reconcile',run_id)

    @app.get('/api/v1/runs/{run_id}/artifacts',response_model=ProtectedArtifactPage)
    async def list_artifacts(run_id: str,request: Request,limit: int=Query(default=100,ge=1,le=100),offset: int=Query(default=0,ge=0,le=2147483647)):
        return await protected_artifact_action(request,'list',run_id,limit,offset)

    def protected_stream_authorization(request, actor_id):
        """Runs in the shared stream thread immediately before every protected yield."""
        current = authorize(request, admin=True)
        if current[0] != actor_id:
            raise PermissionError('Protected download authorization changed')

    @app.get('/api/v1/protected-artifacts/{artifact_id}/download',response_class=Response,
              responses={200:{'content':{'application/octet-stream':{}},'description':'Audited producer-owned private snapshot, maximum128MiB; session/admin rechecked before every chunk'}})
    async def download_protected_artifact(artifact_id: str,request: Request):
        file,size=await protected_artifact_action(request,'download',artifact_id)
        actor_id=request.state.actor_id
        from .file_response import FileStreamResponse
        return FileStreamResponse(file,size,authorize=lambda:protected_stream_authorization(request,actor_id),
            on_error=lambda exc:handled_diagnostic(request,exc,'ARTIFACT_STREAM_UNAVAILABLE'))

    @app.get('/api/v1/runs/{run_id}',response_model=RunInfo)
    async def run_detail(run_id: str,request: Request):
        actor=authorize(request)
        from starlette.concurrency import run_in_threadpool
        try:result=await run_in_threadpool(run_registry.get_for,actor[0],run_id)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Run history requires administrator or scoped operator permission.')
        if result is None:
            raise APIError(404,'RUN_NOT_FOUND','Registered run was not found.')
        return result

    @app.post('/api/v1/runs/{run_id}/protect',response_model=RunInfo,responses={409:{'model':ErrorEnvelope,'description':'Protected, busy, incomplete or unavailable lifecycle transition'}})
    async def protect_run(run_id: str,request: Request):
        actor=authorize(request,admin=True)
        from starlette.concurrency import run_in_threadpool
        try:return await run_in_threadpool(run_registry.protect,actor[0],run_id)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Administrator permission is required.')
        except RunUnavailable:raise APIError(404,'RUN_NOT_FOUND','Registered run was not found.')
        except RunConflict:raise APIError(409,'RUN_PROTECTION_CONFLICT','Run is deleted or selected for cleanup.')

    @app.post('/api/v1/runs/{run_id}/replay',response_model=ReplayResult,
              responses={409:{'model':ErrorEnvelope,'description':'Run busy/incomplete/unsupported or replay recording needs reconciliation'}})
    async def replay_run(run_id: str,request: Request):
        actor=authorize(request,admin=True)
        from starlette.concurrency import run_in_threadpool
        if await run_in_threadpool(run_registry.get,run_id) is None:
            raise APIError(404,'RUN_NOT_FOUND','Registered run was not found.')
        try:
            return await run_in_threadpool(run_registry.replay,actor[0],run_id)
        except RunConflict:
            raise APIError(409,'RUN_NOT_REPLAYABLE','Run is busy, incomplete, unsupported or collection remains active.')
        except RunUnavailable:
            raise APIError(503,'RUN_UNAVAILABLE','Registered source evidence is unavailable; request operator review.')
        except ReplayUnrecorded:
            raise APIError(409,'REPLAY_RECORDING_UNKNOWN','Publication may have committed; reconcile run state and audit before retrying.')
        except PermissionError:
            raise APIError(403,'PERMISSION_DENIED','Administrator permission is required throughout replay.')
        except (OSError,ValueError,sqlite3.Error):
            raise APIError(503,'REPLAY_FAILED','Replay failed; retained evidence and prior receipts remain available for operator recovery.')

    async def configuration_draft_action(request,method,*args):
        actor=authorize(request,admin=True)
        from .configuration_drafts import ConfigurationDrafts
        from orbitflow.configuration.plans import PlanError
        from starlette.concurrency import run_in_threadpool
        try:
            return await run_in_threadpool(getattr(ConfigurationDrafts(database,run_roots=run_roots),method),actor[0],*args)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Current administrator permission is required.')
        except (RunConflict,BlockingIOError):raise APIError(409,'DRAFT_CONFLICT','Input version or retained evidence conflicts; inspect the selected version/source.')
        except RunUnavailable:raise APIError(404,'DRAFT_UNAVAILABLE','Protected draft or retained source is unavailable.')
        except (PlanError,ValueError,TypeError,KeyError):raise APIError(422,'INVALID_DRAFT','Input or bound evidence failed existing planning validation.')
        except OSError:raise APIError(503,'DRAFT_STORAGE_UNAVAILABLE','Protected draft storage needs operator review.')

    @app.get('/api/v1/configuration/templates',response_model=ConfigurationCatalogue)
    async def configuration_catalogue(request: Request):
        authorize(request,admin=True)
        from .configuration_drafts import ConfigurationDrafts
        return ConfigurationDrafts.catalogue()

    @app.post('/api/v1/configuration/drafts',response_model=DraftInfo)
    async def create_configuration_draft(body: DraftInput,request: Request):
        return await configuration_draft_action(request,'create',[row.model_dump(exclude_none=True) for row in body.requests],body.layout)

    @app.get('/api/v1/configuration/drafts/{draft_id}',response_model=DraftInfo)
    async def configuration_draft(draft_id: str,request: Request,version: int | None=Query(default=None,ge=1)):
        return await configuration_draft_action(request,'get',draft_id,version)

    @app.post('/api/v1/configuration/drafts/{draft_id}/versions',response_model=DraftInfo,
              responses={409:{'model':ErrorEnvelope,'description':'Optimistic draft version conflict'}})
    async def version_configuration_draft(draft_id: str,body: DraftVersion,request: Request):
        return await configuration_draft_action(request,'update',draft_id,body.expected_version,[row.model_dump(exclude_none=True) for row in body.requests],body.layout)

    @app.post('/api/v1/configuration/drafts/{draft_id}/plans',response_model=ConfigurationPlanInfo,
              responses={409:{'model':ErrorEnvelope,'description':'Retained source/version conflict'}})
    async def build_configuration_draft(draft_id: str,body: DraftBuild,request: Request):
        return await configuration_draft_action(request,'build',draft_id,body.expected_version,body.source_run_id,body.max_evidence_age)

    async def configuration_observation_action(request,method,*args):
        actor=authorize(request,admin=True)
        from .configuration_observation_jobs import ConfigurationObservationJobs
        from orbitflow.configuration.plans import PlanError
        from starlette.concurrency import run_in_threadpool
        try:
            result=await run_in_threadpool(getattr(ConfigurationObservationJobs(database,workbook),method),actor[0],*args)
            request.state.job_id=result['job_id']
            return result
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Current administrator permission is required.')
        except RunConflict:raise APIError(409,'OBSERVATION_CONFLICT','Job, target or submission key conflicts; inspect the accepted job.')
        except RunUnavailable:raise APIError(404,'OBSERVATION_UNAVAILABLE','Draft version or observation job unavailable.')
        except (PlanError,ValueError,KeyError,TypeError):raise APIError(422,'INVALID_OBSERVATION','Select a validated draft version and unique authorized targets.')
        except OSError:raise APIError(503,'OBSERVATION_STORAGE_UNAVAILABLE','Observation storage needs operator review.')

    @app.post('/api/v1/configuration/drafts/{draft_id}/observation-jobs',response_model=ConfigurationObservationJob,status_code=202,
              responses={409:{'model':ErrorEnvelope,'description':'Bounded queue or submission conflict'}})
    async def submit_configuration_observation(draft_id: str,body: ConfigurationObservationRequest,request: Request,idempotency_key: str | None=Header(default=None,alias='Idempotency-Key')):
        return await configuration_observation_action(request,'submit',draft_id,body.expected_version,idempotency_key)

    @app.get('/api/v1/configuration/observation-jobs/{job_id}',response_model=ConfigurationObservationJob)
    async def configuration_observation(job_id: str,request: Request):
        return await configuration_observation_action(request,'get',job_id)

    @app.post('/api/v1/configuration/observation-jobs/{job_id}/cancel',response_model=ConfigurationObservationJob,
              responses={409:{'model':ErrorEnvelope,'description':'Observation job already terminal'}})
    async def cancel_configuration_observation(job_id: str,request: Request):
        return await configuration_observation_action(request,'cancel',job_id)

    @app.get('/api/v1/configuration/observation-jobs/{job_id}/events',response_class=Response,
              responses={200:{'content':{'text/event-stream':{}},'description':'Durable read-only configuration observation events'}})
    async def configuration_observation_events(job_id: str,request: Request):
        actor=authorize(request,admin=True)
        from .configuration_observation_jobs import ConfigurationObservationJobs
        from .events import stream_events
        from starlette.concurrency import run_in_threadpool
        jobs=ConfigurationObservationJobs(database,workbook)
        try:
            cursor=int(request.headers.get('Last-Event-ID','0'))
            await run_in_threadpool(jobs.events,actor[0],job_id,cursor)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Current administrator permission is required.')
        except RunUnavailable:raise APIError(404,'OBSERVATION_UNAVAILABLE','Observation job unavailable.')
        except (RunConflict,ValueError):raise APIError(422,'INVALID_EVENT_CURSOR','Use zero or a known event ID from this job.')
        request.state.job_id=job_id
        def event_authorize():
            current=authorize(request,admin=True)
            with database.engine.connect() as c:jobs._row(c,current[0],job_id)
        class Journal:
            def events(self,identity,after):return jobs.events(actor[0],identity,after)
            def get(self,identity):
                with database.engine.connect() as c:return dict(state=jobs._row(c,actor[0],identity)['state'])
        release=stream_admission.acquire(actor[0])
        if release is None:raise APIError(503,'STREAM_LIMIT','Close an event stream before reconnecting.')
        try:return AdmittedStream(stream_events(Journal(),job_id,cursor,request,event_authorize,on_error=lambda exc:log_failure(request,'configuration_observation_stream')),
            release=release,media_type='text/event-stream',headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})
        except BaseException:release();raise

    async def configuration_plan_action(request,method,*args,**kwargs):
        actor=authorize(request,admin=True)
        from .configuration_plans import ConfigurationPlans
        from orbitflow.configuration.plans import PlanError
        from starlette.concurrency import run_in_threadpool
        try:
            return await run_in_threadpool(getattr(ConfigurationPlans(database),method),actor[0],*args,**kwargs)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Administrator permission is required throughout planning.')
        except RunConflict:raise APIError(409,'PLAN_CONFLICT','Plan version, digest or protected evidence is unavailable for this operation.')
        except RunUnavailable:raise APIError(404,'PLAN_UNAVAILABLE','Protected plan is unavailable or failed integrity checks.')
        except (PlanError,ValueError,TypeError,KeyError):raise APIError(422,'INVALID_PLAN','Plan or review failed validation; no execution was authorized.')
        except OSError:raise APIError(503,'PLAN_STORAGE_UNAVAILABLE','Protected plan storage requires operator review.')

    @app.post('/api/v1/configuration/plans',response_model=ConfigurationPlanInfo,
              responses={409:{'model':ErrorEnvelope,'description':'Evidence dependency conflict'}})
    async def import_configuration_plan(body: PlanImport,request: Request):
        return await configuration_plan_action(request,'create',body.content.get_secret_value(),body.source_run_id)

    @app.get('/api/v1/configuration/plans/{plan_id}',response_model=ConfigurationPlanInfo)
    async def configuration_plan_detail(plan_id: str,request: Request):
        return await configuration_plan_action(request,'get',plan_id)

    @app.get('/api/v1/configuration/plans/{plan_id}/content',response_model=ConfigurationPlanContent)
    async def configuration_plan_content(plan_id: str,request: Request):
        response=await configuration_plan_action(request,'get',plan_id,include_content=True)
        return JSONResponse(response,headers={'Cache-Control':'no-store'})

    @app.post('/api/v1/configuration/plans/{plan_id}/reviews',response_model=ConfigurationPlanInfo,
              responses={409:{'model':ErrorEnvelope,'description':'Digest/version mismatch or concurrent review'}})
    async def review_configuration_plan(plan_id: str,body: PlanReview,request: Request):
        return await configuration_plan_action(request,'review',plan_id,body.expected_digest,body.expected_version,body.decisions)

    async def legacy_action(request,method,*args):
        actor=authorize(request,admin=True)
        from .legacy_approvals import LegacyApprovals
        from orbitflow.configuration import PlanError
        from starlette.concurrency import run_in_threadpool
        try:return await run_in_threadpool(getattr(LegacyApprovals(database),method),actor[0],*args)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Current administrator permission is required.')
        except RunUnavailable:raise APIError(404,'LEGACY_AUTHORITY_UNAVAILABLE','Plan or existing signed authority requires operator reconciliation.')
        except (RunConflict,BlockingIOError):raise APIError(409,'LEGACY_APPROVAL_CONFLICT','Reviewed digest, operation binding or signed history conflicts.')
        except PlanError:
            if method=='create':raise APIError(422,'INVALID_LEGACY_PLAN','Legacy plan failed existing validation.')
            raise APIError(409,'LEGACY_AUTHORITY_INVALID','Signed authority is missing, rejected, expired or invalid; inspect before any new decision.')
        except (ValueError,TypeError):raise APIError(422,'INVALID_LEGACY_INPUT','Legacy request failed validation.')
        except OSError:raise APIError(503,'LEGACY_STORAGE_UNAVAILABLE','Storage or completion audit needs reconciliation; retain the operation ID.')

    @app.post('/api/v1/configuration/legacy/plans',response_model=LegacyPlanInfo)
    async def create_legacy_plan(body: LegacyPlanRequest,request: Request):
        return await legacy_action(request,'create',body.request)

    @app.get('/api/v1/configuration/legacy/plans/{plan_id}',response_model=LegacyPlanInfo)
    async def legacy_plan(plan_id: str,request: Request):
        return await legacy_action(request,'get',plan_id)

    @app.post('/api/v1/configuration/legacy/plans/{plan_id}/decisions',response_model=LegacyDecisionResult)
    async def legacy_decision(plan_id: str,body: LegacyDecision,request: Request):
        return await legacy_action(request,'decide',plan_id,body.operation_id,body.expected_digest,body.decision,body.expires_at)

    @app.get('/api/v1/configuration/legacy/plans/{plan_id}/decisions',response_model=LegacyHistory)
    async def legacy_history(plan_id: str,request: Request,limit: int=Query(default=100,ge=1,le=100),offset: int=Query(default=0,ge=0,le=2147483647)):
        return await legacy_action(request,'history',plan_id,limit,offset)

    @app.get('/api/v1/configuration/legacy/plans/{plan_id}/approval',response_model=LegacyVerification)
    async def verify_legacy(plan_id: str,request: Request):
        return await legacy_action(request,'verify',plan_id)

    async def manual_action(request,method,*args,**kwargs):
        actor=authorize(request,admin=True)
        if manual_profile is None:
            raise APIError(503,'MANUAL_UNAVAILABLE','Manual execution requires an operator-configured local profile.')
        from .manual_operations import ManualOperations
        from starlette.concurrency import run_in_threadpool
        try:
            result=await run_in_threadpool(getattr(ManualOperations(database,workbook,profile_path=manual_profile,
                transport_config=manual_transport),method),actor[0],*args,**kwargs)
            if isinstance(result,dict) and result.get('operation_id'):request.state.job_id=result['operation_id']
            return result
        except PermissionError:raise APIError(403,'MANUAL_DENIED','Current administrator, manual password and authorized targets are required.')
        except (RunConflict,BlockingIOError):raise APIError(409,'MANUAL_CONFLICT','Manual intent, digest, worker ownership or operation state conflicts; inspect before any new execution.')
        except RunUnavailable:raise APIError(404,'MANUAL_UNAVAILABLE','Protected manual operation is unavailable.')
        except (ValueError,TypeError):raise APIError(422,'INVALID_MANUAL_INPUT','Manual input failed validation.')
        except OSError:raise APIError(503,'MANUAL_STORAGE_UNAVAILABLE','Manual storage or local profile requires operator review.')

    def manual_rows(body):
        return [dict(source_row=row.source_row,management_ip=row.management_ip,commands=row.commands.get_secret_value()) for row in body.rows]

    @app.post('/api/v1/configuration/manual/preparations',response_model=ManualOperation)
    async def prepare_manual(body: ManualPreparation,request: Request):
        return await manual_action(request,'prepare',manual_rows(body),body.password.get_secret_value(),body.concurrency,body.settings.model_dump())

    @app.get('/api/v1/configuration/manual/operations/{operation_id}',response_model=ManualOperation)
    async def get_manual(operation_id: str,request: Request):
        return await manual_action(request,'get',operation_id)

    @app.get('/api/v1/configuration/manual/operations/{operation_id}/outcomes',response_model=ManualOutcomePage)
    async def manual_outcomes(operation_id: str,request: Request,limit: int=Query(default=100,ge=1,le=100),offset: int=Query(default=0,ge=0,le=2147483647)):
        return await manual_action(request,'outcomes',operation_id,limit,offset)

    @app.get('/api/v1/configuration/manual/operations/{operation_id}/stream',response_class=Response,
              responses={200:{'content':{'text/event-stream':{}},'description':'Reconnectable manual lifecycle state events'}})
    async def manual_stream(operation_id: str,request: Request):
        actor=authorize(request,admin=True)
        if manual_profile is None:raise APIError(503,'MANUAL_UNAVAILABLE','Manual profile is not configured.')
        from .manual_operations import ManualOperations
        from .events import stream_events
        from starlette.concurrency import run_in_threadpool
        operations=ManualOperations(database,workbook,profile_path=manual_profile)
        try:
            cursor=int(request.headers.get('Last-Event-ID','0'))
            await run_in_threadpool(operations.events,actor[0],operation_id,cursor)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Administrator permission is required.')
        except RunUnavailable:raise APIError(404,'MANUAL_UNAVAILABLE','Manual operation unavailable.')
        except (RunConflict,ValueError):raise APIError(422,'INVALID_EVENT_CURSOR','Use zero or a known event ID from this operation.')
        request.state.job_id=operation_id
        def current_permission():
            current=authorize(request,admin=True)
            operations.get(current[0],operation_id)
        class Journal:
            def events(self,identity,after):return [dict(item,kind='state') for item in operations.events(actor[0],identity,after)]
            def get(self,identity):return operations.get(actor[0],identity)
        release=stream_admission.acquire(actor[0])
        if release is None:raise APIError(503,'STREAM_LIMIT','Close an event stream before reconnecting.')
        try:return AdmittedStream(stream_events(Journal(),operation_id,cursor,request,current_permission,
            on_error=lambda exc:log_failure(request,'manual_stream')),release=release,media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})
        except BaseException:release();raise

    @app.post('/api/v1/configuration/manual/operations/{operation_id}/confirm',response_model=ManualOperation)
    async def confirm_manual(operation_id: str,body: ManualConfirmation,request: Request):
        return await manual_action(request,'confirm',operation_id,manual_rows(body),body.password.get_secret_value(),
            body.summary_digest,apply=body.apply,concurrency=body.concurrency,settings=body.settings.model_dump())

    @app.post('/api/v1/configuration/manual/operations/{operation_id}/cancel',response_model=ManualOperation)
    async def cancel_manual(operation_id: str,request: Request):
        return await manual_action(request,'cancel',operation_id)

    @app.post('/api/v1/configuration/manual/operations/{operation_id}/recover',response_model=ManualOperation)
    async def recover_manual(operation_id: str,request: Request):
        return await manual_action(request,'recover',operation_id)

    @app.get('/api/v1/configuration/manual/operations/{operation_id}/events',response_model=list[ConfigurationOperationEvent])
    async def manual_events(operation_id: str,request: Request,after: int=Query(default=0,ge=0,le=9223372036854775807)):
        return await manual_action(request,'events',operation_id,after)

    async def configuration_operation_action(request,method,*args,**kwargs):
        actor=authorize(request,admin=True)
        from .configuration_operations import ConfigurationOperations
        from orbitflow.configuration.plans import PlanError
        from starlette.concurrency import run_in_threadpool
        try:
            result=await run_in_threadpool(getattr(ConfigurationOperations(database,workbook),method),actor[0],*args,**kwargs)
            if isinstance(result,dict) and result.get('operation_id'):request.state.job_id=result['operation_id']
            elif method in {'events','outcomes'}:request.state.job_id=args[0]
            return result
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Current administrator permission is required.')
        except BlockingIOError:raise APIError(409,'EXECUTION_BUSY','Operation is active; inspect its state rather than replaying writes.')
        except RunConflict:raise APIError(409,'EXECUTION_CONFLICT','Digest, review, operation state or authority conflicts; inspect and prepare explicitly.')
        except RunUnavailable:raise APIError(404,'EXECUTION_UNAVAILABLE','Protected operation or source is unavailable.')
        except (PlanError,ValueError,TypeError):raise APIError(422,'INVALID_EXECUTION','Execution request failed validation; no new execution was authorized.')
        except OSError:raise APIError(503,'EXECUTION_STORAGE_UNAVAILABLE','Protected execution storage needs operator review; inspect the existing operation ID.')

    @app.post('/api/v1/configuration/plans/{plan_id}/preparations',response_model=ConfigurationOperation,
              responses={409:{'model':ErrorEnvelope,'description':'Review/state/digest conflict'}})
    async def prepare_configuration_execution(plan_id: str,body: ExecutionPreparation,request: Request):
        return await configuration_operation_action(request,'prepare',plan_id,body.expected_digest,body.expected_version,body.settings.model_dump())

    @app.get('/api/v1/configuration/plans/{plan_id}/operations',response_model=ConfigurationOperationPage)
    async def configuration_operations(plan_id: str,request: Request,limit: int=Query(default=100,ge=1,le=500),offset: int=Query(default=0,ge=0,le=2147483647)):
        return await configuration_operation_action(request,'list',plan_id,limit,offset)

    @app.get('/api/v1/configuration/operations/{operation_id}',response_model=ConfigurationOperation)
    async def configuration_operation(operation_id: str,request: Request):
        return await configuration_operation_action(request,'get',operation_id)

    @app.get('/api/v1/configuration/operations/{operation_id}/outcomes',response_model=ConfigurationOutcomePage)
    async def configuration_outcomes(operation_id: str,request: Request,limit: int=Query(default=100,ge=1,le=100),offset: int=Query(default=0,ge=0,le=2147483647)):
        return await configuration_operation_action(request,'outcomes',operation_id,limit,offset)

    @app.get('/api/v1/configuration/operations/{operation_id}/events',response_model=list[ConfigurationOperationEvent],
             responses={409:{'model':ErrorEnvelope,'description':'Foreign or unknown event cursor'}})
    async def configuration_events(operation_id: str,request: Request,after: int=Query(default=0,ge=0,le=9223372036854775807)):
        return await configuration_operation_action(request,'events',operation_id,after)

    @app.get('/api/v1/configuration/operations/{operation_id}/stream',response_class=Response,
             responses={200:{'content':{'text/event-stream':{}},'description':'Bounded reconnectable operation state events'}})
    async def configuration_operation_stream(operation_id: str,request: Request):
        actor=authorize(request,admin=True)
        from .configuration_operations import ConfigurationOperations
        from .events import stream_events
        from starlette.concurrency import run_in_threadpool
        operations=ConfigurationOperations(database,workbook)
        try:
            cursor=int(request.headers.get('Last-Event-ID','0'))
            await run_in_threadpool(operations.events,actor[0],operation_id,cursor)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Current administrator permission is required.')
        except RunUnavailable:raise APIError(404,'EXECUTION_UNAVAILABLE','Protected operation unavailable.')
        except (RunConflict,ValueError):raise APIError(422,'INVALID_EVENT_CURSOR','Use zero or a known event ID from this operation.')
        request.state.job_id=operation_id
        def event_authorize():
            current=authorize(request,admin=True)
            operations.status(current[0],operation_id)
        class Journal:
            def events(self,identity,after):return [dict(item,kind='state') for item in operations.events(actor[0],identity,after)]
            def get(self,identity):return operations.status(actor[0],identity)
        release=stream_admission.acquire(actor[0])
        if release is None:raise APIError(503,'STREAM_LIMIT','Close an event stream before reconnecting.')
        def stream_failed(exc):
            try:
                with module_logger('api','exceptions',log_root=log_root) as (logger,_):
                    logger.error('Configuration event stream failed',extra={'request_id':request.state.request_id,'actor_id':actor[0],'error_category':type(exc).__name__,'run_diagnostic':True})
            except Exception:log_failure(request,'configuration_stream')
        try:return AdmittedStream(stream_events(Journal(),operation_id,cursor,request,event_authorize,on_error=stream_failed),release=release,
            media_type='text/event-stream',headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})
        except BaseException:release();raise

    @app.post('/api/v1/configuration/operations/{operation_id}/confirm',response_model=ConfigurationOperation,status_code=202,
              responses={409:{'model':ErrorEnvelope,'description':'One-shot confirmation/state conflict'}})
    async def confirm_configuration_execution(operation_id: str,body: ExecutionConfirmation,request: Request):
        return await configuration_operation_action(request,'confirm',operation_id,body.summary_digest,apply=body.apply)

    @app.post('/api/v1/configuration/operations/{operation_id}/cancel',response_model=ConfigurationOperation,
              responses={409:{'model':ErrorEnvelope,'description':'Operation already terminal'}})
    async def cancel_configuration_execution(operation_id: str,request: Request):
        return await configuration_operation_action(request,'cancel',operation_id)

    @app.post('/api/v1/configuration/operations/{operation_id}/recover',response_model=ConfigurationOperation,
              responses={409:{'model':ErrorEnvelope,'description':'Operation active or review changed'}})
    async def recover_configuration_execution(operation_id: str,request: Request):
        return await configuration_operation_action(request,'recover',operation_id)

    @app.post('/api/v1/jobs/{job_id}/cancel',response_model=InventoryJob,
              responses={409:{'model':ErrorEnvelope,'description':'Job already terminal'}})
    async def cancel_job(job_id: str,request: Request):
        from .jobs import InventoryJobs,SubmissionConflict
        jobs=InventoryJobs(database,workbook)
        actor=authorize(request)
        from starlette.concurrency import run_in_threadpool
        try:
            result=await run_in_threadpool(jobs.cancel,actor[0],job_id)
            request.state.job_id=job_id
            return job_response(result,actor)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Current job ownership and device scope are required.')
        except SubmissionConflict:raise APIError(409,'JOB_TERMINAL','Job is terminal; cancellation cannot change its outcome.')

    @app.get('/api/v1/system/health',response_model=SystemHealth)
    async def health(request: Request):
        authorize(request,admin=True)
        from .health import health as saved_health
        from starlette.concurrency import run_in_threadpool
        from sqlalchemy.exc import SQLAlchemyError
        try:return await run_in_threadpool(saved_health,database)
        except (SQLAlchemyError,OSError):raise APIError(503,'SYSTEM_UNAVAILABLE','Local service diagnostics are unavailable; request operator review.')

    @app.post('/api/v1/system/teleport/readiness',response_model=TeleportReadiness)
    async def teleport_status(request: Request):
        actor=authorize(request,admin=True)
        from starlette.concurrency import run_in_threadpool
        try:
            with database.transaction() as c:
                Administration._admin(c,actor[0])
                audit(c,actor[0],'teleport_readiness_requested','server')
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Current administrator permission is required.')
        if teleport_readiness is None:return dict(configured=False,ready=False,reachability_tested=False)
        try:ready=bool(await run_in_threadpool(teleport_readiness))
        except Exception as exc:
            ready=False
            try:
                with module_logger('api','exceptions',log_root=log_root) as (logger,_):
                    logger.error('Teleport readiness probe failed',extra={'request_id':request.state.request_id,'actor_id':actor[0],'error_category':type(exc).__name__,'run_diagnostic':True})
            except Exception:log_failure(request,'readiness')
        return dict(configured=True,ready=ready,reachability_tested=False)

    def require_device(device_id):
        with database.engine.connect() as connection:
            row = connection.exec_driver_sql('SELECT facts FROM devices WHERE device_id=?', (device_id,)).first()
        if row is None:
            raise APIError(404, 'DEVICE_NOT_FOUND', 'Saved device was not found.')
        return row[0]

    @app.get('/api/v1/devices/{device_id}', response_model=DeviceContext)
    async def device(device_id: str, request: Request):
        actor = authorize(request)
        if not policy.allows(actor[0], device_id=device_id):
            raise APIError(403, 'PERMISSION_DENIED', 'Device access is not permitted.')
        import json
        return json.loads(require_device(device_id))

    def saved(request, device_id, capability):
        actor = authorize(request)
        if not policy.allows(actor[0], device_id=device_id):
            raise APIError(403, 'PERMISSION_DENIED', 'Device access is not permitted.')
        require_device(device_id)
        return ProjectionService(database).saved(device_id, capability)

    @app.get('/api/v1/devices/{device_id}/backups',response_model=BackupPage)
    async def saved_backups(device_id: str,request: Request,limit: int=Query(default=100,ge=1,le=100),offset: int=Query(default=0,ge=0,le=2147483647)):
        actor=authorize(request)
        if not policy.allows(actor[0],device_id=device_id):raise APIError(403,'PERMISSION_DENIED','Device access is not permitted.')
        require_device(device_id)
        from .backup_metadata import BackupMetadata
        return BackupMetadata(database).saved(device_id,limit,offset)

    @app.get('/api/v1/devices/{device_id}/backups/attempts',response_model=BackupAttemptPage)
    async def backup_attempts(device_id: str,request: Request,limit: int=Query(default=100,ge=1,le=100),offset: int=Query(default=0,ge=0,le=2147483647)):
        actor=authorize(request)
        if not policy.allows(actor[0],device_id=device_id):raise APIError(403,'PERMISSION_DENIED','Device access is not permitted.')
        require_device(device_id)
        from .backup_metadata import BackupMetadata
        return BackupMetadata(database).attempts(device_id,limit,offset)

    @app.get('/api/v1/configuration-backups/{backup_id}/artifact',response_class=Response,
              responses={200:{'content':{'application/octet-stream':{}},'description':'Private validated configuration snapshot, maximum128MiB; live session/admin checks before every chunk'}})
    async def download_backup(backup_id: str,request: Request):
        actor=authorize(request,admin=True)
        from .backup_metadata import BackupMetadata
        from starlette.concurrency import run_in_threadpool
        try:file,size=await run_in_threadpool(BackupMetadata(database).download,actor[0],backup_id)
        except PermissionError:raise APIError(403,'PERMISSION_DENIED','Administrator permission is required.')
        except (RunUnavailable,OSError):raise APIError(404,'BACKUP_UNAVAILABLE','Protected capture is unavailable or changed.')
        from .file_response import FileStreamResponse
        return FileStreamResponse(file,size,filename='configuration-backup.txt',
            authorize=lambda:protected_stream_authorization(request,actor[0]),
            on_error=lambda exc:handled_diagnostic(request,exc,'BACKUP_STREAM_UNAVAILABLE'))

    @app.get('/api/v1/devices/{device_id}/compliance',response_model=SavedCompliance)
    async def saved_compliance(device_id: str,request: Request,policy_id: str=Query(min_length=1,max_length=128),policy_digest: str=Query(pattern=r'^[0-9a-f]{64}$')):
        actor=authorize(request)
        if not policy.allows(actor[0],device_id=device_id):raise APIError(403,'PERMISSION_DENIED','Device access is not permitted.')
        require_device(device_id)
        from .compliance_projection import ComplianceProjection
        return ComplianceProjection(database).saved(device_id,policy_id,policy_digest)

    @app.get('/api/v1/devices/{device_id}/compliance/history',response_model=ComplianceHistory)
    async def compliance_history(device_id: str,request: Request,limit: int=Query(default=100,ge=1,le=100),offset: int=Query(default=0,ge=0,le=2147483647)):
        actor=authorize(request)
        if not policy.allows(actor[0],device_id=device_id):raise APIError(403,'PERMISSION_DENIED','Device access is not permitted.')
        require_device(device_id)
        from .compliance_projection import ComplianceProjection
        return ComplianceProjection(database).history(device_id,limit,offset)

    @app.get('/api/v1/devices/{device_id}/interfaces', response_model=SavedObservation[SavedInterface])
    async def interfaces(device_id: str, request: Request):
        return saved(request, device_id, 'interfaces')

    @app.get('/api/v1/devices/{device_id}/forwarding', response_model=SavedObservation[SavedForwarding])
    async def forwarding(device_id: str, request: Request):
        return saved(request, device_id, 'forwarding')

    @app.get('/api/v1/devices/{device_id}/vlan-objects', response_model=SavedObservation[SavedVlanObject])
    async def vlan_objects(device_id: str, request: Request):
        return saved(request, device_id, 'vlan_objects')

    @app.get('/api/v1/devices/{device_id}/mac-addresses', response_model=SavedMacObservation | SavedVlanMacObservation)
    async def mac_addresses(device_id: str, request: Request,vlan: int | None=Query(default=None,ge=1,le=4094)):
        if vlan is None:
            return saved(request,device_id,'mac')
        actor=authorize(request)
        if not policy.allows(actor[0],device_id=device_id):
            raise APIError(403,'PERMISSION_DENIED','Device access is not permitted.')
        require_device(device_id)
        return {**ProjectionService(database).saved(device_id,'mac_vlan',vlan=vlan),'vlan':vlan}

    base_openapi=app.openapi
    def authenticated_openapi():
        schema=base_openapi()
        schema.setdefault('components',{})['securitySchemes']={
            'SessionCookie':{'type':'apiKey','in':'cookie','name':'__Host-orbitflow' if secure_cookies else 'orbitflow',
                'description':'Secure revocable local session; current role/device scope is checked on each request.'},
            'CSRFToken':{'type':'apiKey','in':'header','name':'X-CSRF-Token',
                'description':'Use the token returned by login for every authenticated state-changing request.'}}
        schema['security']=[{'SessionCookie':[]}]
        for path,operations in schema['paths'].items():
            for method,operation in operations.items():
                if method not in {'get','post','put','delete','patch','head','options'}:continue
                if path=='/api/v1/auth/login':operation['security']=[]
                elif method in {'post','put','delete','patch'}:operation['security']=[{'SessionCookie':[],'CSRFToken':[]}]
        return schema
    app.openapi=authenticated_openapi
    from .file_response import LiveDownloadAuthorization
    app.add_middleware(LiveDownloadAuthorization)

    return app
