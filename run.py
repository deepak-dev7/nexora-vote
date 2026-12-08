import argparse
import logging
import os
import socket
import webbrowser
from contextlib import contextmanager
from urllib.request import urlopen

from dotenv import load_dotenv
from flask_migrate import upgrade
from waitress import create_server

from app import create_app
from app.config import ROOT, data_directory
from app.models import db
from app.services.biometrics import engine, prune_expired


@contextmanager
def instance_lock(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "launcher.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True


def prepare(app):
    with app.app_context():
        with db.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        upgrade(directory=str(ROOT / "migrations"))
        prune_expired()


def local_server(app, port):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        # Windows SO_REUSEADDR can allow two processes to bind the same address.
        option = socket.SO_EXCLUSIVEADDRUSE if os.name == "nt" else socket.SO_REUSEADDR
        listener.setsockopt(socket.SOL_SOCKET, option, 1)
        try:
            listener.bind(("127.0.0.1", port))
        except OSError:
            if not port:
                raise
            listener.bind(("127.0.0.1", 0))
        return create_server(app, sockets=[listener], threads=6, expose_tracebacks=False)
    except BaseException:
        listener.close()
        raise


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Launch NEXORA Vote on this computer.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--check", action="store_true", help="Migrate storage and load both vision models, then exit.")
    options = parser.parse_args()
    if not 0 <= options.port <= 65535:
        parser.error("port must be between 0 and 65535")
    if os.getenv("NEXORA_REQUIRE_HTTPS") == "1":
        parser.error("For HTTPS deployment, launch the app factory behind an HTTPS reverse proxy.")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    folder = data_directory()
    port_file = folder / "launcher.port"
    with instance_lock(folder) as acquired:
        if not acquired:
            if options.check:
                parser.exit(1, "NEXORA Vote is already running for this data directory.\n")
            try:
                address = f"http://127.0.0.1:{int(port_file.read_text())}"
                with urlopen(f"{address}/health", timeout=2) as response:
                    if b"NEXORA Vote" not in response.read(256):
                        raise ValueError
                if not options.no_browser:
                    webbrowser.open(address)
                print(f"NEXORA Vote is already running at {address}", flush=True)
            except (OSError, ValueError):
                parser.exit(1, "NEXORA Vote is already starting. Try again shortly.\n")
            return
        app = create_app()
        prepare(app)
        if options.check:
            with app.app_context():
                ready = engine().ready()
            print(f"Database ready at {folder / 'nexora.sqlite3'}. YuNet and SFace: {'ready' if ready else 'unavailable'}.")
            raise SystemExit(0 if ready else 1)
        server = local_server(app, options.port)
        port_file.write_text(str(server.effective_port), encoding="ascii")
        address = f"http://127.0.0.1:{server.effective_port}"
        print(f"NEXORA Vote is running at {address}. Press Ctrl+C to stop.", flush=True)
        if not options.no_browser:
            webbrowser.open(address)
        try:
            server.run()
        finally:
            server.close()
            port_file.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
