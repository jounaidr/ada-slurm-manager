import logging
import time
import jwt

from slurm_rest_api_client.client import AuthenticatedClient
from slurm_rest_api_client.api.slurm import slurmctld_submit_job, slurmctld_get_jobs
from slurm_rest_api_client.types import UNSET
from slurm_rest_api_client.models.v0037_job_properties import (
    V0037JobProperties as JobProperties,
)
from slurm_rest_api_client.models.v0037_job_response_properties import (
    V0037JobResponseProperties as JobResponseProperties,
)
from slurm_rest_api_client.models.v0037_job_submission import (
    V0037JobSubmission as JobSubmission,
)
from slurm_rest_api_client.models.v0037_job_properties_environment import (
    V0037JobPropertiesEnvironment as JobEnvironment,
)

from src.constants import SLURM_API_URL, SLURM_API_VERIFY_SSL

logger = logging.getLogger(__name__)


def _client(slurm_token: str) -> AuthenticatedClient:
    # Slurm token is per user and short lived, so a new client is created per request
    return AuthenticatedClient(
        base_url=str(SLURM_API_URL),
        token=slurm_token,
        verify_ssl=SLURM_API_VERIFY_SSL,
    )


def _check_token_expiry(token: str) -> None:
    payload = jwt.decode(token, options={"verify_signature": False})

    if time.time() > payload.get("exp", float("inf")):
        raise ValueError("Slurm JWT token has expired")


async def submit_job(
    script: str,
    token: str,
    job_name: str,
    partition: str,
    time_limit_minutes: int,
    memory_per_node_mb: int,
    num_nodes: int,
    tasks: int,
    cpus_per_task: int,
    environment: dict[str, str],
    gpus_per_node: str | None = None,
) -> int:
    _check_token_expiry(token)

    env = JobEnvironment.from_dict(environment)
    job_properties = JobProperties(
        environment=env,
        name=job_name,
        partition=partition,
        time_limit=time_limit_minutes,
        memory_per_node=memory_per_node_mb,
        nodes=[
            num_nodes,
            num_nodes,
        ],  # [min, max] pass equal values to request an exact count
        tasks=tasks,
        cpus_per_task=cpus_per_task,
        # The generated client uses UNSET rather than None to omit optional fields
        gpus_per_node=gpus_per_node if gpus_per_node is not None else UNSET,
    )

    body = JobSubmission(script=script, job=job_properties)

    async with _client(token) as client:
        response = await slurmctld_submit_job.asyncio_detailed(client=client, body=body)

    if response.status_code != 200:
        raise RuntimeError(
            f"slurmrestd returned {response.status_code}: {response.content.decode()}"
        )
    if response.parsed is None:
        raise RuntimeError("slurmrestd returned 200 but response could not be parsed")
    if response.parsed.errors:
        messages = [str(e.error) for e in response.parsed.errors]
        raise RuntimeError(f"Slurm job submission failed: [{', '.join(messages)}]")
    if not isinstance(response.parsed.job_id, int):
        raise RuntimeError("Job submitted but no job_id in response")

    logger.info("Job submitted: slurm_job_id=%s", response.parsed.job_id)
    return response.parsed.job_id


async def get_jobs(token: str) -> list[JobResponseProperties]:
    _check_token_expiry(token)
    
    async with _client(token) as client:
        response = await slurmctld_get_jobs.asyncio(client=client)

    if response is None:
        raise RuntimeError("No response from slurmrestd on get_jobs")
    if response.errors:
        messages = [str(e.error) for e in response.errors]
        raise RuntimeError(
            f"Failed to get jobs from slurmrestd: [{', '.join(messages)}]"
        )

    return response.jobs
