"""Background loop syncs scratch → Ceph for active jobs, cleans up on .done"""

import asyncio
import logging

from src.constants import SCRATCH_DIR, MONITOR_SYNC_INTERVAL
from src.services import ceph_sync
from src.webdav import scratch

logger = logging.getLogger(__name__)

_DONE_FILE = ".done"


async def _monitor_loop() -> None:
    # concurrent workers each run their own loop, currently only safe with WORKERS=1
    while True:
        await asyncio.sleep(MONITOR_SYNC_INTERVAL)
        for job_dir in list(SCRATCH_DIR.iterdir()):
            if not job_dir.is_dir():
                continue
            try:
                job_id = int(job_dir.name)
            except ValueError:
                continue
            try:
                await ceph_sync.sync_output(job_id)
                if (job_dir / _DONE_FILE).exists():
                    scratch.delete(job_id)
            except Exception:
                logger.exception("Monitor error for slurm_job_id=%s", job_id)


def start() -> None:
    asyncio.create_task(_monitor_loop())
