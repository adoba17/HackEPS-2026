"""Client ASGI mínim per a tests: sense httpx ni esdeveniments pytest-asyncio."""

from __future__ import annotations

import asyncio
from urllib.parse import urlencode


class Response:
    """Resposta ASGI: estat, capçaleres, cos i cookies."""

    def __init__(self, status: int, headers: list[tuple[bytes, bytes]], body: bytes):
        self.status = status
        self.headers = [(k.decode(), v.decode()) for k, v in headers]
        self.body = body.decode(errors="replace")

    def header(self, name: str) -> str | None:
        return next((v for k, v in self.headers if k.lower() == name.lower()), None)

    @property
    def cookies(self) -> dict[str, str]:
        result = {}
        for value in (v for k, v in self.headers if k.lower() == "set-cookie"):
            name, _, rest = value.partition("=")
            result[name] = rest.split(";", 1)[0]
        return result


class ASGIClient:
    """Fa crides ASGI directes amb asyncio.run."""

    def __init__(self, application):
        self.application = application

    def request(
        self,
        method: str,
        path: str,
        form: dict | None = None,
        cookies: dict[str, str] | None = None,
        query: str = "",
    ) -> Response:
        return asyncio.run(self._request(method, path, form, cookies, query))

    def get(self, path: str, cookies: dict | None = None, query: str = "") -> Response:
        return self.request("GET", path, cookies=cookies, query=query)

    def post(
        self,
        path: str,
        form: dict | None = None,
        cookies: dict[str, str] | None = None,
        query: str = "",
    ) -> Response:
        return self.request("POST", path, form=form, cookies=cookies, query=query)

    async def _request(
        self,
        method: str,
        path: str,
        form: dict | None,
        cookies: dict | None,
        query: str,
    ) -> Response:
        # doseq=True: camps repetits com alumno_ids (SPEC §5.7).
        body = urlencode(form, doseq=True).encode() if form is not None else b""
        headers = [(b"host", b"testserver"), (b"content-length", str(len(body)).encode())]
        if form is not None:
            headers.append((b"content-type", b"application/x-www-form-urlencoded"))
        if cookies:
            headers.append(
                (b"cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()).encode())
            )

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": query.encode(),
            "root_path": "",
            "headers": headers,
            "client": ("test", 1234),
            "server": ("testserver", 80),
        }
        sent: list[dict] = []
        body_sent = False

        async def receive() -> dict:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message: dict) -> None:
            sent.append(message)

        await self.application(scope, receive, send)
        start = next(m for m in sent if m["type"] == "http.response.start")
        payload = b"".join(
            m.get("body", b"") for m in sent if m["type"] == "http.response.body"
        )
        return Response(start["status"], start["headers"], payload)
