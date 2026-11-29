"""One application-wide pending budget for the single managed scheduler."""
PENDING_LIMIT=100


def pending_count(connection):
    return connection.exec_driver_sql("""SELECT
        (SELECT count(*) FROM inventory_jobs WHERE state IN ('queued','running'))+
        (SELECT count(*) FROM configuration_operations WHERE state IN ('queued','running'))+
        (SELECT count(*) FROM configuration_observation_jobs WHERE state IN ('queued','running'))+
        (SELECT count(*) FROM manual_operations WHERE state='running')""").scalar_one()
