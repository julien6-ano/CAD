"""One private, budgeted Censys certificate search for a declared DNS root.

The caller must verify its remote allocation, authorization, account terms and
private output location. A first page is not an exhaustive inventory.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import urllib.request
from urllib.parse import urlencode
import uuid

from cad.campaigns.guarded_transport import GuardedTransport
from cad.campaigns.validation import _root
from cad.campaigns.ledger import BudgetLedger
from cad.campaigns.transport import transport


def search(root: str, token: str, *, ledger: BudgetLedger, output: Path,
           organization_id: str | None = None, send=transport) -> dict:
    """Reserve one request and a one-credit upper bound before a single page."""
    _root(root)
    if not isinstance(token, str) or len(token) < 16:
        raise ValueError('valid private token required')
    url = 'https://api.platform.censys.io/v3/global/search/query'
    if organization_id is not None:
        if not isinstance(organization_id, str) or str(uuid.UUID(organization_id)) != organization_id.lower():
            raise ValueError('canonical organization UUID required')
        url += '?' + urlencode({'organization_id': organization_id})
    output = Path(output)
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    query = 'cert.names: "' + root + '"'
    body = json.dumps({'query': query, 'page_size': 100}, separators=(',', ':')).encode('ascii')
    request = urllib.request.Request(url,
        data=body, method='POST', headers={'Authorization': 'Bearer ' + token,
                                           'Accept': 'application/json', 'Content-Type': 'application/json'})
    guarded = GuardedTransport(ledger, 'requests', send, additional_costs={'credit_bound': 1})
    status, raw = guarded(request)
    result = {'http_status': status, 'dispatches': guarded.dispatches, 'credit_upper_bound': 1,
              'actual_credits_spent': None, 'scope': 'single page, certificate-name search only'}
    if not isinstance(raw, bytes):
        raise ValueError('invalid response type')
    if token.encode('utf-8') in raw:
        result['status'] = 'credential_echo_refused'
        return result
    fd = os.open(output / 'response.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as out:
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())
    result.update(status='retained_response' if status == 200 else 'http_error',
                  response_sha256=hashlib.sha256(raw).hexdigest(), response_bytes=len(raw))
    return result
