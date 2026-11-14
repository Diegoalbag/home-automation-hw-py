# Minimal HTTP/1.0 client over asyncio streams with a hard timeout.
# Shared by the ESP32 (MicroPython) and CPython tests. No f-strings on purpose.
try:
    import json
except ImportError:
    import ujson as json
import asyncio


async def _exchange(host, port, req, max_resp):
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(req)
        await writer.drain()
        buf = b""
        while True:
            chunk = await reader.read(512)
            if not chunk:
                break
            buf += chunk
            if len(buf) > max_resp:
                raise ValueError("response too large")
        return buf
    finally:
        writer.close()
        # On MicroPython only wait_closed() really closes the socket.
        await writer.wait_closed()


def _parse(buf):
    i = buf.find(b"\r\n\r\n")
    if i < 0:
        raise ValueError("bad response")
    status = int(buf[9:12])
    body = buf[i + 4:]
    obj = None
    if body:
        try:
            obj = json.loads(body)
        except ValueError:
            obj = None
    return status, obj


async def request(host, port, method, path, obj=None, headers=None, timeout_s=3, max_resp=4096):
    body = b""
    if obj is not None:
        body = json.dumps(obj).encode()
    lines = ["%s %s HTTP/1.0" % (method, path), "Host: %s:%d" % (host, port)]
    if obj is not None:
        lines.append("Content-Type: application/json")
        lines.append("Content-Length: %d" % len(body))
    if headers:
        for k in headers:
            lines.append("%s: %s" % (k, headers[k]))
    lines.append("Connection: close")
    req = ("\r\n".join(lines) + "\r\n\r\n").encode() + body
    buf = await asyncio.wait_for(_exchange(host, port, req, max_resp), timeout_s)
    return _parse(buf)
