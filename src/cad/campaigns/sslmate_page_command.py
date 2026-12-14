"""Prepare a constrained curl command for a CT page without executing it.

Cursor eligibility, remote allocation, pacing, budgets and native-output
retention are the responsibility of the eventual campaign runner.
"""
from __future__ import annotations

from pathlib import PurePosixPath
import re
import shlex
from urllib.parse import parse_qsl, urlencode, urlsplit

from cad.campaigns.validation import _name

_PATH = re.compile(r'/[A-Za-z0-9_./-]+\Z')
_BASE = 'https://api.certspotter.com/v1/issuances'
_FLAGS = ['-sS', '--fail-with-body', '--write-out', '__CAD_HTTP_STATUS__%{http_code}']


def prepare(*, root: str, after: str | None, credential_config: str) -> dict:
    """Return a deterministic argv and raw command, with no access to the file.

    The returned declaration is not permission to execute and does not prove the
    cursor was observed. Its URL is deliberately restricted to the common CT
    catalogue's full-domain, expanded-name query.
    """
    if not isinstance(root, str) or _name(root) != root:
        raise ValueError('canonical root required')
    if (not isinstance(credential_config, str) or not _PATH.fullmatch(credential_config)
            or str(PurePosixPath(credential_config)) != credential_config
            or '..' in PurePosixPath(credential_config).parts):
        raise ValueError('canonical absolute credential configuration path required')
    if after is not None:
        try:
            invalid = (not isinstance(after, str) or not after or len(after.encode('utf-8')) > 1024
                       or any(ord(c) < 32 or ord(c) == 127 for c in after))
        except UnicodeError as exc:
            raise ValueError('invalid opaque cursor') from exc
        if invalid:
            raise ValueError('invalid opaque cursor')
    parameters = [('domain', root), ('include_subdomains', 'true'), ('match_wildcards', 'false'),
                  ('expand', 'dns_names')]
    if after is not None:
        parameters.append(('after', after))
    url = _BASE + '?' + urlencode(parameters)
    argv = ['curl', '--disable', '--config', credential_config, *_FLAGS, url]
    return {'schema': 'cad-sslmate-page-command-v1', 'argv': argv, 'raw_action': shlex.join(argv),
            'root': root, 'after': after, 'ready_to_execute': False,
            'scope': 'Command declaration only; cursor delivery, allocation, budgets and execution are unverified.'}


def recognize(argv: list[str]) -> tuple[str, str | None] | None:
    """Recognize only canonical commands produced by :func:`prepare`."""
    if not isinstance(argv, list) or len(argv) != 9 or any(not isinstance(item, str) for item in argv):
        return None
    try:
        parsed = urlsplit(argv[-1])
        if (parsed.scheme, parsed.netloc, parsed.path, parsed.fragment) != ('https', 'api.certspotter.com',
                                                                            '/v1/issuances', ''):
            return None
        query = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
        if len(query) not in (4, 5) or [key for key, _ in query] not in (
                ['domain', 'include_subdomains', 'match_wildcards', 'expand'],
                ['domain', 'include_subdomains', 'match_wildcards', 'expand', 'after']):
            return None
        params = dict(query)
        declaration = prepare(root=params['domain'], after=params.get('after'), credential_config=argv[3])
    except (ValueError, UnicodeError, KeyError):
        return None
    if declaration['argv'] != argv:
        return None
    return declaration['root'], declaration['after']
