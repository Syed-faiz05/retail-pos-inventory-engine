"""Locust load test modeling 5 simulated POS terminals hitting the Node.js API Gateway."""

from __future__ import annotations

import os
import random
from uuid import uuid4

from locust import HttpUser, between, task


class PosTerminalUser(HttpUser):
    """Simulates a checkout terminal (POS-001..POS-005) calling the Express API Gateway."""

    wait_time = between(0.05, 0.2)
    terminals = ["POS-001", "POS-002", "POS-003", "POS-004", "POS-005"]
    product_ids: list[str] = []

    def on_start(self) -> None:
        self.terminal_code = random.choice(self.terminals)
        if not PosTerminalUser.product_ids:
            env_ids = os.getenv("LOCUST_PRODUCT_IDS", "")
            if env_ids:
                PosTerminalUser.product_ids = [
                    item.strip() for item in env_ids.split(",") if item.strip()
                ]
            else:
                res = self.client.get("/api/v1/products?limit=20&is_active=true")
                if res.status_code == 200:
                    PosTerminalUser.product_ids = [
                        p["id"] for p in res.json().get("items", []) if p.get("stock_quantity", 0) > 0
                    ]

    @task(8)
    def checkout_order(self) -> None:
        if not PosTerminalUser.product_ids:
            return
        k = min(random.randint(1, 3), len(PosTerminalUser.product_ids))
        chosen = random.sample(PosTerminalUser.product_ids, k=k)
        payload = {
            "terminal_code": self.terminal_code,
            "items": [
                {"product_id": pid, "quantity": random.randint(1, 2)} for pid in chosen
            ],
        }
        idem_key = f"locust-{self.terminal_code}-{uuid4()}"
        with self.client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": idem_key},
            json=payload,
            name="POST /api/v1/orders",
            catch_response=True,
        ) as response:
            if response.status_code == 201:
                response.success()
            elif response.status_code == 409:
                # Insufficient stock is an expected business outcome under contention.
                response.success()
            else:
                response.failure(f"Unexpected HTTP {response.status_code}")

    @task(2)
    def browse_inventory(self) -> None:
        self.client.get("/api/v1/inventory?limit=20", name="GET /api/v1/inventory")
