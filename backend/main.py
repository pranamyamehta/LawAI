from fastapi import FastAPI

app = FastAPI(title="LawAI")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
