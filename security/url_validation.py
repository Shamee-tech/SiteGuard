
import ipaddress
import socket
from urllib.parse import urlsplit

from security.settings import ALLOW_LOCAL_TARGETS


class UnsafeURL(ValueError):
    """Raised when a URL points to an unsafe destination."""


def validate_url(url: str) -> str:
    """
    Validate URL syntax and destination.

    Development:
        Allows loopback targets for local test websites.

    Production:
        Allows only public, globally routable IP addresses.
    """
    if not isinstance(url, str) or not url.strip():
        raise UnsafeURL("A website URL is required.")

    url = url.strip()

    if len(url) > 2048:
        raise UnsafeURL("The URL is too long.")

    if any(ord(char) < 32 or ord(char) == 127 for char in url):
        raise UnsafeURL("The URL contains invalid control characters.")

    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise UnsafeURL("The URL is malformed.")

    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeURL("Only HTTP and HTTPS URLs are allowed.")

    if not parsed.hostname:
        raise UnsafeURL("The URL must include a hostname.")

    if parsed.username is not None or parsed.password is not None:
        raise UnsafeURL("URLs containing credentials are not allowed.")

    host = parsed.hostname.rstrip(".").lower()

    if host in {"localhost", "localhost.localdomain"}:
        if ALLOW_LOCAL_TARGETS:
            return url
        raise UnsafeURL("Localhost destinations are not allowed.")

    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if literal_ip.is_loopback and ALLOW_LOCAL_TARGETS:
            return url

        if not literal_ip.is_global:
            raise UnsafeURL("Private or reserved IP addresses are not allowed.")

        return url

    # Resolve DNS and reject any non-public address.
    try:
        addresses = socket.getaddrinfo(
            host,
            port or (443 if parsed.scheme.lower() == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror:
        raise UnsafeURL("The hostname could not be resolved.")

    if not addresses:
        raise UnsafeURL("The hostname has no valid IP addresses.")

    for address in addresses:
        resolved_ip = ipaddress.ip_address(address[4][0])

        if not resolved_ip.is_global:
            raise UnsafeURL(
                "The hostname resolves to a private or reserved address."
            )

    return url
