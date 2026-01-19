from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
from pathlib import Path
import logging
from geofencing.orchestrator import process_location_and_geofence

# Configure logging
# Set to DEBUG for more detailed logs, INFO for standard logs
logging.basicConfig(
    level=logging.INFO,  # Change to logging.DEBUG for more verbose output
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="GeoSmart Credit Enablement",
    description="Location-aware credit decisioning prototype",
    version="1.0.0"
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
        logger.info(f"Result summary: inside={result.get('inside')}, pois={result.get('pois_discovered')}, geofences={result.get('geofences_constructed')}")
        logger.info("=" * 80)
        
        return result
        
    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"API ERROR in geofence evaluation: {e}", exc_info=True)
        logger.error("=" * 80)
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        port=8030,
        reload=True,  # Auto-reload on code changes
        log_level="info"
    )

