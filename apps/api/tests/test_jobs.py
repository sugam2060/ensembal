from jobs import queue_conninfo


def test_the_queue_gets_its_tls_setting_under_the_name_its_driver_knows() -> None:
    conninfo = queue_conninfo(
        "postgresql+asyncpg://worker:p%40ss@db.example:5432/support?ssl=require"
    )

    assert conninfo == "postgresql://worker:p%40ss@db.example:5432/support?sslmode=require"


def test_a_url_without_tls_settings_only_changes_driver() -> None:
    conninfo = queue_conninfo("postgresql+asyncpg://worker:worker@127.0.0.1:5432/support")

    assert conninfo == "postgresql://worker:worker@127.0.0.1:5432/support"
