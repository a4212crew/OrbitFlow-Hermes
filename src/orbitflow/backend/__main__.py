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
    serve = sub.add_parser('serve', help='Run one backend worker behind a TLS reverse proxy')
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8000)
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
