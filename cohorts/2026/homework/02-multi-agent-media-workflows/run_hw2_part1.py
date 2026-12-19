import asyncio
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Literal

import boto3
import certifi
import dotenv
import grpc
import nebius_serverless as ns
from nebius.sdk import SDK
from pydantic_ai import Agent, ModelRetry

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
dotenv.load_dotenv(CODE / ".env", override=True)

from agent_utils import NamedCallback, lesson_model
from gen import ImageGenerator

with open(certifi.where(), "rb") as f:
    root_certs = f.read()

sdk = SDK(
    service_account_id=os.environ["NEBIUS_SA_ID"],
    service_account_public_key_id=os.environ["NEBIUS_PUBLIC_KEY_ID"],
    service_account_private_key_file_name=str(CODE.parent / ".nebius-sa-private.pem"),
    parent_id=os.environ["NEBIUS_PROJECT_ID"],
    user_agent_prefix="hw2-mediagen/1.0",
    tls_credentials=grpc.ssl_channel_credentials(root_certificates=root_certs),
)
ns.configure(sdk=sdk, project=os.environ["NEBIUS_PROJECT_ID"], region=os.environ.get("NEBIUS_REGION", "eu-north1"))

s3_client = boto3.client(
    "s3",
    endpoint_url=os.environ["S3_ENDPOINT_URL"],
    aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
)

IDEA = (
    "Leo's birthday card. Leo, 9, wished for a red bicycle. Show the bicycle with a big bow "
    "on its handlebars, on a green lawn on a sunny morning, with balloons tied to a fence "
    "behind it, in a whimsical children's-book style. "
    "No people, no faces, no text, no logos."
)
KEYFRAME_SIZE = (832, 480)
SANA_MODEL = "Efficient-Large-Model/Sana_1600M_1024px_diffusers"
WORKER_IMAGE = "docker.io/mnrozhkov/santa-worker:v0.1.0"
BUCKET = os.environ["BUCKET"]
FINAL = {"COMPLETED", "FAILED", "ERROR", "CANCELLED"}

model = lesson_model()


async def run_section1_endpoint():
    print("\n================ SECTION 1: ENDPOINT (Q1) ================", flush=True)
    endpoints = {}
    running_since = {}
    images = []

    def start_endpoint(model_name: Literal["sana"]) -> str:
        """
        Start a GPU endpoint for the model and wait until it's ready.
        sana generates images. It takes several minutes. A running endpoint is reused.
        """
        endpoint = endpoints.get(model_name)
        if endpoint is None:
            name = f"agent-sana-{datetime.now():%Y%m%d-%H%M%S}"
            endpoint = ns.Endpoint(
                name=name,
                image="cr.eu-north1.nebius.cloud/e00gw2b7v3pxetvpy7/sana-serve:d315ae1",
                port=8000,
                gpu="h100",
                pricing="spot",
                disk="500Gi",
                shm="16Gi",
            ).create()
            endpoints[model_name] = endpoint
            running_since[model_name] = time.monotonic()
            print(f"Created {name}: {endpoint.id}", flush=True)
        elif model_name not in running_since:
            endpoint.start()
            running_since[model_name] = time.monotonic()

        endpoint.wait("30m", probe="/v1/models")
        if endpoint.status != "RUNNING":
            raise RuntimeError(f"The {model_name} endpoint is {endpoint.status}: check its logs")
        return f"The {model_name} endpoint is ready"

    def stop_endpoint(model_name: Literal["sana"]) -> str:
        """
        Stop the GPU endpoint for the model. Call it as soon as you don't need that model.
        start_endpoint starts it again.
        """
        if model_name not in running_since:
            return f"The {model_name} endpoint isn't running"
        endpoints[model_name].stop()
        endpoints[model_name].wait("10m", until="stopped")
        running_since.pop(model_name, None)
        return f"The {model_name} endpoint is stopped"

    def stop_endpoints() -> None:
        for m in list(running_since):
            try:
                stop_endpoint(m)
            except Exception as e:
                print(f"Warning stopping {m}: {e}", flush=True)

    def delete_endpoints() -> None:
        for m in list(endpoints):
            try:
                endpoints.pop(m).delete()
                print(f"Deleted endpoint {m}", flush=True)
            except Exception as e:
                print(f"Warning deleting {m}: {e}", flush=True)

    def running_endpoint(model_name: str) -> ns.Endpoint:
        if model_name not in running_since:
            raise ModelRetry(f"The {model_name} endpoint isn't running. Call start_endpoint('{model_name}') first.")
        return endpoints[model_name]

    def generate_image(prompt: str) -> str:
        """Generate an image with the sana endpoint, save it and return the path."""
        ep = running_endpoint("sana")
        generator = ImageGenerator(ep.url, SANA_MODEL, token=ep.token, size="832x480")
        path = generator.generate_image_tool(prompt)
        images.append((path, prompt))
        return path

    # Match exact parameter name 'model' expected by tool docstring/schema
    def start_ep(model: Literal["sana"]) -> str:
        """
        Start a GPU endpoint for the model and wait until it's ready.
        sana generates images. It takes several minutes. A running endpoint is reused.
        """
        return start_endpoint(model)

    def stop_ep(model: Literal["sana"]) -> str:
        """
        Stop the GPU endpoint for the model. Call it as soon as you don't need that model.
        start_endpoint starts it again.
        """
        return stop_endpoint(model)

    start_ep.__name__ = "start_endpoint"
    stop_ep.__name__ = "stop_endpoint"

    media_instructions = """
You make the keyframe for an animated Christmas card, based on the idea the user gives you.

You run the image model on a GPU endpoint. It costs money while it runs.
Start the sana endpoint, generate the image and stop the endpoint
as soon as you have it.

Answer with the path of the keyframe.
""".strip()

    media_agent = Agent(
        name="media_agent",
        model=model,
        tools=[start_ep, stop_ep, generate_image],
        instructions=media_instructions,
    )

    class CountingCallback(NamedCallback):
        def __init__(self, agent):
            super().__init__(agent)
            self.calls = []

        async def print_function_calls(self, ctx, event):
            from pydantic_ai.messages import FunctionToolCallEvent
            if hasattr(event, "__aiter__"):
                async for sub in event:
                    await self.print_function_calls(ctx, sub)
                return
            if isinstance(event, FunctionToolCallEvent):
                self.calls.append(event.part.tool_name)
                print(f"TOOL CALL ({self.agent_name}): {event.part.tool_name}({event.part.args})", flush=True)

    cb = CountingCallback(media_agent)
    try:
        result = await media_agent.run(IDEA, event_stream_handler=cb)
        print("Section 1 Agent output:", result.output, flush=True)
    finally:
        stop_endpoints()
        delete_endpoints()

    print(f"Q1 RESULT -> tool call count: {len(cb.calls)} ({cb.calls})", flush=True)
    print("Section 1 images:", images, flush=True)
    return len(cb.calls), cb.calls


async def run_section2_job():
    print("\n================ SECTION 2: JOB (Q2 & Q3) ================", flush=True)
    MAX_OPTIONS = 4
    jobs = []
    options = []
    timing = {"seconds": 0.0, "paths": []}

    def preempted(job) -> bool:
        details = job.record["status"].get("state_details") or {}
        return job.status == "ERROR" and details.get("code") == "Preempted"

    def generate_keyframe_options(prompts: list[str]) -> list[str]:
        """
        Generate one image per prompt with sana, all in one GPU Job, and return their paths.
        Send 2 to 4 different prompts for the same idea.
        The Job starts a GPU, loads the model once, makes the images and stops by itself.
        It takes several minutes.
        """
        if not 1 <= len(prompts) <= MAX_OPTIONS:
            raise ModelRetry(f"Send between 1 and {MAX_OPTIONS} prompts.")

        name = f"images-{datetime.now():%Y%m%d-%H%M%S}"
        local = CODE / "out" / "jobs" / name
        local.mkdir(parents=True, exist_ok=True)
        request = local / "request.json"
        width, height = KEYFRAME_SIZE
        request.write_text(
            json.dumps(
                {
                    "kind": "images",
                    "prompts": prompts,
                    "width": width,
                    "height": height,
                    "out": f"/data/jobs/{name}",
                }
            ),
            encoding="utf-8",
        )

        started = time.monotonic()
        for attempt in (1, 2):
            job = ns.Job(
                name=f"{name}-{attempt}",
                image=WORKER_IMAGE,
                command=["python", "/job/job_gen.py", "/job/request.json"],
                gpu="h100",
                pricing="spot",
                timeout="1h",
                disk="500Gi",
                volumes=[f"s3://{BUCKET}:/data"],
                inject_files=[
                    f"{CODE / 'job_gen.py'}:/job/job_gen.py",
                    f"{request.resolve()}:/job/request.json",
                ],
            ).create()
            jobs.append(job)
            print(f"Created Job {job.name}: {job.id}", flush=True)
            job.wait()
            if not preempted(job):
                break
            print(f"Job {job.id} was preempted: creating it once more", flush=True)
        seconds = time.monotonic() - started
        if job.status != "COMPLETED":
            raise RuntimeError(f"Job {job.id} ended {job.status}")

        files = [f"image-{i}.png" for i in range(len(prompts))]
        for f in [*files, "metrics.json"]:
            s3_client.download_file(BUCKET, f"jobs/{name}/{f}", str(local / f))
        metrics = json.loads((local / "metrics.json").read_text(encoding="utf-8"))
        paths = [str(local / f) for f in files]
        options.extend(zip(paths, prompts, strict=True))
        timing["seconds"] = seconds
        timing["paths"] = paths
        timing["metrics"] = metrics
        return paths

    job_instructions = """
Write 6 different prompts for the idea and generate them with one call to
generate_keyframe_options. The call runs a GPU Job that takes several minutes
and costs money: call it only once.

Answer with the paths it returned.
""".strip()

    job_agent = Agent(
        name="job_agent",
        model=model,
        tools=[generate_keyframe_options],
        output_type=list[str],
        instructions=job_instructions,
    )

    def cancel_job(job) -> bool:
        job.get(quiet=True)
        if job.status in FINAL:
            return False
        job.cancel()
        return True

    try:
        result = await job_agent.run(IDEA, event_stream_handler=NamedCallback(job_agent))
        print("Section 2 Agent output:", result.output, flush=True)
    finally:
        for job in jobs:
            try:
                cancel_job(job)
            except Exception as e:
                print(f"Warning cancelling {job.id}: {e}", flush=True)

    seconds = timing["seconds"]
    paths = timing["paths"]
    job_cost = seconds / 3600 * 2.07
    cost_per_image = job_cost / len(paths) if paths else 0.0
    print(f"Q2 RESULT -> len(options): {len(options)}", flush=True)
    print(f"Q3 RESULT -> seconds: {seconds:.2f}s, job_cost: ${job_cost:.4f}, cost_per_image: ${cost_per_image:.4f}", flush=True)
    return len(options), seconds, cost_per_image


async def main():
    q1_count, q1_calls = await run_section1_endpoint()
    q2_len, seconds, cost_per_img = await run_section2_job()
    summary = {
        "q1_tool_calls": q1_count,
        "q1_calls_list": q1_calls,
        "q2_len_options": q2_len,
        "q3_seconds": round(seconds, 2),
        "q3_cost_per_image_usd": round(cost_per_img, 4),
    }
    (CODE / "part1_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\nFINAL PART 1 SUMMARY:", json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
