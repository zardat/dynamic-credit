from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn
from pathlib import Path
import logging
from sqlalchemy import select

from geofencing.orchestrator import process_location_and_geofence
from credit.orchestrator import process_credit_decision
from credit.database import init_db, seed_dummy_user, SessionLocal
from credit.models import DummyUser

# Configure logging
# Set to DEBUG for more detailed logs, INFO for standard logs
logging.basicConfig(
    level=logging.INFO,  # Change to logging.DEBUG for more verbose output
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create database tables and seed the demo user on startup."""
    logger.info("Application startup: initializing database and seeding demo user")
    init_db()
    seed_dummy_user()
    yield


app = FastAPI(
    title="GeoSmart Credit Enablement",
    description="Location-aware credit decisioning prototype",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Get the directory where this file is located
BASE_DIR = Path(__file__).parent


# Request/Response models
class LocationRequest(BaseModel):
    lat: float
    lon: float
    discovery_radius: int = 1000


class CreditEvaluateRequest(BaseModel):
    customer_id: str
    credit_score: int = Field(ge=300, le=850)
    current_limit: float = Field(ge=0)
    current_spend: float = Field(ge=0)
    merchant_type: Optional[str] = None
    inside_geofence: bool = False


class DummyUserResponse(BaseModel):
    customer_id: str
    name: str
    email: str
    credit_score: int
    current_limit: float
    current_spend: float


@app.get("/")
async def read_root():
    """Serve the main HTML page"""
    return FileResponse(BASE_DIR / "index.html")


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "GeoSmart Credit Enablement"}


@app.post("/api/geofence/evaluate")
async def evaluate_geofence(request: LocationRequest):
    """
    Evaluate user location against geofences.
    
    Performs complete geofencing pipeline:
    - POI discovery
    - Geometry normalization
    - Geofence construction
    - User-in-geofence evaluation
    - Conflict resolution
    """
    try:
        logger.info("=" * 80)
        logger.info("API REQUEST RECEIVED: /api/geofence/evaluate")
        logger.info(f"Function: evaluate_geofence()")
        logger.info(f"Request parameters: lat={request.lat}, lon={request.lon}, radius={request.discovery_radius}m")
        logger.info("=" * 80)
        
        result = await process_location_and_geofence(
            user_lat=request.lat,
            user_lon=request.lon,
            discovery_radius=request.discovery_radius
        )
        
        logger.info("API RESPONSE: Returning result to client")
        logger.info(f"Result summary: inside={result.get('inside_geofence')}, pois={result.get('pois_discovered')}, geofences={result.get('geofences_constructed')}")
        logger.info("=" * 80)
        
        return result
        
    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"API ERROR in geofence evaluation: {e}", exc_info=True)
        logger.error("=" * 80)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/credit/user")
async def get_dummy_user():
    """Return the seeded demo user so the frontend can pre-fill the credit form."""
    with SessionLocal() as session:
        user = session.scalars(select(DummyUser)).first()
        if user is None:
            raise HTTPException(status_code=404, detail="No dummy user seeded")
        return DummyUserResponse(
            customer_id=user.customer_id,
            name=user.name,
            email=user.email,
            credit_score=user.credit_score,
            current_limit=user.current_limit,
            current_spend=user.current_spend,
        )


@app.post("/api/credit/evaluate")
async def evaluate_credit(request: CreditEvaluateRequest):
    """
    Evaluate a credit-limit recommendation from the customer's KPIs and the
    currently-detected merchant context.
    """
    try:
        logger.info("=" * 80)
        logger.info("API REQUEST RECEIVED: /api/credit/evaluate")
        logger.info(f"Function: evaluate_credit()")
        logger.info(
            f"Request parameters: customer={request.customer_id}, score={request.credit_score}, "
            f"limit={request.current_limit}, spend={request.current_spend}, "
            f"merchant={request.merchant_type}, inside={request.inside_geofence}"
        )
        logger.info("=" * 80)

        result = await process_credit_decision(
            customer_id=request.customer_id,
            credit_score=request.credit_score,
            current_limit=request.current_limit,
            current_spend=request.current_spend,
            merchant_type=request.merchant_type,
            inside_geofence=request.inside_geofence,
        )

        logger.info("API RESPONSE: Returning credit decision to client")
        logger.info(f"Result summary: {result.get('message')}")
        logger.info("=" * 80)

        return result

    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"API ERROR in credit evaluation: {e}", exc_info=True)
        logger.error("=" * 80)
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        port=8030,
        reload=True,  # Auto-reload on code changes
        log_level="info"
    )

