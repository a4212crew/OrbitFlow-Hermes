"""Executable deployment configuration agrees with actual CLI and trust boundary."""
import configparser
from pathlib import Path
import shlex
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def test_services_use_current_cli_and_protected_single_host_layout():
    for name,command in [('orbitflow-api','serve'),('orbitflow-worker','worker')]:
        unit=configparser.ConfigParser(interpolation=None,strict=False)
        unit.read(ROOT/'deployment/systemd'/f'{name}.service')
        service=unit['Service']
        assert service['User']=='orbitflow' and service['UMask']=='0077'
        assert service['ProtectSystem']=='strict' and service['NoNewPrivileges']=='true'
        assert service['WorkingDirectory']=='/opt/orbitflow'
        assert 'data/application/orbitflow.db' in service['ExecStart']
        invocation=shlex.split(service['ExecStart'])
        result=subprocess.run([sys.executable,'-m','orbitflow.backend',command,'--help'],capture_output=True,text=True,check=True)
        options={part for part in invocation if part.startswith('--')}
        for option in options-{'--database'}:assert option in result.stdout
        assert 'controller' not in service['ExecStart']
        if command=='serve':
            assert '--host 127.0.0.1' in service['ExecStart']
            assert '--manual-profile' not in service['ExecStart']
        else:
            assert '--teleport-key-path' in service['ExecStart'] and 'EnvironmentFile' in service


def test_proxy_keeps_tls_sse_and_body_limits_without_trusting_forwarded_identity():
    config=(ROOT/'deployment/nginx/orbitflow.conf.example').read_text()
    for setting in ('listen 443 ssl;','ssl_protocols TLSv1.2 TLSv1.3;',
                    'client_max_body_size 16m;','proxy_buffering off;',
                    'proxy_cache off;','proxy_pass http://127.0.0.1:8000;',
                    'proxy_set_header X-Forwarded-For "";','error_log /dev/null crit;'):
        assert setting in config
    assert 'proxy_read_timeout 3700s;' in config
    assert '$request_uri' not in config and '$args' not in config
    assert 'Authorization' not in config and 'Cookie' not in config
