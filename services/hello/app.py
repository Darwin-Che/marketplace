from fastapi import FastAPI


app = FastAPI(
    title="Marketplace Hello API",
    description="A minimal backend service for the Marketplace deployment.",
    version="0.1.0",
)


@app.get("/hello")
async def hello() -> dict[str, str]:
    return {"message": "Hello, world!"}


@app.get("/healthz", include_in_schema=False)
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
