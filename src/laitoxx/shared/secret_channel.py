from __future__ import annotations

import secrets
import socket
import subprocess
import sys
import time

_LIMIT = 64 * 1024


def receive_secret(command: list[str], environment: dict[str, str], timeout: float = 180) -> str:
    # I pass the secret over a loopback connection, because standard output can end up in a terminal or a log.
    token = secrets.token_hex(32)
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(0.2)
        with subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
            try:
                process.stdin.write(f"{server.getsockname()[1]} {token}\n".encode())
                process.stdin.close()
                return _accept(server, process, token, time.monotonic() + timeout)
            finally:
                if process.poll() is None:
                    _finish(process)


def _accept(server: socket.socket, process: subprocess.Popen, token: str, deadline: float) -> str:
    while time.monotonic() < deadline:
        # I read the state before waiting, so an answer sent right before the exit is not lost.
        finished = process.poll() is not None
        try:
            connection, _address = server.accept()
        except TimeoutError:
            if finished:
                return ""
            continue
        with connection:
            connection.settimeout(5)
            try:
                received = _read(connection)
            except OSError:
                continue
        key, _separator, secret = received.partition(b"\n")
        # I ignore other local programs that connect to the port without the key.
        if secrets.compare_digest(key, token.encode()):
            return secret.decode("utf-8")
    return ""


def _read(connection: socket.socket) -> bytes:
    data = b""
    while len(data) < _LIMIT and (part := connection.recv(4096)):
        data += part
    return data


def _finish(process: subprocess.Popen) -> None:
    try:
        process.wait(3)
    except subprocess.TimeoutExpired:
        process.kill()


def read_channel() -> tuple[int, str]:
    port, token = sys.stdin.readline().split()
    return int(port), token


def send_secret(channel: tuple[int, str], secret: str) -> None:
    port, token = channel
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(f"{token}\n{secret}".encode())
