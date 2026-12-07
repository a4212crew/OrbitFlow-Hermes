"""Add source-scoped UNMS generations without modifying physical observations."""
from alembic import op

revision = '0026_unms_inventory'
down_revision = '0025_protected_artifacts'
branch_labels = depends_on = None


def upgrade():
    c = op.get_bind()
    statements = [
        'CREATE TABLE unms_sources (source_id TEXT PRIMARY KEY, origin TEXT NOT NULL, visibility TEXT NOT NULL)',
        'CREATE TABLE unms_runs (run_id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES unms_sources(source_id), digest TEXT NOT NULL, manifest TEXT NOT NULL, receipt TEXT NOT NULL, committed_at TEXT NOT NULL, UNIQUE(source_id,run_id))',
        'CREATE TABLE unms_heads (source_id TEXT PRIMARY KEY REFERENCES unms_sources(source_id), run_id TEXT NOT NULL, FOREIGN KEY(source_id,run_id) REFERENCES unms_runs(source_id,run_id))',
        'CREATE TABLE unms_sites (source_id TEXT NOT NULL,run_id TEXT NOT NULL,site_id TEXT NOT NULL,parent_id TEXT,name TEXT,payload TEXT NOT NULL,PRIMARY KEY(source_id,run_id,site_id),FOREIGN KEY(source_id,run_id) REFERENCES unms_runs(source_id,run_id))',
        'CREATE TABLE unms_devices (source_id TEXT NOT NULL,run_id TEXT NOT NULL,device_id TEXT NOT NULL,site_id TEXT,name TEXT,equipment_class TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(source_id,run_id,device_id),FOREIGN KEY(source_id,run_id,site_id) REFERENCES unms_sites(source_id,run_id,site_id),FOREIGN KEY(source_id,run_id) REFERENCES unms_runs(source_id,run_id))',
        'CREATE TABLE unms_interfaces (source_id TEXT NOT NULL,run_id TEXT NOT NULL,device_id TEXT NOT NULL,interface_id TEXT NOT NULL,display_name TEXT,description TEXT,raw_type TEXT,payload TEXT NOT NULL,PRIMARY KEY(source_id,run_id,device_id,interface_id),FOREIGN KEY(source_id,run_id,device_id) REFERENCES unms_devices(source_id,run_id,device_id))',
        'CREATE TABLE unms_addresses (source_id TEXT NOT NULL,run_id TEXT NOT NULL,device_id TEXT NOT NULL,interface_id TEXT,field_path TEXT NOT NULL,ordinal INTEGER NOT NULL,value TEXT NOT NULL,role TEXT NOT NULL,observed_at TEXT NOT NULL,FOREIGN KEY(source_id,run_id,device_id) REFERENCES unms_devices(source_id,run_id,device_id))',
        'CREATE TABLE unms_links (source_id TEXT NOT NULL,run_id TEXT NOT NULL,link_id TEXT NOT NULL,raw_type TEXT,state TEXT,origin TEXT,payload TEXT NOT NULL,PRIMARY KEY(source_id,run_id,link_id),FOREIGN KEY(source_id,run_id) REFERENCES unms_runs(source_id,run_id))',
        'CREATE TABLE unms_endpoints (source_id TEXT NOT NULL,run_id TEXT NOT NULL,link_id TEXT NOT NULL,side TEXT NOT NULL CHECK(side IN (\'from\',\'to\')),site_id TEXT,device_id TEXT,interface_id TEXT,payload TEXT NOT NULL,PRIMARY KEY(source_id,run_id,link_id,side),FOREIGN KEY(source_id,run_id,link_id) REFERENCES unms_links(source_id,run_id,link_id),FOREIGN KEY(source_id,run_id,site_id) REFERENCES unms_sites(source_id,run_id,site_id),FOREIGN KEY(source_id,run_id,device_id) REFERENCES unms_devices(source_id,run_id,device_id),FOREIGN KEY(source_id,run_id,device_id,interface_id) REFERENCES unms_interfaces(source_id,run_id,device_id,interface_id))',
        'CREATE TABLE unms_classifications (source_id TEXT NOT NULL,run_id TEXT NOT NULL,link_id TEXT NOT NULL,orientation INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(source_id,run_id,link_id,orientation),FOREIGN KEY(source_id,run_id,link_id) REFERENCES unms_links(source_id,run_id,link_id))',
        'CREATE TABLE unms_presence (source_id TEXT NOT NULL REFERENCES unms_sources(source_id),family TEXT NOT NULL,identity TEXT NOT NULL,first_seen TEXT NOT NULL,last_seen TEXT NOT NULL,last_run TEXT NOT NULL REFERENCES unms_runs(run_id),present INTEGER NOT NULL CHECK(present IN(0,1)),status TEXT,payload TEXT NOT NULL,PRIMARY KEY(source_id,family,identity))',
        'CREATE TABLE unms_history (source_id TEXT NOT NULL,run_id TEXT NOT NULL,family TEXT NOT NULL,identity TEXT NOT NULL,event TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(source_id,run_id,family,identity),FOREIGN KEY(source_id,run_id) REFERENCES unms_runs(source_id,run_id))',
        'CREATE TABLE unms_site_classifications (source_id TEXT NOT NULL,run_id TEXT NOT NULL,site_id TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(source_id,run_id,site_id),FOREIGN KEY(source_id,run_id,site_id) REFERENCES unms_sites(source_id,run_id,site_id))',
        'CREATE TABLE unms_manual (source_id TEXT NOT NULL REFERENCES unms_sources(source_id),family TEXT NOT NULL,identity TEXT NOT NULL,note TEXT,physical_device_id TEXT,PRIMARY KEY(source_id,family,identity))',
        'CREATE INDEX unms_device_site ON unms_devices(source_id,run_id,site_id)',
        'CREATE INDEX unms_history_identity ON unms_history(source_id,family,identity,run_id)',
    ]
    for statement in statements:
        c.exec_driver_sql(statement)


def downgrade():
    raise RuntimeError('Restore an operator-validated backup to downgrade')
