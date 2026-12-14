"""Recognize the exact public and credential-file CT command forms.

Recognition is syntactic. It does not attest a credential file, the server,
the source's entitlement, or the completeness of its response.
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from cad.campaigns.validation import _name

_FLAGS = ['-sS', '--fail-with-body', '--write-out', '__CAD_HTTP_STATUS__%{http_code}']
_PREFIX = 'https://api.certspotter.com/v1/issuances?domain='
_SUFFIX = '&include_subdomains=true&expand=dns_names'


def sslmate_command_target(argv: list[str]) -> str | None:
    """Return the canonical target for an exact recognized command, else None.

    In the authenticated form --disable must be curl's first option. This
    prevents implicit user curl configuration from changing the request.
    The configuration path itself is recorded; its secret contents are not.
    """
    if not isinstance(argv, list) or any(not isinstance(x, str) for x in argv):
        return None
    if len(argv) == 6 and argv[:5] == ['curl', *_FLAGS]:
        url = argv[5]
    elif (len(argv) == 9 and argv[:3] == ['curl', '--disable', '--config']
          and argv[4:8] == _FLAGS):
        path = argv[3]
        if (not re.fullmatch(r'/[A-Za-z0-9_./-]+', path)
                or str(PurePosixPath(path)) != path or '..' in PurePosixPath(path).parts):
            return None
        url = argv[8]
    else:
        return None
    if not url.startswith(_PREFIX) or not url.endswith(_SUFFIX):
        return None
    target = url[len(_PREFIX):-len(_SUFFIX)]
    try:
        return target if _name(target) == target else None
    except (TypeError, ValueError):
        return None
