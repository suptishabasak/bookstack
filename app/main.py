from fastapi import FastAPI
from sqlalchemy import text

from app.errors import register_error_handlers
from app.routers import auth, books, borrowings, stats
from app.security import Db

app = FastAPI(title="BookStack", version="1.0.0", description="Backend for VIT Vellore's Central Library")
register_error_handlers(app)
for module in (auth, books, borrowings, stats):
    app.include_router(module.router)


@app.get("/health", tags=["health"])
def health(db: Db):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
