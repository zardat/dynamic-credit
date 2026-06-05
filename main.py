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
from credit.database import init_db, seed_demo_data, SessionLocal
from credit.models import User
from credit.feature_engine import compute_features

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
    """Create database tables and seed demo data on startup."""
    logger.info("Application startup: initializing database and seeding demo data")
    init_db()
    seed_demo_data()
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
    boundary_buffer: int = Field(default=0, ge=0)


class CreditEvaluateRequest(BaseModel):
    # KPIs are derived server-side — the client only identifies the customer
    # and supplies the current location context.
    customer_id: str
    merchant_type: Optional[str] = None
    inside_geofence: bool = False


class UserSummary(BaseModel):
    customer_id: str
    name: str
    credit_score: int
    credit_limit: float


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
        logger.info(f"Request parameters: lat={request.lat}, lon={request.lon}, radius={request.discovery_radius}m, boundary_buffer={request.boundary_buffer}m")
        logger.info("=" * 80)

        result = await process_location_and_geofence(
            user_lat=request.lat,
            user_lon=request.lon,
            discovery_radius=request.discovery_radius,
            boundary_buffer=request.boundary_buffer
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


@app.get("/api/credit/users")
async def list_users():
    """List the demo customers for the frontend selector."""
    with SessionLocal() as session:
        users = session.scalars(select(User).order_by(User.id)).all()
        return [
            UserSummary(
                customer_id=u.customer_id, name=u.name,
                credit_score=u.credit_score, credit_limit=u.credit_limit,
            )
            for u in users
        ]


@app.get("/api/credit/user/{customer_id}")
async def get_user_profile(customer_id: str):
    """Return a customer's profile plus server-derived KPIs (read-only display)."""
    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.customer_id == customer_id))
        if user is None:
            raise HTTPException(status_code=404, detail="Unknown customer")
        features = compute_features(session, customer_id)
        return {
            "customer_id": user.customer_id,
            "name": user.name,
            "email": user.email,
            "credit_score": user.credit_score,
            "annual_income": user.annual_income,
            "credit_limit": user.credit_limit,
            "features": features,
        }


@app.post("/api/credit/evaluate")
async def evaluate_credit(request: CreditEvaluateRequest):
    """
    Evaluate a credit-limit recommendation. KPIs are derived server-side from the
    customer's transaction history; the client supplies only the customer id and
    the current location context.
    """
    try:
        logger.info("=" * 80)
        logger.info("API REQUEST RECEIVED: /api/credit/evaluate")
        logger.info(
            f"Request parameters: customer={request.customer_id}, "
            f"merchant={request.merchant_type}, inside={request.inside_geofence}"
        )
        logger.info("=" * 80)

        result = await process_credit_decision(
            customer_id=request.customer_id,
            merchant_type=request.merchant_type,
            inside_geofence=request.inside_geofence,
        )

        if result is None:
            raise HTTPException(status_code=404, detail="Unknown customer")

        logger.info("API RESPONSE: Returning credit decision to client")
        logger.info(f"Result summary: {result.get('message')}")
        logger.info("=" * 80)

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"API ERROR in credit evaluation: {e}", exc_info=True)
        logger.error("=" * 80)
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import os

    # Honour the platform-provided PORT (e.g. Render) and fall back to 8030 locally.
    port = int(os.getenv("PORT", "8030"))
    # Disable the auto-reloader when running on a host (PORT is set by the platform).
    is_local = os.getenv("PORT") is None
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=is_local,
        log_level="info"
    )

