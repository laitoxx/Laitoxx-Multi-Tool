from __future__ import annotations

import re

_PHP_SOURCE = r"<\?(?:php|=)"
_SQL_DUMP = r"\b(?:CREATE TABLE|INSERT INTO|DROP TABLE|CREATE DATABASE)\b|-- (?:MySQL|MariaDB|PostgreSQL) (?:database )?dump"
_YAML_KEY = r"^[ \t]*(?:production|development|test|default|shared|adapter|secret_key_base)\s*:"
_PHPINFO = r"<title>[^<]*phpinfo\(\)|PHP Version\s*</?"

# I match file contents because many sites answer unknown paths with status 200 and an ordinary page.
SENSITIVE_PATHS = {
    ".git/HEAD": ("critical", r"\A(?:ref: refs/|[0-9a-f]{40}\s*\Z)"),
    ".git/config": ("critical", r"^[ \t]*\[(?:core|remote|branch)\b"),
    ".env": ("critical", r"^[ \t]*(?:export\s+)?[A-Z_][A-Z0-9_]*\s*="),
    ".htaccess": (
        "low",
        r"^[ \t]*(?:<IfModule|<Files|Rewrite(?:Engine|Rule|Cond)|Options|Order|Require|Deny|Allow|Auth\w+|ErrorDocument)\b",
    ),
    "phpinfo.php": ("medium", _PHPINFO),
    "info.php": ("medium", _PHPINFO),
    "wp-config.php.bak": ("critical", _PHP_SOURCE),
    "wp-config.php~": ("critical", _PHP_SOURCE),
    "config.php.bak": ("critical", _PHP_SOURCE),
    "database.yml": ("critical", _YAML_KEY),
    "Gemfile": ("low", r"^[ \t]*(?:source|gem|ruby)\s+['\"]"),
    "composer.json": ("low", r"\A\s*\{[\s\S]*\"(?:require|require-dev|autoload|name)\"\s*:"),
    "package.json": ("low", r"\A\s*\{[\s\S]*\"(?:dependencies|devDependencies|scripts|name)\"\s*:"),
    ".DS_Store": ("low", r"\A\x00\x00\x00\x01Bud1"),
    "backup.sql": ("critical", _SQL_DUMP),
    "dump.sql": ("critical", _SQL_DUMP),
    "db.sql": ("critical", _SQL_DUMP),
    "admin/config.php": ("critical", _PHP_SOURCE),
    "config/database.php": ("critical", _PHP_SOURCE),
    "config/secrets.yml": ("critical", _YAML_KEY),
}
SIGNATURE_BYTES = 65536
_HTML_START = re.compile(r"\s*<(?:!doctype|html|head|body)\b", re.IGNORECASE)
_COMMENT_START = re.compile(r"\s*<!--")


def is_html(sample: str) -> bool:
    # I skip leading comments in a loop because a single pattern backtracks exponentially on hostile pages.
    position = 0
    while comment := _COMMENT_START.match(sample, position):
        end = sample.find("-->", comment.end())
        if end < 0:
            return False
        position = end + 3
    return _HTML_START.match(sample, position) is not None


def is_exposed(path: str, content: bytes) -> bool:
    # I decode as Latin-1 because it maps every byte and keeps binary signatures intact.
    sample = content[:SIGNATURE_BYTES].decode("latin-1").removeprefix("\u00ef\u00bb\u00bf")
    pattern = SENSITIVE_PATHS[path][1]
    if pattern != _PHPINFO and is_html(sample):
        return False
    return re.search(pattern, sample, re.MULTILINE) is not None
