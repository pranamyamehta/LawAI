from fastapi import FastAPI

import auth
import matters
import uploads

app = FastAPI(title="LawAI")
app.include_router(auth.router)
app.include_router(matters.router)
app.include_router(uploads.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
