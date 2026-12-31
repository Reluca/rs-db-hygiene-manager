"""Resolve Home Assistant Recorder settings and app-side database overrides."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from typing import Any

import yaml

DEFAULT_DB_PATH = "/homeassistant/home-assistant_v2.db"
# Zeitlimit je Abfrage der MariaDB-Analyse in Sekunden (App-Option mariadb_timeout_s)
TIMEOUT_DEFAULT_S = 120
TIMEOUT_MAX_S = 3600


@dataclass(frozen=True)
class _Tag:
    name: str
    value: str


class _Loader(yaml.SafeLoader):
    pass


def _tag(name: str):
    def construct(loader: _Loader, node: yaml.Node) -> _Tag:
        if not isinstance(node, yaml.ScalarNode):
            raise yaml.constructor.ConstructorError(None, None, f"!{name} expects a scalar", node.start_mark)
        return _Tag(name, loader.construct_scalar(node))
    return construct


for _name in ("include", "include_dir_list", "include_dir_named", "include_dir_merge_list", "include_dir_merge_named", "secret"):
    _Loader.add_constructor(f"!{_name}", _tag(_name))


class _Unresolved(Exception):
    pass


def _load_file(path: Path, root: Path, secrets: dict[str, Any], seen: set[Path]) -> Any:
    resolved = path.resolve()
    if root.resolve() not in resolved.parents and resolved != root.resolve():
        raise _Unresolved("include outside configuration directory")
    if resolved in seen:
        raise _Unresolved("recursive include")
    try:
        text = resolved.read_text(encoding="utf-8")
        data = yaml.load(text, Loader=_Loader)
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        raise _Unresolved("configuration could not be read") from None
    return _resolve(data, resolved.parent, root, secrets, seen | {resolved})


def _resolve(value: Any, base: Path, root: Path, secrets: dict[str, Any], seen: set[Path]) -> Any:
    if isinstance(value, _Tag):
        if value.name == "secret":
            if value.value not in secrets:
                raise _Unresolved("secret unavailable")
            return _resolve(secrets[value.value], root, root, secrets, seen)
        if value.name == "include":
            return _load_file(base / value.value, root, secrets, seen)
        if value.name.startswith("include_dir_"):
            directory = (base / value.value).resolve()
            if root.resolve() not in directory.parents:
                raise _Unresolved("include outside configuration directory")
            # Wie der Loader von Home Assistant: *.yaml auch aus Unterordnern, ohne versteckte Einträge und secrets.yaml
            if not directory.is_dir():
                raise _Unresolved("include directory unavailable")
            files = []
            for folder, subfolders, names in os.walk(directory):
                subfolders[:] = sorted(d for d in subfolders if not d.startswith("."))
                files += [Path(folder) / n for n in sorted(names)
                          if n.endswith(".yaml") and not n.startswith(".") and n != "secrets.yaml"]
            values = [(p.stem, _load_file(p, root, secrets, seen)) for p in files]
            if value.name == "include_dir_list":
                return [v for _, v in values if v is not None]
            if value.name == "include_dir_named":
                return {name: {} if v is None else v for name, v in values}
            if value.name == "include_dir_merge_list":
                # Dateien, die keine Liste sind, überspringt Home Assistant
                return [item for _, v in values if isinstance(v, list) for item in v]
            merged: dict[str, Any] = {}
            for _, item in values:
                if isinstance(item, dict):
                    merged.update(item)
            return merged
    if isinstance(value, dict):
        return {_resolve(k, base, root, secrets, seen): _resolve(v, base, root, secrets, seen) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v, base, root, secrets, seen) for v in value]
    return value


def _read_secrets(root: Path) -> dict[str, Any]:
    path = root / "secrets.yaml"
    if not path.exists():
        return {}
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        raise _Unresolved("secrets file could not be read") from None
    if not isinstance(data, dict):
        raise _Unresolved("secrets file is not a mapping")
    return data


def _recorder_url(raw: str) -> dict[str, Any]:
    try:
        parsed = urlsplit(raw)
        port = parsed.port
        hostname = parsed.hostname
        username, password = parsed.username, parsed.password
    except ValueError:
        raise _Unresolved("Recorder URL is invalid") from None
    scheme = parsed.scheme.split("+", 1)[0].lower()
    if scheme == "sqlite":
        path = unquote(parsed.path or "")
        if path.startswith("//"):
            path = "/" + path.lstrip("/")
        if path and not path.startswith("/"):
            path = os.path.abspath(path)
        return {"backend": "sqlite", "db_pfad": path or DEFAULT_DB_PATH}
    if scheme not in ("mysql", "mariadb"):
        raise _Unresolved("unsupported Recorder database URL")
    query = parse_qs(parsed.query)
    socket = (query.get("unix_socket") or query.get("socket") or [None])[0]
    return {
        "backend": "mariadb",
        "db_host": unquote(hostname or ""),
        "db_port": port or 3306,
        "db_name": unquote(parsed.path.lstrip("/")),
        "db_benutzer": unquote(username or ""),
        "db_passwort": unquote(password or ""),
        "db_socket": unquote(socket) if socket else "",
        "db_tls_ca": unquote((query.get("ssl_ca") or query.get("ssl-ca") or [""])[0]),
        "db_tls": (query.get("ssl") or [""])[0].lower() in ("1", "true", "yes", "on"),
    }


def detect(config_path: str = "/homeassistant/configuration.yaml") -> dict[str, Any]:
    """Return safe-to-use Recorder defaults; never include parser errors or secret values in status."""
    path = Path(config_path)
    root = path.parent
    try:
        secrets = _read_secrets(root)
        config = _load_file(path, root, secrets, set())
        if not isinstance(config, dict):
            raise _Unresolved("configuration is not a mapping")
        recorder_configs = []
        if "recorder" in config:
            recorder_configs.append(config["recorder"])
        homeassistant = config.get("homeassistant", {})
        packages = homeassistant.get("packages", {}) if isinstance(homeassistant, dict) else {}
        if isinstance(packages, dict):
            recorder_configs.extend(package["recorder"] for package in packages.values()
                                    if isinstance(package, dict) and "recorder" in package)
        if any(not isinstance(recorder, dict) for recorder in recorder_configs):
            raise _Unresolved("Recorder section is not a mapping")
        urls = [recorder["db_url"] for recorder in recorder_configs if "db_url" in recorder]
        if len(urls) > 1 and any(url != urls[0] for url in urls[1:]):
            raise _Unresolved("Recorder URLs are ambiguous")
        raw_url = urls[0] if urls else None
        if raw_url is None:
            return {"backend": "sqlite", "settings": {"db_pfad": DEFAULT_DB_PATH}, "status": "detected", "manual": []}
        if not isinstance(raw_url, str):
            raise _Unresolved("Recorder URL is unresolved")
        settings = _recorder_url(raw_url)
        return {"settings": settings, "backend": settings["backend"], "status": "detected", "manual": []}
    except _Unresolved:
        return {"backend": "sqlite", "settings": {"db_pfad": DEFAULT_DB_PATH},
                "status": "manual", "manual": ["recorder.db_url"]}


def resolve(options: dict[str, Any], config_path: str = "/homeassistant/configuration.yaml") -> dict[str, Any]:
    """Merge detected Recorder values with non-empty app options; explicit backend always wins."""
    found = detect(config_path)
    requested = options.get("db_typ", "auto")
    backend = requested if requested in ("sqlite", "mariadb") else found["backend"]
    settings = dict(found["settings"]) if backend == found["backend"] else {}

    keys = ("db_pfad", "db_host", "db_port", "db_name", "db_benutzer", "db_passwort",
            "db_socket", "db_tls_ca", "db_tls", "db_analyse_benutzer", "db_analyse_passwort")
    for key in keys:
        value = options.get(key)
        if value not in (None, ""):
            if key == "db_pfad" and requested == "auto" and value == DEFAULT_DB_PATH and found["backend"] == "sqlite":
                continue
            settings[key] = value

    if backend == "sqlite":
        settings["db_pfad"] = settings.get("db_pfad") or DEFAULT_DB_PATH
    else:
        settings.setdefault("db_host", "")
        settings.setdefault("db_port", 3306)
        settings.setdefault("db_name", "")
        settings.setdefault("db_benutzer", "")
        settings.setdefault("db_passwort", "")
        settings.setdefault("db_socket", "")
        settings.setdefault("db_tls_ca", "")
        settings.setdefault("db_tls", False)
    try:
        batch_size = int(options.get("mariadb_batch_size", 1000))
    except (TypeError, ValueError):
        batch_size = 1000
    try:
        timeout_s = int(options.get("mariadb_timeout_s", TIMEOUT_DEFAULT_S))
    except (TypeError, ValueError):
        timeout_s = TIMEOUT_DEFAULT_S
    status = found["status"]
    # Von Hand vollständig eingetragen: kein Hinweis „nicht erkannt“
    if status == "manual" and (requested == "sqlite" or (requested == "mariadb" and settings.get("db_name")
                                                        and (settings.get("db_host") or settings.get("db_socket")))):
        status = "configured"
    return {"backend": backend, "requested": requested, "settings": settings, "status": status,
            "manual": found["manual"], "source": "recorder" if found["status"] == "detected" else "manual",
            "batch_size": max(100, min(10000, batch_size)),
            "timeout_s": max(TIMEOUT_DEFAULT_S, min(TIMEOUT_MAX_S, timeout_s))}


def public_options(options: dict[str, Any]) -> dict[str, Any]:
    """Remove database credentials and raw URLs before app options are serialized."""
    return {key: value for key, value in options.items()
            if key not in {"db_passwort", "db_analyse_passwort", "db_url"}}
