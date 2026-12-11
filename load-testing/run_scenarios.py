"""Automated 6-scenario load-test runner and PostgreSQL integrity verifier.

All checkout and inventory traffic flows strictly through the Node.js API Gateway:
POS Simulator -> Node.js Gateway (:3000) -> Python FastAPI (:8000) -> PostgreSQL 16
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict, dataclass
import csv
from datetime import datetime, timezone
import http.server
import json
import os
from pathlib import Path
import random
import shutil
import socket
import statistics
import subprocess
import sys
import threading
import time
from typing import Any
from uuid import UUID, uuid4

import httpx

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend" / "transaction-engine"))
sys.path.insert(0, str(ROOT_DIR / "load-testing"))

from integrity import IntegrityReport, verify_scenario_integrity  # noqa: E402

TERMINAL_CODES = ["POS-001", "POS-002", "POS-003", "POS-004", "POS-005"]


@dataclass
class RequestRecord:
    scenario: str
    terminal_code: str
    status_code: int
    latency_ms: float
    gateway_latency_ms: float | None
    idempotent_replay: bool
    error_code: str | None
    outcome: str  # success | expected_rejection | system_failure


@dataclass
class ScenarioSummary:
    scenario: str
    label: str
    total_requests: int
    successful_transactions: int
    idempotent_replays: int
    expected_rejections_409: int
    unexpected_4xx: int
    http_5xx: int
    network_errors: int
    failed_requests: int
    elapsed_seconds: float
    requests_per_second: float
    min_ms: float
    avg_ms: float
    median_ms: float
    p90_ms: float
    p95_ms: float
    p99_ms: float
    max_ms: float
    integrity_passed: bool
    integrity_notes: str


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    rank = (len(sorted_vals) - 1) * (pct / 100.0)
    low = int(rank)
    high = min(low + 1, len(sorted_vals) - 1)
    frac = rank - low
    return sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * frac


def _summarize(
    *,
    scenario: str,
    label: str,
    records: list[RequestRecord],
    elapsed_seconds: float,
    integrity: IntegrityReport | None,
    integrity_note_override: str | None = None,
) -> ScenarioSummary:
    latencies = sorted(r.latency_ms for r in records)
    succ = sum(1 for r in records if r.outcome == "success")
    replays = sum(1 for r in records if r.idempotent_replay)
    exp_rej = sum(1 for r in records if r.outcome == "expected_rejection")
    unexp_4xx = sum(
        1 for r in records if r.outcome == "system_failure" and 400 <= r.status_code < 500
    )
    http_5xx = sum(1 for r in records if r.status_code >= 500)
    net_err = sum(1 for r in records if r.status_code == 0)
    failed = sum(1 for r in records if r.outcome == "system_failure")
    total = len(records)

    notes = integrity_note_override or (
        "All PostgreSQL invariants passed"
        if integrity and integrity.passed
        else (
            f"neg={integrity.negative_inventory_count}, dup={integrity.duplicate_order_keys_count}, "
            f"stuck={integrity.stuck_in_progress_keys_count}, totals={integrity.mismatched_order_totals_count}, "
            f"mov_errs={integrity.movement_reconciliation_errors}, stock_errs={integrity.order_vs_stock_errors}"
            if integrity
            else "Not applicable"
        )
    )

    return ScenarioSummary(
        scenario=scenario,
        label=label,
        total_requests=total,
        successful_transactions=succ,
        idempotent_replays=replays,
        expected_rejections_409=exp_rej,
        unexpected_4xx=unexp_4xx,
        http_5xx=http_5xx,
        network_errors=net_err,
        failed_requests=failed,
        elapsed_seconds=round(elapsed_seconds, 3),
        requests_per_second=round(total / elapsed_seconds, 2) if elapsed_seconds > 0 else 0.0,
        min_ms=round(min(latencies), 2) if latencies else 0.0,
        avg_ms=round(statistics.mean(latencies), 2) if latencies else 0.0,
        median_ms=round(statistics.median(latencies), 2) if latencies else 0.0,
        p90_ms=round(_percentile(latencies, 90), 2),
        p95_ms=round(_percentile(latencies, 95), 2),
        p99_ms=round(_percentile(latencies, 99), 2),
        max_ms=round(max(latencies), 2) if latencies else 0.0,
        integrity_passed=integrity.passed if integrity else True,
        integrity_notes=notes,
    )


async def _ensure_terminals(client: httpx.AsyncClient) -> dict[str, UUID]:
    existing_res = await client.get("/api/v1/terminals?limit=100&offset=0")
    existing_res.raise_for_status()
    by_code: dict[str, UUID] = {
        t["terminal_code"]: UUID(t["id"]) for t in existing_res.json()["items"]
    }
    for idx, code in enumerate(TERMINAL_CODES, start=1):
        if code not in by_code:
            res = await client.post(
                "/api/v1/terminals",
                json={"terminal_code": code, "name": f"Simulated Terminal {idx}", "is_active": True},
            )
            if res.status_code == 201:
                by_code[code] = UUID(res.json()["id"])
            elif res.status_code == 409:
                refetch = await client.get("/api/v1/terminals?limit=100&offset=0")
                refetch.raise_for_status()
                for t in refetch.json()["items"]:
                    by_code[t["terminal_code"]] = UUID(t["id"])
            else:
                res.raise_for_status()
    return {code: by_code[code] for code in TERMINAL_CODES}


async def _seed_products(
    client: httpx.AsyncClient,
    *,
    run_prefix: str,
    count: int,
    initial_stock: int,
) -> tuple[list[UUID], dict[UUID, int]]:
    product_ids: list[UUID] = []
    initial_stock_map: dict[UUID, int] = {}

    for i in range(count):
        sku = f"{run_prefix}-SKU-{i+1:02d}"
        price = f"{2.50 + (i % 7) * 1.25:.2f}"
        create_res = await client.post(
            "/api/v1/products",
            json={"sku": sku, "name": f"Load Product {i+1}", "unit_price": price},
        )
        create_res.raise_for_status()
        pid = UUID(create_res.json()["id"])
        product_ids.append(pid)

        if initial_stock > 0:
            adj_res = await client.post(
                "/api/v1/inventory/adjustments",
                json={
                    "product_id": str(pid),
                    "delta_quantity": initial_stock,
                    "reason": f"Load test seed ({run_prefix})",
                    "movement_type": "INITIAL_SEED",
                },
            )
            adj_res.raise_for_status()
        initial_stock_map[pid] = initial_stock

    return product_ids, initial_stock_map


async def _send_order_request(
    client: httpx.AsyncClient,
    *,
    scenario: str,
    terminal_code: str,
    idem_key: str,
    items: list[dict[str, Any]],
    expect_conflict_as_business_rejection: bool = True,
) -> RequestRecord:
    start = time.perf_counter()
    try:
        res = await client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": idem_key},
            json={"terminal_code": terminal_code, "items": items},
        )
        latency_ms = (time.perf_counter() - start) * 1000.0
        gw_header = res.headers.get("x-response-time-ms")
        gw_ms = float(gw_header) if gw_header else None
        replay = res.headers.get("x-idempotent-replay") == "true"

        err_code: str | None = None
        if res.status_code >= 400:
            try:
                err_code = res.json().get("error", {}).get("code")
            except Exception:
                err_code = None

        if res.status_code == 201:
            outcome = "success"
        elif res.status_code == 409 and expect_conflict_as_business_rejection:
            outcome = "expected_rejection"
        else:
            outcome = "system_failure"

        return RequestRecord(
            scenario=scenario,
            terminal_code=terminal_code,
            status_code=res.status_code,
            latency_ms=latency_ms,
            gateway_latency_ms=gw_ms,
            idempotent_replay=replay,
            error_code=err_code,
            outcome=outcome,
        )
    except Exception:
        latency_ms = (time.perf_counter() - start) * 1000.0
        return RequestRecord(
            scenario=scenario,
            terminal_code=terminal_code,
            status_code=0,
            latency_ms=latency_ms,
            gateway_latency_ms=None,
            idempotent_replay=False,
            error_code="CLIENT_EXCEPTION",
            outcome="system_failure",
        )


async def _run_checkout_workload(
    client: httpx.AsyncClient,
    *,
    scenario: str,
    requests_spec: list[tuple[str, str, list[dict[str, Any]]]],
    concurrency: int,
    sync_burst: bool = False,
) -> tuple[list[RequestRecord], float]:
    sem = asyncio.Semaphore(concurrency)
    barrier = asyncio.Barrier(len(requests_spec)) if sync_burst else None

    async def worker(term: str, key: str, items: list[dict[str, Any]]) -> RequestRecord:
        async with sem:
            if barrier is not None:
                await barrier.wait()
            return await _send_order_request(
                client,
                scenario=scenario,
                terminal_code=term,
                idem_key=key,
                items=items,
            )

    t0 = time.perf_counter()
    records = await asyncio.gather(
        *(worker(term, key, items) for term, key, items in requests_spec)
    )
    elapsed = time.perf_counter() - t0
    return list(records), elapsed


async def run_scenario_a_baseline(
    client: httpx.AsyncClient,
    terminals: dict[str, UUID],
    label: str,
    run_tag: str,
) -> tuple[ScenarioSummary, list[RequestRecord]]:
    prefix = f"LT-{run_tag}-A"
    product_ids, initial_stock = await _seed_products(
        client, run_prefix=prefix, count=5, initial_stock=500
    )
    rng = random.Random(101)
    specs = []
    for i in range(50):
        term = TERMINAL_CODES[i % 5]
        chosen = rng.sample(product_ids, k=rng.randint(1, 2))
        items = [{"product_id": str(pid), "quantity": rng.randint(1, 2)} for pid in chosen]
        specs.append((term, f"{prefix}-{i:04d}", items))

    records, elapsed = await _run_checkout_workload(
        client, scenario="A_baseline_50tx", requests_spec=specs, concurrency=5
    )
    integrity = verify_scenario_integrity(
        product_ids=product_ids,
        initial_stock_by_product=initial_stock,
        terminal_ids=list(terminals.values()),
        run_key_prefix=prefix,
        expected_successful_orders=sum(1 for r in records if r.outcome == "success"),
    )
    return (
        _summarize(
            scenario="A_baseline_50tx",
            label=label,
            records=records,
            elapsed_seconds=elapsed,
            integrity=integrity,
        ),
        records,
    )


async def run_scenario_b_normal_load(
    client: httpx.AsyncClient,
    terminals: dict[str, UUID],
    label: str,
    run_tag: str,
) -> tuple[ScenarioSummary, list[RequestRecord]]:
    prefix = f"LT-{run_tag}-B"
    product_ids, initial_stock = await _seed_products(
        client, run_prefix=prefix, count=10, initial_stock=2000
    )
    rng = random.Random(202)
    specs = []
    for i in range(500):
        term = TERMINAL_CODES[i % 5]
        chosen = rng.sample(product_ids, k=rng.randint(1, 3))
        items = [{"product_id": str(pid), "quantity": rng.randint(1, 3)} for pid in chosen]
        specs.append((term, f"{prefix}-{i:04d}", items))

    records, elapsed = await _run_checkout_workload(
        client, scenario="B_normal_load_500tx", requests_spec=specs, concurrency=15
    )
    integrity = verify_scenario_integrity(
        product_ids=product_ids,
        initial_stock_by_product=initial_stock,
        terminal_ids=list(terminals.values()),
        run_key_prefix=prefix,
        expected_successful_orders=sum(1 for r in records if r.outcome == "success"),
    )
    return (
        _summarize(
            scenario="B_normal_load_500tx",
            label=label,
            records=records,
            elapsed_seconds=elapsed,
            integrity=integrity,
        ),
        records,
    )


async def run_scenario_c_high_concurrency(
    client: httpx.AsyncClient,
    terminals: dict[str, UUID],
    label: str,
    run_tag: str,
) -> tuple[ScenarioSummary, list[RequestRecord]]:
    prefix = f"LT-{run_tag}-C"
    product_ids, initial_stock = await _seed_products(
        client, run_prefix=prefix, count=5, initial_stock=1000
    )
    rng = random.Random(303)
    specs = []
    # 100 simultaneous requests hit shared popular products concurrently via asyncio.Barrier.
    for i in range(100):
        term = TERMINAL_CODES[i % 5]
        chosen = rng.sample(product_ids, k=2)
        items = [{"product_id": str(pid), "quantity": 1} for pid in chosen]
        specs.append((term, f"{prefix}-{i:04d}", items))

    records, elapsed = await _run_checkout_workload(
        client,
        scenario="C_high_concurrency_100sim",
        requests_spec=specs,
        concurrency=100,
        sync_burst=True,
    )
    integrity = verify_scenario_integrity(
        product_ids=product_ids,
        initial_stock_by_product=initial_stock,
        terminal_ids=list(terminals.values()),
        run_key_prefix=prefix,
        expected_successful_orders=sum(1 for r in records if r.outcome == "success"),
    )
    return (
        _summarize(
            scenario="C_high_concurrency_100sim",
            label=label,
            records=records,
            elapsed_seconds=elapsed,
            integrity=integrity,
        ),
        records,
    )


async def run_scenario_d_duplicates(
    client: httpx.AsyncClient,
    terminals: dict[str, UUID],
    label: str,
    run_tag: str,
) -> tuple[ScenarioSummary, list[RequestRecord]]:
    prefix = f"LT-{run_tag}-D"
    product_ids, initial_stock = await _seed_products(
        client, run_prefix=prefix, count=3, initial_stock=500
    )
    # 10 distinct idempotency keys, each sent 5 times concurrently = 50 total requests, 10 unique orders.
    specs = []
    for k in range(10):
        term = TERMINAL_CODES[k % 5]
        pid = product_ids[k % len(product_ids)]
        key = f"{prefix}-KEY-{k:02d}"
        items = [{"product_id": str(pid), "quantity": 2}]
        for _dup in range(5):
            specs.append((term, key, items))

    records, elapsed = await _run_checkout_workload(
        client, scenario="D_duplicate_idempotency_50req", requests_spec=specs, concurrency=20
    )
    integrity = verify_scenario_integrity(
        product_ids=product_ids,
        initial_stock_by_product=initial_stock,
        terminal_ids=list(terminals.values()),
        run_key_prefix=prefix,
        expected_successful_orders=10,
    )
    return (
        _summarize(
            scenario="D_duplicate_idempotency_50req",
            label=label,
            records=records,
            elapsed_seconds=elapsed,
            integrity=integrity,
        ),
        records,
    )


async def run_scenario_e_contention(
    client: httpx.AsyncClient,
    terminals: dict[str, UUID],
    label: str,
    run_tag: str,
) -> tuple[ScenarioSummary, list[RequestRecord]]:
    prefix = f"LT-{run_tag}-E"
    # Scarce product with 25 units; 50 concurrent orders of qty=2 each => max 12 orders (24 sold), 38 HTTP 409.
    product_ids, initial_stock = await _seed_products(
        client, run_prefix=prefix, count=1, initial_stock=25
    )
    scarce_pid = product_ids[0]
    specs = [
        (
            TERMINAL_CODES[i % 5],
            f"{prefix}-{i:04d}",
            [{"product_id": str(scarce_pid), "quantity": 2}],
        )
        for i in range(50)
    ]
    records, elapsed = await _run_checkout_workload(
        client,
        scenario="E_inventory_contention",
        requests_spec=specs,
        concurrency=50,
        sync_burst=True,
    )
    integrity = verify_scenario_integrity(
        product_ids=product_ids,
        initial_stock_by_product=initial_stock,
        terminal_ids=list(terminals.values()),
        run_key_prefix=prefix,
        expected_successful_orders=12,
    )
    return (
        _summarize(
            scenario="E_inventory_contention",
            label=label,
            records=records,
            elapsed_seconds=elapsed,
            integrity=integrity,
        ),
        records,
    )


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _SlowHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        time.sleep(1.2)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


async def run_scenario_f_service_failure(
    client: httpx.AsyncClient,
    label: str,
) -> tuple[ScenarioSummary, list[RequestRecord]]:
    records: list[RequestRecord] = []
    t0 = time.perf_counter()

    # Part 1: Stop transaction-engine in Docker Compose and verify 503 SERVICE_UNAVAILABLE.
    subprocess.run(
        ["docker", "compose", "stop", "transaction-engine"],
        cwd=str(ROOT_DIR),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for i in range(3):
            start = time.perf_counter()
            res = await client.post(
                "/api/v1/orders",
                headers={"Idempotency-Key": f"fail-503-{uuid4()}"},
                json={
                    "terminal_code": "POS-001",
                    "items": [{"product_id": str(uuid4()), "quantity": 1}],
                },
            )
            ms = (time.perf_counter() - start) * 1000.0
            code = res.json().get("error", {}).get("code")
            ok_controlled = res.status_code == 503 and code == "SERVICE_UNAVAILABLE"
            records.append(
                RequestRecord(
                    scenario="F_service_failure",
                    terminal_code="POS-001",
                    status_code=res.status_code,
                    latency_ms=ms,
                    gateway_latency_ms=None,
                    idempotent_replay=False,
                    error_code=code,
                    outcome="expected_rejection" if ok_controlled else "system_failure",
                )
            )
    finally:
        subprocess.run(
            ["docker", "compose", "up", "-d", "--wait", "transaction-engine"],
            cwd=str(ROOT_DIR),
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    # Part 2: Verify Gateway 504 GATEWAY_TIMEOUT against a slow upstream using ephemeral Docker gateway container.
    slow_port = _find_free_port()
    gw_port = _find_free_port()
    slow_server = http.server.ThreadingHTTPServer(("0.0.0.0", slow_port), _SlowHandler)
    slow_thread = threading.Thread(target=slow_server.serve_forever, daemon=True)
    slow_thread.start()

    container_name = f"retail_pos_gateway_timeout_probe_{uuid4().hex[:6]}"
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-d",
            "--name",
            container_name,
            "--add-host=host.docker.internal:host-gateway",
            "-p",
            f"127.0.0.1:{gw_port}:3000",
            "-e",
            "NODE_ENV=test",
            "-e",
            f"TRANSACTION_ENGINE_URL=http://host.docker.internal:{slow_port}",
            "-e",
            "ENGINE_REQUEST_TIMEOUT_MS=300",
            "retail-pos-inventory-engine-api-gateway:latest",
        ],
        cwd=str(ROOT_DIR),
        check=True,
        stdout=subprocess.DEVNULL,
    )
    try:
        # Wait until ephemeral gateway listens
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{gw_port}", timeout=5.0, trust_env=False
        ) as gw_client:
            ready = False
            for _ in range(40):
                try:
                    h = await gw_client.get("/health")
                    if h.status_code == 200:
                        ready = True
                        break
                except Exception:
                    await asyncio.sleep(0.15)
            if not ready:
                raise RuntimeError("Ephemeral timeout-probe gateway container did not become ready")

            for _ in range(3):
                start = time.perf_counter()
                res = await gw_client.post(
                    "/api/v1/orders",
                    headers={"Idempotency-Key": f"fail-504-{uuid4()}"},
                    json={
                        "terminal_code": "POS-001",
                        "items": [{"product_id": str(uuid4()), "quantity": 1}],
                    },
                )
                ms = (time.perf_counter() - start) * 1000.0
                code = res.json().get("error", {}).get("code")
                ok_timeout = res.status_code == 504 and code == "GATEWAY_TIMEOUT"
                records.append(
                    RequestRecord(
                        scenario="F_service_failure",
                        terminal_code="POS-001",
                        status_code=res.status_code,
                        latency_ms=ms,
                        gateway_latency_ms=None,
                        idempotent_replay=False,
                        error_code=code,
                        outcome="expected_rejection" if ok_timeout else "system_failure",
                    )
                )
    finally:
        subprocess.run(
            ["docker", "rm", "-f", container_name],
            cwd=str(ROOT_DIR),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        slow_server.shutdown()
        slow_server.server_close()

    elapsed = time.perf_counter() - t0
    return (
        _summarize(
            scenario="F_service_failure",
            label=label,
            records=records,
            elapsed_seconds=elapsed,
            integrity=None,
            integrity_note_override="3x HTTP 503 SERVICE_UNAVAILABLE + 3x HTTP 504 GATEWAY_TIMEOUT verified",
        ),
        records,
    )


def _save_outputs(
    *,
    label: str,
    gateway_url: str,
    summaries: list[ScenarioSummary],
    all_records: list[RequestRecord],
) -> Path:
    out_dir = ROOT_DIR / "load-testing" / "results" / label
    out_dir.mkdir(parents=True, exist_ok=True)

    summary_csv = out_dir / "summary.csv"
    with summary_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(summaries[0]).keys()))
        writer.writeheader()
        for row in summaries:
            writer.writerow(asdict(row))

    requests_csv = out_dir / "requests.csv"
    with requests_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(all_records[0]).keys()))
        writer.writeheader()
        for rec in all_records:
            writer.writerow(asdict(rec))

    results_json = out_dir / "results.json"
    payload = {
        "label": label,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "gateway_url": gateway_url,
        "cpu_count": os.cpu_count(),
        "scenarios": [asdict(s) for s in summaries],
    }
    results_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_dir


async def main_async(args: argparse.Namespace) -> int:
    run_tag = uuid4().hex[:6].upper()
    limits = httpx.Limits(max_connections=150, max_keepalive_connections=100)
    timeout = httpx.Timeout(20.0, connect=5.0)

    summaries: list[ScenarioSummary] = []
    all_records: list[RequestRecord] = []

    async with httpx.AsyncClient(
        base_url=args.gateway_url,
        limits=limits,
        timeout=timeout,
        trust_env=False,
    ) as client:
        terminals = await _ensure_terminals(client)

        runners = [
            ("A", lambda: run_scenario_a_baseline(client, terminals, args.label, run_tag)),
            ("B", lambda: run_scenario_b_normal_load(client, terminals, args.label, run_tag)),
            ("C", lambda: run_scenario_c_high_concurrency(client, terminals, args.label, run_tag)),
            ("D", lambda: run_scenario_d_duplicates(client, terminals, args.label, run_tag)),
            ("E", lambda: run_scenario_e_contention(client, terminals, args.label, run_tag)),
        ]
        if not args.skip_failure_test:
            runners.append(("F", lambda: run_scenario_f_service_failure(client, args.label)))

        for code, runner in runners:
            if args.only and code not in args.only:
                continue
            print(f"=== Running Scenario {code} ({args.label}) ===")
            summary, records = await runner()
            summaries.append(summary)
            all_records.extend(records)
            print(
                f"[{summary.scenario}] total={summary.total_requests} "
                f"ok={summary.successful_transactions} replays={summary.idempotent_replays} "
                f"rej409={summary.expected_rejections_409} fail={summary.failed_requests} "
                f"rps={summary.requests_per_second} avg={summary.avg_ms}ms "
                f"p95={summary.p95_ms}ms p99={summary.p99_ms}ms max={summary.max_ms}ms "
                f"integrity={summary.integrity_passed}"
            )

    out_dir = _save_outputs(
        label=args.label,
        gateway_url=args.gateway_url,
        summaries=summaries,
        all_records=all_records,
    )
    print(f"Saved results to {out_dir}")
    all_ok = all(s.integrity_passed and s.failed_requests == 0 for s in summaries)
    return 0 if all_ok else 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run POS load-testing scenarios A-F.")
    parser.add_argument("--label", required=True, help="Run label (e.g., baseline, optimized)")
    parser.add_argument("--gateway-url", default="http://127.0.0.1:3000")
    parser.add_argument("--only", nargs="*", help="Optional subset of scenario letters (A B C D E F)")
    parser.add_argument("--skip-failure-test", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main_async(parse_args())))
