from fastapi import FastAPI

import auth
import matters

app = FastAPI(title="LawAI")
app.include_router(auth.router)
app.include_router(matters.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
