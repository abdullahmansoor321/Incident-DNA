from fastapi import FastAPI
import logging
import os

logging.basicConfig(
    filename="logs/test_app.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    encoding="utf-8",
    force=True
)

logging.info("Application is starting")

app_mode = os.getenv("DEMO_APP_MODE", "normal")

if app_mode != "normal":

    logging.error("Invalid application mode configuration")

    raise RuntimeError("Application startup failed")

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "healthy"}