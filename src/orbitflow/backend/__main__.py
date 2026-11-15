"""Local backend administration; passwords are read only through hidden input."""
import argparse
from contextlib import ExitStack,closing
import getpass
import json
from pathlib import Path

from .database import ApplicationDatabase
from .security import bootstrap


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default='data/application/orbitflow.db')
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('initialize', help='Create or migrate an empty application database')
    account = sub.add_parser('bootstrap', help='Create first admin locally, once')
    account.add_argument('--username', required=True)
    serve = sub.add_parser('serve', help='Run HTTP behind a TLS reverse proxy; jobs require worker')
    profiles=serve.add_mutually_exclusive_group()
    profiles.add_argument('--transport-profile',type=Path,help='Validated routing profile for explicit readiness; does not enable manual execution')
    profiles.add_argument('--manual-profile',type=Path,help='Enable synchronous manual execution with this local protected profile; pause worker during confirmation')
    serve.add_argument('--max-active-requests',type=int,default=64)
    serve.add_argument('--max-request-bytes',type=int,default=16*1024*1024)
    serve.add_argument('--body-read-timeout',type=float,default=30.0)
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8000)
    serve.add_argument('--cors-origin',action='append',default=[],help='Exact HTTPS frontend origin; repeat up to 16')
    worker = sub.add_parser('worker', help='Run exclusive Linux collections/confirmed configuration worker')
    worker.add_argument('--workbook', type=Path, default=Path('data/input/devices.xlsx'))
    for option in ('proxy', 'cluster', 'bastion-host', 'bastion-user'):
        worker.add_argument('--' + option, required=True)
    worker.add_argument('--teleport-key-path', type=Path, required=True)
    worker.add_argument('--teleport-cert-path', type=Path, required=True)
    worker.add_argument('--tsh-path', default='tsh')
    worker.add_argument('--config', type=Path, default=Path('orbitflow.toml'))
    backup_parser=sub.add_parser('backup',help='Protected consistent application SQLite snapshot')
    backup_parser.add_argument('--output-root',type=Path,default=Path('outputs/backups/application'))
    restore_parser=sub.add_parser('restore',help='Offline restore into a new database path only')
    restore_parser.add_argument('--snapshot',type=Path,required=True)
    schema = sub.add_parser('openapi', help='Write the currently implemented HTTP contract')
    schema.add_argument('--output', required=True, type=Path)
    for action in ('backup-installation','restore-installation'):
        command=sub.add_parser(action,help='Offline coordinated private installation bundle; services must be stopped')
        command.add_argument('--installation-root',type=Path,required=action=='backup-installation')
        command.add_argument('--destination',type=Path,required=True)
        if action=='restore-installation':command.add_argument('--bundle',type=Path,required=True)
    args = parser.parse_args(argv)
    if args.action=='restore-installation':
        from .installation_backup import restore_installation
        try:print(restore_installation(args.bundle,args.destination))
        except Exception:raise SystemExit('Installation restore failed; preserve partial evidence and inspect private manifest/state') from None
        return
    if args.action=='restore':
        from .maintenance import restore,MaintenanceError
        try:print(restore(args.snapshot,args.database))
        except MaintenanceError as exc:raise SystemExit(str(exc)) from None
        return
    if args.action in {'backup','backup-installation'} and not Path(args.database).is_file():
        raise SystemExit('Application database is unavailable')
    database = ApplicationDatabase(args.database)
    try:
        with ExitStack() as ownership:
            if args.action=='serve':
                from .service_lifecycle import api_ownership
                ownership.enter_context(api_ownership(database))
            if args.action in {'serve','worker'}:
                from .maintenance import _check,_readonly
                try:
                    with closing(_readonly(database.path)) as check:_check(check)
                except Exception:raise SystemExit('Initialize the matching schema with all services stopped before starting managed services') from None
            elif args.action not in {'backup','backup-installation'}:database.initialize()
            if args.action=='backup-installation':
                from .installation_backup import backup_installation
                try:print(backup_installation(database,args.installation_root,args.destination))
                except Exception:raise SystemExit('Installation backup failed; stop all writers and inspect private partial evidence') from None
            elif args.action=='backup':
                from .maintenance import backup,MaintenanceError
                try:print(backup(database,args.output_root))
                except MaintenanceError as exc:raise SystemExit(str(exc)) from None
            elif args.action == 'bootstrap':
                password = getpass.getpass('New administrator password: ')
                confirmation = getpass.getpass('Confirm password: ')
                if password != confirmation:
                    parser.error('Passwords differ')
                bootstrap(database, args.username, password)
            elif args.action == 'worker':
                import signal
                from threading import Event
                from orbitflow.config import load_execution_config
                from orbitflow.transport import TransportConfig
                from .jobs import InventoryJobs
                from .worker import run_worker
                from .configuration_operations import ConfigurationOperations
                from .configuration_observation_jobs import ConfigurationObservationJobs
                stop = Event()
                previous = signal.signal(signal.SIGTERM, lambda *_: stop.set())
                try:
                    run_worker(InventoryJobs(database, args.workbook), TransportConfig(
                        proxy=args.proxy, cluster=args.cluster, bastion_host=args.bastion_host,
                        bastion_user=args.bastion_user, teleport_key_path=args.teleport_key_path,
                        teleport_cert_path=args.teleport_cert_path, tsh_path=args.tsh_path),
                        execution_config=load_execution_config(args.config), stop=stop,
                        configuration_operations=ConfigurationOperations(database,args.workbook),
                        configuration_observations=ConfigurationObservationJobs(database,args.workbook))
                finally:
                    signal.signal(signal.SIGTERM, previous)
            elif args.action in {'serve', 'openapi'}:
                from .api import create_app
                if args.action=='serve':
                    from .manual_operations import ManualOperations
                    ManualOperations(database).recover_interrupted()
                manual_profile=args.manual_profile if args.action=='serve' else None
                manual_transport=None
                from .worker import teleport_ready
                routing_profile=manual_profile or (args.transport_profile if args.action=='serve' else None)
                if routing_profile is not None:
                    from orbitflow.environment import load_profile
                    from orbitflow.transport import TransportConfig
                    profile=load_profile(routing_profile)
                    manual_transport=TransportConfig(**profile['teleport'])
                app = create_app(database,allowed_origins=args.cors_origin if args.action=='serve' else (),
                                 manual_profile=manual_profile,manual_transport=manual_transport,
                             max_active_requests=args.max_active_requests if args.action=='serve' else 64,
                             max_request_bytes=args.max_request_bytes if args.action=='serve' else 16*1024*1024,
                             body_read_timeout=args.body_read_timeout if args.action=='serve' else 30,
                                 teleport_readiness=(lambda:teleport_ready(manual_transport)) if manual_transport is not None else None)
                if args.action == 'serve':
                    import uvicorn
                    # Never trust forwarded client attribution from arbitrary peers.
                    uvicorn.run(app, host=args.host, port=args.port, workers=1,
                                proxy_headers=False, access_log=False)
                else:
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    args.output.write_text(json.dumps(app.openapi(), indent=2) + '\n', encoding='utf-8')
    finally:
        database.close()


if __name__ == '__main__':
    main()
