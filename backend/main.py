from fastapi import FastAPI

import auth
import checks
import matters
import reviews
import uploads

app = FastAPI(title="LawAI")
app.include_router(auth.router)
app.include_router(matters.router)
app.include_router(uploads.router)
app.include_router(reviews.router)
app.include_router(checks.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
