from fastapi import FastAPI
import logging
from app.database import SessionLocal
from app.routes.psx_routes import router as psx_router

logging.basicConfig(
    filename="app.log",          # log file name
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)
app = FastAPI(title="Data Lake API")

app.include_router(psx_router)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.get("/health")
def health():
    return {"status": "UP"}

@app.on_event("startup")
def startup_event():
    logger.info("Data Lake API started successfully.")
