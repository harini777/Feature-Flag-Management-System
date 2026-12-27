"""Measure end-to-end latency for the flag evaluation endpoint."""

import argparse
import math
import os
from time import perf_counter_ns

import httpx2 as httpx
from dotenv import load_dotenv


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000", help="Base API URL")
    parser.add_argument("--environment", required=True)
    parser.add_argument("--flag", required=True)
    parser.add_argument("--samples", type=int, default=200)
    parser.add_argument("--warmup", type=int, default=20)
    args = parser.parse_args()
    if args.samples < 1 or args.warmup < 0:
        parser.error("--samples must be positive and --warmup cannot be negative")

    load_dotenv()
    api_key = os.environ.get("EVALUATION_API_KEY")
    if not api_key:
        parser.error("Set EVALUATION_API_KEY in the backend .env or shell environment")

    endpoint = f"{args.url.rstrip('/')}/evaluate"
    timings = []
    try:
        with httpx.Client(headers={"X-API-Key": api_key}, timeout=10.0) as client:
            for index in range(args.warmup + args.samples):
                payload = {
                    "environment_name": args.environment,
                    "flag_key": args.flag,
                    "user_context": {"user_id": f"benchmark-{index}"},
                }
                start = perf_counter_ns()
                response = client.post(endpoint, json=payload)
                elapsed = perf_counter_ns() - start
                response.raise_for_status()
                if response.json().get("success") is not True:
                    parser.exit(1, "Evaluation failed. Check the environment and flag key.\n")
                if index >= args.warmup:
                    timings.append(elapsed)
    except httpx.HTTPStatusError as error:
        parser.exit(1, f"Evaluation returned HTTP {error.response.status_code}.\n")
    except (httpx.RequestError, ValueError):
        parser.exit(1, "Could not complete evaluation requests. Check the API URL and server.\n")

    timings.sort()
    print(f"{args.samples} timed evaluations after {args.warmup} warm-up requests")
    for percentile in (50, 95):
        index = math.ceil(percentile * len(timings) / 100) - 1
        print(f"p{percentile}: {timings[index] / 1_000_000:.3f} ms")


if __name__ == "__main__":
    main()
