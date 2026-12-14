"""One bounded Censys host lookup, not an independent discovery benchmark.

The caller must verify its remote allocation, source terms, target provenance,
and private output location. No acquisition is performed by importing this
module. The result keeps source data private and never returns the token.
"""
from __future__ import annotations

import hashlib
import ipaddress
import os
from pathlib import Path
import urllib.request
from urllib.parse import urlencode
import uuid

from cad.campaigns.guarded_transport import GuardedTransport
from cad.campaigns.ledger import BudgetLedger
from cad.campaigns.transport import transport


def lookup(ip: str, token: str, *, ledger: BudgetLedger, output: Path,
           organization_id: str | None = None, send=transport) -> dict:
    """Reserve one dispatch and a one-credit bound before exactly one call."""
    address = ipaddress.ip_address(ip)
    if address.version != 4 or not address.is_global or str(address) != ip:
        raise ValueError('canonical public IPv4 required')
    if not isinstance(token, str) or len(token) < 16:
        raise ValueError('valid private token required')
    url = 'https://api.platform.censys.io/v3/global/asset/host/' + ip
    if organization_id is not None:
        try:
            canonical = str(uuid.UUID(organization_id))
        except (ValueError, AttributeError, TypeError):
            raise ValueError('canonical organization UUID required') from None
        if organization_id != canonical:
            raise ValueError('canonical organization UUID required')
        url += '?' + urlencode({'organization_id': canonical})
    output = Path(output)
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    request = urllib.request.Request(url,
        headers={'Authorization': 'Bearer ' + token,
                 'Accept': 'application/vnd.censys.api.v3.host.v1+json'})
    guarded = GuardedTransport(ledger, 'requests', send, additional_costs={'credit_bound': 1})
    status, raw = guarded(request)
    result = {'http_status': status, 'dispatches': guarded.dispatches, 'credit_upper_bound': 1,
              'reservation_ids': guarded.dispatch_reservations[0],
              'actual_credits_spent': None, 'scope': 'lookup conditioned on an already observed IP'}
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
