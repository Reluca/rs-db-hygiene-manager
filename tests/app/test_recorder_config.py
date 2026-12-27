import recorder_config


def test_detects_mariadb_url_from_include_and_secret(tmp_path):
    (tmp_path / "configuration.yaml").write_text("recorder: !include recorder.yaml\n", encoding="utf-8")
    (tmp_path / "recorder.yaml").write_text("db_url: !secret recorder_url\n", encoding="utf-8")
    (tmp_path / "secrets.yaml").write_text(
        'recorder_url: "mysql+pymysql://ha%40user:p%40ss@db.example:3307/home%2Dass?ssl=true"\n',
        encoding="utf-8",
    )

    found = recorder_config.detect(str(tmp_path / "configuration.yaml"))

    assert found["backend"] == "mariadb"
    assert found["settings"] == {
        "backend": "mariadb",
        "db_host": "db.example",
        "db_port": 3307,
        "db_name": "home-ass",
        "db_benutzer": "ha@user",
        "db_passwort": "p@ss",
        "db_socket": "",
        "db_tls_ca": "",
        "db_tls": True,
    }
    resolved = recorder_config.resolve({"db_typ": "auto"}, str(tmp_path / "configuration.yaml"))
    assert resolved["settings"]["db_port"] == 3307
    assert resolved["settings"]["db_tls"] is True


def test_detects_sqlite_and_keeps_default_when_recorder_url_missing(tmp_path):
    config = tmp_path / "configuration.yaml"
    config.write_text("recorder:\n  db_url: sqlite:////mnt/ha/recorder.db\n", encoding="utf-8")
    found = recorder_config.detect(str(config))
    assert found["backend"] == "sqlite"
    assert found["settings"]["db_pfad"] == "/mnt/ha/recorder.db"

    config.write_text("recorder:\n  purge_keep_days: 30\n", encoding="utf-8")
    found = recorder_config.detect(str(config))
    assert found["backend"] == "sqlite"
    assert found["settings"]["db_pfad"] == recorder_config.DEFAULT_DB_PATH


def test_detects_recorder_url_in_homeassistant_package(tmp_path):
    config = tmp_path / "configuration.yaml"
    config.write_text(
        'homeassistant:\n  packages:\n    recorder_settings: !include recorder_package.yaml\n',
        encoding="utf-8",
    )
    (tmp_path / "recorder_package.yaml").write_text(
        'recorder:\n  db_url: "mysql://ha@db.internal/homeassistant"\n',
        encoding="utf-8",
    )

    found = recorder_config.detect(str(config))

    assert found["backend"] == "mariadb"
    assert found["settings"]["db_host"] == "db.internal"
    assert found["settings"]["db_name"] == "homeassistant"


def test_unresolved_secret_or_unreadable_configuration_requires_manual_setup(tmp_path):
    config = tmp_path / "configuration.yaml"
    config.write_text("recorder: !include recorder.yaml\n", encoding="utf-8")
    (tmp_path / "recorder.yaml").write_text("db_url: !secret missing_url\n", encoding="utf-8")

    found = recorder_config.detect(str(config))
    assert found["status"] == "manual"
    assert found["backend"] == "sqlite"
    assert found["manual"] == ["recorder.db_url"]

    missing = recorder_config.detect(str(tmp_path / "missing.yaml"))
    assert missing["status"] == "manual"
    assert missing["backend"] == "sqlite"
    manual = recorder_config.resolve({"db_typ": "mariadb"}, str(tmp_path / "missing.yaml"))
    assert manual["backend"] == "mariadb"
    assert manual["settings"]["db_port"] == 3306


def test_options_override_detected_values_and_backend(tmp_path):
    config = tmp_path / "configuration.yaml"
    config.write_text(
        'recorder:\n  db_url: "mysql://detected:secret@db.internal:3307/homeassistant?ssl=true"\n',
        encoding="utf-8",
    )
    detected = recorder_config.resolve({"db_typ": "auto"}, str(config))
    assert detected["settings"]["db_port"] == 3307
    assert detected["settings"]["db_tls"] is True

    resolved = recorder_config.resolve(
        {"db_typ": "auto", "db_host": "manual.host", "db_port": 3309, "db_tls": False, "db_passwort": "manual-secret",
         "mariadb_batch_size": 400},
        str(config),
    )
    assert resolved["backend"] == "mariadb"
    assert resolved["settings"]["db_host"] == "manual.host"
    assert resolved["settings"]["db_port"] == 3309
    assert resolved["settings"]["db_tls"] is False
    assert resolved["settings"]["db_passwort"] == "manual-secret"
    assert resolved["batch_size"] == 400

    forced_sqlite = recorder_config.resolve({"db_typ": "sqlite", "db_pfad": "/data/alternate.db"}, str(config))
    assert forced_sqlite["backend"] == "sqlite"
    assert forced_sqlite["settings"]["db_pfad"] == "/data/alternate.db"


def test_public_options_never_expose_credentials_or_raw_url():
    public = recorder_config.public_options({
        "db_typ": "mariadb", "db_passwort": "not-for-ui", "db_analyse_passwort": "also-secret",
        "db_url": "mysql://user:secret@host/db", "db_host": "host",
    })
    assert public == {"db_typ": "mariadb", "db_host": "host"}
