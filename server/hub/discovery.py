"""UDP LAN auto-discovery responder & beacon for zero-friction direct connection."""
from __future__ import annotations

import asyncio
import json
import logging
import socket
from typing import Callable

log = logging.getLogger("hub.discovery")

PROBE_MAGIC = b"VAH_DISCOVER"


class _DiscoveryProtocol(asyncio.DatagramProtocol):
    def __init__(self, payload_fn: Callable[[], bytes]) -> None:
        self.payload_fn = payload_fn
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if not self.transport:
            return
        if data.strip().startswith(PROBE_MAGIC):
            try:
                self.transport.sendto(self.payload_fn(), addr)
            except OSError as e:
                log.debug("discovery reply failed to %s: %s", addr, e)


class DiscoveryService:
    """Replies to UDP broadcast probes and periodically announces laptop IP on LAN."""

    def __init__(self, *, discovery_port: int, http_port: int, host: str, ip_fn: Callable[[], list[str]]) -> None:
        self.discovery_port = discovery_port
        self.http_port = http_port
        self.host = host
        self.ip_fn = ip_fn
        self._transport: asyncio.DatagramTransport | None = None
        self._task: asyncio.Task | None = None

    def payload(self) -> bytes:
        ips = self.ip_fn()
        msg = {
            "vah": 1,
            "host": self.host,
            "ip": ips[0] if ips else "127.0.0.1",
            "ips": ips,
            "port": self.http_port,
        }
        return json.dumps(msg, ensure_ascii=False).encode("utf-8")

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        except OSError:
            pass
        try:
            sock.bind(("0.0.0.0", self.discovery_port))
        except OSError as e:
            log.warning("UDP discovery port %d unavailable: %s", self.discovery_port, e)
            sock.close()
            return
        transport, _ = await loop.create_datagram_endpoint(
            lambda: _DiscoveryProtocol(self.payload), sock=sock
        )
        self._transport = transport  # type: ignore[assignment]
        self._task = asyncio.create_task(self._beacon_loop())
        log.info("UDP auto-discovery listening on port %d", self.discovery_port)

    async def _beacon_loop(self) -> None:
        while True:
            await asyncio.sleep(3.0)
            if self._transport:
                try:
                    self._transport.sendto(self.payload(), ("255.255.255.255", self.discovery_port))
                except OSError:
                    pass

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._transport:
            self._transport.close()
            self._transport = None
