"""Windows-native Nebius CLI shim using nebius.sdk.SDK + certifi + mediagen-sa."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import certifi
import dotenv
import grpc
from nebius.sdk import SDK

CODE_DIR = Path(__file__).resolve().parent
REPO_ROOT = CODE_DIR.parents[1]
dotenv.load_dotenv(REPO_ROOT / "hw2_v2" / ".env", override=True)

PROJECT_ID = os.environ.get("NEBIUS_PROJECT_ID", "project-e00f199cpr00bvzej2mgrt")
REGION = os.environ.get("NEBIUS_REGION", "eu-north1")

_sdk: SDK | None = None


def get_sdk() -> SDK:
    global _sdk
    if _sdk is None:
        with open(certifi.where(), "rb") as f:
            root_certs = f.read()
        _sdk = SDK(
            service_account_id="serviceaccount-e00x3kzj57117b2rca",
            service_account_public_key_id="publickey-e00ab438316edkcadr",
            service_account_private_key_file_name=str(REPO_ROOT / ".nebius-sa-private.pem"),
            parent_id=PROJECT_ID,
            user_agent_prefix="hw3-mediagen/1.0",
            tls_credentials=grpc.ssl_channel_credentials(root_certificates=root_certs),
        )
    return _sdk


def _flag_val(args: tuple[str, ...], flag: str, default: str | None = None) -> str | None:
    if flag in args:
        idx = args.index(flag)
        if idx + 1 < len(args):
            return args[idx + 1]
    return default


def _flag_all(args: tuple[str, ...], flag: str) -> list[str]:
    vals = []
    for i, a in enumerate(args):
        if a == flag and i + 1 < len(args):
            vals.append(args[i + 1])
    return vals


def _job_to_dict(job: Any) -> dict[str, Any]:
    state_name = getattr(job.status.state, "name", str(job.status.state))
    # Normalize enum names like "STATE_RUNNING" or "JobStatus.State.RUNNING" -> "RUNNING"
    if "." in state_name:
        state_name = state_name.split(".")[-1]
    if state_name.startswith("STATE_"):
        state_name = state_name.removeprefix("STATE_")
    d: dict[str, Any] = {
        "metadata": {
            "id": job.metadata.id,
            "name": job.metadata.name,
            "created_at": job.metadata.created_at.isoformat() if job.metadata.created_at else None,
        },
        "status": {
            "state": state_name,
        },
    }
    if getattr(job.status, "finished_at", None):
        d["status"]["finished_at"] = job.status.finished_at.isoformat()
    return d


def cli(*args: str) -> str:
    """Drop-in replacement for batch_jobs.cli() using Nebius Python SDK."""
    if args[:2] == ("profile", "current"):
        return "mediagen-sa"
    if args[:3] == ("config", "get", "parent-id"):
        return PROJECT_ID

    sdk = get_sdk()

    if args[:3] == ("storage", "bucket", "get-by-name"):
        from nebius.api.nebius.storage.v1 import BucketServiceClient, GetBucketByNameRequest

        bucket_name = _flag_val(args, "--name")
        parent_id = _flag_val(args, "--parent-id", PROJECT_ID)
        resp = BucketServiceClient(sdk).get_by_name(
            GetBucketByNameRequest(name=bucket_name, parent_id=parent_id)
        ).wait()
        return json.dumps({
            "metadata": {"id": resp.metadata.id, "name": resp.metadata.name},
            "status": {"region": REGION},
        })

    if args[:3] == ("ai", "job", "get"):
        from nebius.api.nebius.ai.v1 import GetJobRequest, JobServiceClient

        job_id = args[3]
        job = JobServiceClient(sdk).get(GetJobRequest(id=job_id)).wait()
        return json.dumps(_job_to_dict(job))

    if args[:3] == ("ai", "job", "get-by-name"):
        from nebius.api.nebius.ai.v1 import GetJobByNameRequest, JobServiceClient

        name = _flag_val(args, "--name")
        parent_id = _flag_val(args, "--parent-id", PROJECT_ID)
        job = JobServiceClient(sdk).get_by_name(
            GetJobByNameRequest(name=name, parent_id=parent_id)
        ).wait()
        return json.dumps(_job_to_dict(job))

    if args[:3] == ("ai", "job", "cancel"):
        from nebius.api.nebius.ai.v1 import CancelJobRequest, JobServiceClient

        job_id = args[3]
        JobServiceClient(sdk).cancel(CancelJobRequest(id=job_id)).wait()
        return json.dumps({"resource_id": job_id})

    if args[:4] == ("ai", "job", "operation", "list"):
        return json.dumps({"operations": []})

    if args[:3] == ("ai", "job", "create"):
        if "--dry-run" in args:
            return "{}"
        import nebius_serverless as ns

        ns.configure(sdk=sdk, project=PROJECT_ID, region=REGION)
        name = _flag_val(args, "--name")
        image = _flag_val(args, "--image")
        container_cmd = _flag_val(args, "--container-command", "python")
        worker_args = _flag_val(args, "--args", "")
        preset = _flag_val(args, "--preset", "1gpu-16vcpu-200gb")
        disk_size = _flag_val(args, "--disk-size", "100Gi")
        timeout = _flag_val(args, "--timeout", "1h")
        inject_files = _flag_all(args, "--inject-file")
        volumes = _flag_all(args, "--volume")
        # Convert <bucket_id>:/data:rw -> s3://<BUCKET>:/data
        bucket_name = os.environ["BUCKET"]
        norm_vols = [f"s3://{bucket_name}:/data" if ":/data" in v else v for v in volumes]
        cmd_list = [container_cmd, *worker_args.split()]
        job = ns.Job(
            name=name,
            image=image,
            command=cmd_list,
            gpu="h100",
            pricing="spot",
            timeout=timeout,
            disk=disk_size,
            volumes=norm_vols,
            inject_files=inject_files,
        ).create()
        return json.dumps({"resource_id": job.id})

    raise NotImplementedError(f"Shim does not implement nebius {' '.join(args)}")


def install_shim() -> None:
    import batch_jobs
    import spot_resume
    import batch_costs

    batch_jobs.cli = cli
    spot_resume.cli = cli
    batch_costs.cli = cli
