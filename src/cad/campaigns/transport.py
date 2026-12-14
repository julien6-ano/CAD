"""Bounded HTTP transport for index sources."""
import urllib.error
import urllib.request

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def transport(request):
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=25) as response:
            payload = response.read(10_000_001)
            if len(payload) > 10_000_000:
                raise ValueError("Response page exceeds size limit")
            return response.status, payload
    except urllib.error.HTTPError as error:
        return error.code, error.read(100_000)

