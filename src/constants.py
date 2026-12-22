from src.config import load_config
from pathlib import Path

config = load_config()

# ada-slurm-manager API
WORKERS = config.asm_api_workers
VERSION = config.asm_api_version
PORT = config.asm_api_port

# slurm REST client
SLURM_API_URL = config.slurm_api_url
SLURM_API_VERIFY_SSL = config.slurm_api_verify_ssl

# WebDAV server
WEBDAV_HOST = config.webdav_host
WEBDAV_PORT = config.webdav_port
WEBDAV_URL = config.webdav_url
WEBDAV_LOG = config.webdav_log
SCRATCH_DIR = Path("/scratch")
CEPH_HOME_FILE = ".ceph_home"
MONITOR_SYNC_INTERVAL = config.monitor_sync_interval_seconds