"""Local backend administration; passwords are read only through hidden input."""
import argparse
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
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8000)
    worker = sub.add_parser('worker', help='Run exclusive Linux read-only inventory worker')
    worker.add_argument('--workbook', type=Path, default=Path('data/input/devices.xlsx'))
    for option in ('proxy', 'cluster', 'bastion-host', 'bastion-user'):
        worker.add_argument('--' + option, required=True)
    worker.add_argument('--teleport-key-path', type=Path, required=True)
    worker.add_argument('--teleport-cert-path', type=Path, required=True)
    worker.add_argument('--tsh-path', default='tsh')
    worker.add_argument('--config', type=Path, default=Path('orbitflow.toml'))
    schema = sub.add_parser('openapi', help='Write the currently implemented HTTP contract')
    schema.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    database = ApplicationDatabase(args.database)
    try:
        database.initialize()
        if args.action == 'bootstrap':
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
            stop = Event()
            previous = signal.signal(signal.SIGTERM, lambda *_: stop.set())
            try:
                run_worker(InventoryJobs(database, args.workbook), TransportConfig(
                    proxy=args.proxy, cluster=args.cluster, bastion_host=args.bastion_host,
                    bastion_user=args.bastion_user, teleport_key_path=args.teleport_key_path,
                    teleport_cert_path=args.teleport_cert_path, tsh_path=args.tsh_path),
                    execution_config=load_execution_config(args.config), stop=stop)
            finally:
                signal.signal(signal.SIGTERM, previous)
        elif args.action in {'serve', 'openapi'}:
            from .api import create_app
            app = create_app(database)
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
