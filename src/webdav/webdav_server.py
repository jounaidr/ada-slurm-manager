"""WebDAV server for receiving job output from the slurm cluster."""

import logging
import threading

from logging.handlers import RotatingFileHandler

from waitress import create_server

from wsgidav.dc.base_dc import BaseDomainController
from wsgidav.fs_dav_provider import FilesystemProvider
from wsgidav.wsgidav_app import WsgiDAVApp

from src.constants import SCRATCH_DIR, WEBDAV_HOST, WEBDAV_PORT, WEBDAV_LOG

logger = logging.getLogger(__name__)

_credentials: dict[str, str] = {}


def register(job_id: str, token: str) -> None:
    _credentials[job_id] = token


def deregister(job_id: str) -> None:
    _credentials.pop(job_id, None)


class _DomainController(BaseDomainController):
    def get_domain_realm(self, path_info, environ):
        return "ada-slurm-manager"

    def require_authentication(self, realm, environ):
        return True

    def basic_auth_user(self, realm, job_id, token, environ):
        expected = _credentials.get(job_id)
        if token != expected:
            return False
        # Only allow write to the jobs own dir
        path_info = environ.get("PATH_INFO", "") + "/"
        if not (path_info).startswith(f"/{job_id}/"):
            return False

        return job_id

    def supports_http_digest_auth(self):
        return False


class _MkcolHandler:
    # rclone rolls back uploads on MKCOL 405 (directory exists).
    # Return 200 so rclone can proceed with PUT
    def __init__(self, app):
        self._app = app

    def __call__(self, environ, start_response):
        if environ["REQUEST_METHOD"] == "MKCOL":
            path = SCRATCH_DIR / environ.get("PATH_INFO", "").lstrip("/")
            # Only intercept MKOL if scratch subdir exists
            if path.exists():
                start_response("200 OK", [("Content-Length", "0")])
                return [b""]
        return self._app(environ, start_response)


class _AccessLogger:
    def __init__(self, app):
        self._app = app
        self._log = logging.getLogger("webdav.access")

    def __call__(self, environ, start_response):
        def _start(status, headers, exc_info=None):
            self._log.info("%s %s %s", environ["REQUEST_METHOD"], environ["PATH_INFO"], status)
            return start_response(status, headers, exc_info)
        return self._app(environ, _start)


def start() -> None:
    handler = RotatingFileHandler(WEBDAV_LOG, maxBytes=10_000_000, backupCount=5)
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    _log = logging.getLogger("webdav.access")
    _log.addHandler(handler)
    _log.setLevel(logging.INFO)
    _log.propagate = False

    # Initialise base scratch dir
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)

    app = WsgiDAVApp(
        {
            "provider_mapping": {"/": FilesystemProvider(str(SCRATCH_DIR))},
            "http_authenticator": {
                "domain_controller": _DomainController,
                "accept_basic": True,
                "accept_digest": False,
                "default_to_digest": False,
            },
            "verbose": 0,
            "logging": {"enable_loggers": []},
        }
    )
    app = _MkcolHandler(app)
    app = _AccessLogger(app)

    server = create_server(app, host=WEBDAV_HOST, port=WEBDAV_PORT, threads=10)
    logger.info("WebDAV server started on %s:%s", WEBDAV_HOST, WEBDAV_PORT)
    threading.Thread(target=server.run, daemon=True).start()
