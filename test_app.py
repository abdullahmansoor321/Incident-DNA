from fastapi import FastAPI
from contextlib import asynccontextmanager
import logging
import os

logging.basicConfig(
    filename="logs/test_app.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    encoding="utf-8",
    force=True
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.info("Application is starting")

    app_mode = os.getenv("DEMO_APP_MODE", "normal")

    if app_mode != "normal":
        logging.error("Invalid application mode configuration")
        raise RuntimeError("Application startup failed")

    logging.info("Application startup completed")

    yield

    logging.info("Application is shutting down")


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "healthy"}