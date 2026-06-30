from fastapi import FastAPI

app = FastAPI(title="GarageDeployer API", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness check. Always returns 200 with a static payload."""
    return {"status": "ok"}
