from fastapi import FastAPI

app = FastAPI(title="Weather Dashboard API")


@app.get("/health")
def health_check() -> dict[str, str]:
    """Basic health check endpoint."""
    return {"status": "ok"}
