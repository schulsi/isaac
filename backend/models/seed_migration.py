"""Replace the original SQLite UNIQUE(name) with uniqueness for active seeds."""
from sqlalchemy import MetaData, Table, UniqueConstraint
from sqlalchemy.schema import CreateTable

from .seeds import active_seed_name


def _global_indexes(conn):
    # SQLite represents both inline UNIQUE constraints and standalone indexes here.
    indexes = conn.exec_driver_sql("PRAGMA index_list('seeds')").mappings().all()
    return [
        index for index in indexes if index["unique"] and not index["partial"]
        and conn.exec_driver_sql(
            "SELECT name FROM pragma_index_info(?)", (index["name"],)
        ).scalars().all() == ["name"]
    ]


def _rebuild(conn, obsolete):
    # Reflect the installed schema so extra columns from older releases survive.
    table = Table("seeds", MetaData(), autoload_with=conn)
    constraints = [c for c in table.constraints if isinstance(c, UniqueConstraint)
                   and c.columns.keys() == ["name"]]
    if not constraints:
        raise RuntimeError("Cannot identify the legacy seed name constraint")
    for constraint in constraints:
        table.constraints.remove(constraint)
    objects = conn.exec_driver_sql(
        "SELECT name, sql FROM sqlite_master WHERE tbl_name='seeds' "
        "AND type IN ('index', 'trigger') AND sql IS NOT NULL"
    ).all()
    table.name = "seeds_migrating"
    conn.execute(CreateTable(table))
    quote = conn.dialect.identifier_preparer.quote
    columns = ", ".join(quote(c.name) for c in table.columns if c.computed is None)
    conn.exec_driver_sql(f"INSERT INTO seeds_migrating ({columns}) SELECT {columns} FROM seeds")
    conn.exec_driver_sql("DROP TABLE seeds")
    conn.exec_driver_sql("ALTER TABLE seeds_migrating RENAME TO seeds")
    for name, sql in objects:
        if name not in obsolete:
            conn.exec_driver_sql(sql)


def migrate_seed_names(conn):
    """Run on a dedicated startup connection outside the schema creation transaction."""
    if conn.dialect.name != "sqlite":
        return
    if not _global_indexes(conn):
        active_seed_name.create(conn, checkfirst=True)
        conn.commit()
        return

    # Disable cascading deletes before BEGIN, restoring the connection setting afterwards.
    foreign_keys = conn.exec_driver_sql("PRAGMA foreign_keys").scalar_one()
    conn.commit()
    try:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        if conn.exec_driver_sql("PRAGMA foreign_keys").scalar_one():
            raise RuntimeError("Cannot safely rebuild seeds with foreign keys enabled")
        # Explicit BEGIN includes DDL in the rollback even with SQLite legacy transaction control.
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        indexes = _global_indexes(conn)
        if any(index["origin"] == "u" for index in indexes):
            _rebuild(conn, {index["name"] for index in indexes})
        else:
            for index in indexes:
                name = conn.dialect.identifier_preparer.quote(index["name"])
                conn.exec_driver_sql(f"DROP INDEX {name}")
        active_seed_name.create(conn, checkfirst=True)
        if _global_indexes(conn):
            raise RuntimeError("Legacy seed name constraint still present")
        conn.commit()
    finally:
        conn.rollback()
        if foreign_keys:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            conn.commit()
