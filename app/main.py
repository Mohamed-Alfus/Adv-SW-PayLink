from fastapi import FastAPI

app = FastAPI(title="PayLink", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    """Used by docker compose, CI and later by the deployment health check."""
    return {"status": "ok"}
