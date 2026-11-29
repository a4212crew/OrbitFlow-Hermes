"""Job diagnostics retain causal frames without exception text or outcome changes."""
from pathlib import Path
from orbitflow.backend.job_diagnostics import record
from test_backend_mac_jobs import environment
from test_backend_mac_projection import pipeline


def test_configuration_exception_correlation_is_sanitized(environment,tmp_path,monkeypatch):
    from orbitflow.backend import job_diagnostics as module
    db=environment[0]
    try:
        try:raise ValueError('raw-secret-operand')
        except ValueError as exc:raise OSError('raw-device-output') from exc
    except OSError as exc:
        assert record(db,'execution_failed','opaque-operation',workflow='manual_configuration',exception=exc,log_root=tmp_path/'logs')
    logs=''.join(path.read_text() for path in (tmp_path/'logs').rglob('*.log'))
    assert 'opaque-operation' in logs and 'manual_configuration' in logs
    assert 'raw-secret-operand' not in logs and 'raw-device-output' not in logs
    def broken(*args,**kwargs):raise OSError('private failure')
    monkeypatch.setattr(module,'module_logger',broken)
    assert record(db,'execution_finished','opaque-operation',workflow='manual_configuration',state='completed') is False
    with db.engine.connect() as c:assert c.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='job_diagnostic_unavailable'").scalar_one()==1
