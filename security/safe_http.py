import ipaddress
import socket
from urllib.parse import urlsplit
import ssl

import httpx
import httpcore

from httpcore._backends.sync import SyncBackend
from httpcore._sync.connection_pool import ConnectionPool

from security.settings import ALLOW_LOCAL_TARGETS
from security.url_validation import validate_url, UnsafeURL


MAX_REDIRECTS = 5
REQUEST_TIMEOUT = 5.0


def resolve_validated_ips(url: str) -> list[str]:
    """
    Resolve a hostname and return only validated destination IPs.
    Every returned IP is checked before it can be used for a connection.
    """
    parsed = urlsplit(url)
    host = parsed.hostname

    if not host:
        raise UnsafeURL("The URL must include a hostname.")

    port = parsed.port or (
        443 if parsed.scheme.lower() == "https" else 80
    )

    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if literal_ip.is_global:
            return [str(literal_ip)]

        if literal_ip.is_loopback and ALLOW_LOCAL_TARGETS:
            return [str(literal_ip)]

        raise UnsafeURL("Private or reserved IP addresses are not allowed.")

    try:
        results = socket.getaddrinfo(
            host,
            port,
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror:
        raise UnsafeURL("The hostname could not be resolved.")

    if not results:
        raise UnsafeURL("The hostname has no valid IP addresses.")

    approved_ips = []

    for result in results:
        address = ipaddress.ip_address(result[4][0])

        if address.is_global:
            approved_ips.append(str(address))
        elif address.is_loopback and ALLOW_LOCAL_TARGETS:
            approved_ips.append(str(address))
        else:
            raise UnsafeURL(
                "The hostname resolves to a private or reserved address."
            )

    return list(dict.fromkeys(approved_ips))


class PinnedBackend(SyncBackend):
    """
    Connect to the approved IP instead of resolving the hostname again.
    """

    def __init__(self, hostname: str, port: int, pinned_ip: str):
        self.hostname = hostname.encode("idna").decode("ascii").lower().rstrip(".")
        self.port = port
        self.pinned_ip = pinned_ip

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout=None,
        local_address=None,
        socket_options=None,
    ):
        normalized_host = (
            host.encode("idna").decode("ascii").lower().rstrip(".")
        )

        if normalized_host == self.hostname and port == self.port:
            host = self.pinned_ip

        return super().connect_tcp(
            host=host,
            port=port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )


class PinnedHTTPTransport(httpx.HTTPTransport):
    """
    HTTPX transport using an HTTPCore connection pool
    with a pinned network backend.
    """

    def __init__(self, hostname: str, port: int, pinned_ip: str):
        super().__init__(
            verify=True,
            trust_env=False,
            retries=0,
        )

        # Preserve HTTPX's original TLS verification configuration.
        ssl_context = self._pool._ssl_context

        self._pool.close()

        self._pool = ConnectionPool(
            ssl_context=ssl_context,
            max_connections=1,
            max_keepalive_connections=0,
            network_backend=PinnedBackend(
                hostname,
                port,
                pinned_ip,
            ),
        )


def request_with_pinned_ip(url: str) -> httpx.Response:
    """
    Try approved IP addresses without allowing another DNS lookup
    to choose the actual destination.
    """
    parsed = urlsplit(url)
    hostname = parsed.hostname

    if not hostname:
        raise UnsafeURL("The URL must include a hostname.")

    port = parsed.port or (
        443 if parsed.scheme.lower() == "https" else 80
    )

    approved_ips = resolve_validated_ips(url)
    last_error = None

    for ip in approved_ips:
        transport = PinnedHTTPTransport(
            hostname=hostname,
            port=port,
            pinned_ip=ip,
        )

        try:
            with httpx.Client(
                transport=transport,
                timeout=REQUEST_TIMEOUT,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                return client.get(url)

        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            last_error = exc

    if last_error:
        raise last_error

    raise UnsafeURL("No approved destination IP was available.")


def safe_get(url: str) -> httpx.Response:
    """
    Perform a GET request with URL validation, IP pinning,
    and manually controlled redirects.
    """

    current_url = validate_url(url)

    for redirect_number in range(MAX_REDIRECTS + 1):
        # Validate again immediately before resolving and connecting.
        current_url = validate_url(current_url)

        response = request_with_pinned_ip(current_url)

        if response.status_code not in {301, 302, 303, 307, 308}:
            return response

        location = response.headers.get("location")

        if not location:
            return response

        if redirect_number >= MAX_REDIRECTS:
            response.close()
            raise UnsafeURL("Too many redirects.")

        next_url = str(response.url.join(location))
        response.close()

        # Every redirect must independently pass URL and IP validation.
        next_url = validate_url(next_url)

        if (
            urlsplit(current_url).scheme.lower() == "https"
            and urlsplit(next_url).scheme.lower() == "http"
        ):
            raise UnsafeURL(
                "HTTPS-to-HTTP redirects are not allowed."
            )

        current_url = next_url

    raise UnsafeURL("Redirect limit exceeded.")