import asyncio
from contextlib import asynccontextmanager
import logging
import os
import traceback
from fastapi import FastAPI
from fastapi.responses import JSONResponse

logging.basicConfig(
    filename="logs/test_app.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    encoding="utf-8",
    force=True,
)

state = {
    "mode": "normal",        # normal | db_down | bug_500 | slow
    "auto_chaos": False,
}


def _simulate_payment_check():
    # Intentionally simulates a missing secret/runtime bug in production
    config = {}
    return config["STRIPE_WEBHOOK_SECRET"]


async def _chaos_loop():
    """Autonomously cycles through realistic outages and recoveries when auto_chaos is enabled."""
    sequence = [
        ("db_down", 25),
        ("normal", 25),
        ("bug_500", 25),
        ("normal", 25),
        ("slow", 25),
        ("normal", 25),
    ]
    idx = 0
    try:
        while True:
            if not state["auto_chaos"]:
                await asyncio.sleep(1)
                continue

            mode, duration = sequence[idx % len(sequence)]
            state["mode"] = mode
            logging.warning("AUTO-CHAOS switched service mode to: %s", mode)
            idx += 1

            for _ in range(duration):
                if not state["auto_chaos"]:
                    break
                await asyncio.sleep(1)
    except asyncio.CancelledError:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.info("Order Service is starting")

    app_mode = os.getenv("DEMO_APP_MODE", "normal")
    if app_mode != "normal":
        logging.error("Invalid application mode configuration")
        raise RuntimeError("Application startup failed")

    logging.info("Order Service startup completed (listening on port 8001)")
    chaos_task = asyncio.create_task(_chaos_loop())

    yield

    chaos_task.cancel()
    await chaos_task
    logging.info("Order Service is shutting down")


app = FastAPI(title="Order Service (Deployed Demo Target)", lifespan=lifespan)


@app.get("/health")
async def health():
    mode = state["mode"]

    if mode == "db_down":
        logging.error(
            "PostgreSQL connection pool exhausted: timeout after 3000ms (active=20/20)"
        )
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "service": "order-service",
                "database": "disconnected",
                "error": "connection_pool_exhausted",
            },
        )

    if mode == "bug_500":
        try:
            _simulate_payment_check()
        except KeyError:
            logging.error(
                "Unhandled exception during /health readiness check:\n%s",
                traceback.format_exc(),
            )
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error",
                    "service": "order-service",
                    "error": "KeyError: Missing STRIPE_WEBHOOK_SECRET in runtime config",
                },
            )

    if mode == "slow":
        await asyncio.sleep(2.6)
        logging.warning(
            "High latency detected on order_items query: execution took 2600ms (threshold=2000ms)"
        )
        return {
            "status": "degraded",
            "service": "order-service",
            "database": "connected",
            "latency_ms": 2600,
        }

    return {
        "status": "healthy",
        "service": "order-service",
        "database": "connected",
        "latency_ms": 14,
    }


@app.get("/status")
def get_status():
    return {
        "service": "order-service",
        "mode": state["mode"],
        "auto_chaos": state["auto_chaos"],
    }


@app.post("/simulate/{mode}")
def set_simulation(mode: str):
    if mode == "auto_chaos_on":
        state["auto_chaos"] = True
        logging.warning("Autonomous chaos mode ENABLED")
        return {"ok": True, "auto_chaos": True, "mode": state["mode"]}

    if mode == "auto_chaos_off":
        state["auto_chaos"] = False
        state["mode"] = "normal"
        logging.info("Autonomous chaos mode DISABLED; service restored to normal")
        return {"ok": True, "auto_chaos": False, "mode": "normal"}

    valid_modes = {"normal", "db_down", "bug_500", "slow"}
    if mode not in valid_modes:
        return JSONResponse(
            status_code=400,
            content={"error": f"Invalid mode. Choose from {sorted(valid_modes)}"},
        )

    state["auto_chaos"] = False
    state["mode"] = mode
    if mode == "normal":
        logging.info("Service restored to normal healthy operation")
    else:
        logging.warning("Fault injected on Order Service: mode=%s", mode)

    return {"ok": True, "auto_chaos": False, "mode": mode}