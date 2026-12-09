"""Explicit local administrative collection/preview/promotion/read-only queries."""
import argparse
import json
from pathlib import Path

from .privacy import private_path
from .staging import Stage, StageError
from .validation import canonical, digest


def _config(path, *, collecting=True):
    path = Path(path).absolute()
    private_path(path)
    if path.stat().st_size > 1024*1024:
        raise StageError('configuration budget exceeded')
    config = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(config, dict):
        raise StageError('invalid trusted configuration')
    legacy = 'helper_path' in config or 'helper_sha256' in config
    required = ({'source_id', 'origin', 'visibility', 'helper_path', 'helper_sha256', 'project_id'} if legacy else
                {'version', 'source_id', 'origin', 'visibility', 'bindings_path', 'binding'})
    if not required <= config.keys() or config.keys() - required - {'coverage'}:
        raise StageError('invalid trusted configuration')
    from .client import origin
    origin(config['origin'])
    if any(not isinstance(config[key], str) or not config[key] for key in required - {'version'}):
        raise StageError('invalid trusted configuration')
    if legacy:
        if collecting:
            raise StageError('migration-required: configure product-owned Credentials & integrations; no helper import')
    elif (type(config['version']) is not int or config['version'] != 2 or config['binding'] != 'unms'
            or not Path(config['bindings_path']).is_absolute()):
        raise StageError('invalid trusted configuration')
    return config


def main(argv=None):
    parser = argparse.ArgumentParser(prog='orbitflow-unms')
    commands = parser.add_subparsers(dest='command', required=True)
    query_parser = commands.add_parser('query')
    query_parser.add_argument('--database', required=True)
    query_parser.add_argument('--source', required=True)
    query_parser.add_argument('--kind', required=True, choices=('sites', 'devices', 'interfaces', 'links', 'run-summary'))
    query_parser.add_argument('--limit', type=int, default=100)
    query_parser.add_argument('--offset', type=int, default=0)
    query_parser.add_argument('--site')
    query_parser.add_argument('--device')
    query_parser.add_argument('--format', choices=('json', 'csv'), default='json')
    preview = commands.add_parser('preview')
    preview.add_argument('--stage', required=True)
    collect = commands.add_parser('collect')
    collect.add_argument('--config', required=True)
    collect.add_argument('--stage-root', required=True)
    collect.add_argument('--expected-head')
    collect.add_argument('--retain-stage', action='store_true')
    promote_parser = commands.add_parser('promote')
    promote_parser.add_argument('--config', required=True)
    promote_parser.add_argument('--stage', required=True)
    promote_parser.add_argument('--database', required=True)
    args = parser.parse_args(argv)
    try:
        # These branches precede even importing ApplicationDatabase. Neither
        # malformed queries nor missing files may create/migrate a main DB.
        if args.command == 'query':
            from .queries import query, render
            print(render(query(args.database, args.source, args.kind, limit=args.limit, offset=args.offset,
                               site=args.site, device=args.device), args.format))
            return 0
        if args.command == 'preview':
            frozen = Stage(Path(args.stage).absolute()).read()
            print(canonical({key: frozen[key] for key in ('run_id', 'source_id', 'digest', 'validation')}))
            return 0
        config = _config(args.config, collecting=args.command == 'collect')
        if args.command == 'collect':
            from .collector import supervise, collection_worker
            with Stage.create(Path(args.stage_root).absolute(), source_id=config['source_id'],
                    origin=config['origin'], visibility=config['visibility'], expected_head=args.expected_head) as stage:
                result = supervise(collection_worker, (config, str(stage.path)))
                if args.retain_stage:
                    result['stage_path'] = str(stage.path)
                    result['retention_limit_hours'] = 24
                    stage._owned = False
                print(canonical(result))
            return 0
        stage = Stage(Path(args.stage).absolute())
        frozen = stage.read()
        if (frozen['source_id'], frozen['origin'], frozen['visibility']) != (
                config['source_id'], config['origin'], config['visibility']):
            raise StageError('stage does not match trusted source configuration')
        if digest(frozen['coverage']) != digest(config.get('coverage')) or not frozen['validation']['eligible']:
            raise StageError('stage coverage is not currently qualified')
        path = Path(args.database).absolute()
        private_path(path)
        private_path(path.parent)
        from orbitflow.backend.database import ApplicationDatabase
        from .sync import promote
        database = ApplicationDatabase(path, pooled=False)
        try:
            # Schema upgrades are the existing explicit application maintenance
            # action, never a side effect of a failed/stale promotion attempt.
            receipt = promote(database, stage)
        finally:
            database.close()
        # Only remove the exact verified producer directory, after durable receipt.
        if stage.path.name == 'stage.sqlite' and stage.path.parent.name == 'unms-' + frozen['run_id']:
            stage._owned = True
            stage.close()
        print(canonical(receipt))
        return 0
    except Exception as error:
        # No argparse credential flags exist; never expose config/HTTP/vault
        # exception bodies or traceback locals through administrative output.
        from orbitflow.secrets import public_code
        code = public_code(error)
        print(canonical({'ok': False, 'code': code, 'error': 'UNMS operation failed; details suppressed',
                         'live_completeness': 'NOT VERIFIED'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
