"""DNS validation for acquisition commands."""
import ipaddress
import re

_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")



def _name(value: str, *, pattern: bool = False) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("invalid DNS name")
    name = value[:-1] if value.endswith(".") else value
    wildcard = pattern and name.startswith("*.")
    body = name[2:] if wildcard else name
    try:
        # Only accept ASCII or already-encoded ASCII labels. Python's IDNA
        # codec can conflate distinct Unicode spellings, so preserve them raw.
        labels = [part.encode("ascii").decode("ascii").lower() for part in body.split(".")]
    except (UnicodeError, ValueError) as exc:
        raise ValueError("invalid DNS name") from exc
    if any(not _LABEL.fullmatch(label) for label in labels):
        raise ValueError("invalid DNS name")
    canonical = ".".join(labels)
    if len(canonical) > 253:
        raise ValueError("invalid DNS name")
    return "*." + canonical if wildcard else canonical


def _root(value):
    if not isinstance(value, str) or _name(value) != value or '.' not in value or '*' in value:
        raise ValueError('root must be a canonical DNS name with at least two labels')
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return value
    raise ValueError('root must be a DNS name, not an IP address')

