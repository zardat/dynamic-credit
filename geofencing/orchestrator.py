"""
Geofencing Orchestrator - Coordinates the full geofencing pipeline
"""
from typing import Dict, List, Optional
import logging
from geofencing.poi_discovery import discover_pois
from geofencing.geometry_processor import normalize_poi_geometry, project_geometry_to_metric, geofence_to_wgs84
from geofencing.geofence_builder import build_geofence
from geofencing.geofence_evaluator import evaluate_user_in_geofence, get_geofence_info

logger = logging.getLogger(__name__)


async def process_location_and_geofence(
    user_lat: float,
    user_lon: float,
    discovery_radius: int = 1000,
    boundary_buffer: int = 0
) -> Dict:
    """
    Complete geofencing pipeline:
    
    1. Capture and lock user location
    2. Discover candidate hotspots via Overpass
    3. Classify POIs by geofence strategy
    4. Normalize POI geometry
    5. Project geometry to metric coordinate system
    6. Construct geofences according to policy
    7. Evaluate user-in-geofence
    8. Resolve conflicts
    
    Args:
        user_lat: User latitude
        user_lon: User longitude
        discovery_radius: Radius for POI discovery in meters
        
    Returns:
        Complete geofencing result dictionary
    """
    try:
        # Step 1: Capture and lock user location
        logger.info("=" * 60)
        logger.info("STEP 1: Capturing and locking user location")
        logger.info(f"Function: process_location_and_geofence()")
        logger.info(f"Input - lat: {user_lat}, lon: {user_lon}, radius: {discovery_radius}m")
        
        locked_location = {
            "lat": user_lat,
            "lon": user_lon
        }
        logger.info(f"✓ Locked user location: ({user_lat}, {user_lon})")
        
        # Step 2: Discover candidate hotspots
        logger.info("-" * 60)
        logger.info("STEP 2: Discovering candidate hotspots via Overpass API")
        logger.info(f"Function: discover_pois()")
        logger.info(f"Calling Overpass API with radius: {discovery_radius}m")
        # Include API details for browser console logging
        result = await discover_pois(user_lat, user_lon, discovery_radius, include_api_details=True)
        if isinstance(result, tuple):
            pois, overpass_api_details = result
        else:
            pois = result
            overpass_api_details = None
        
        logger.info(f"✓ Overpass API returned {len(pois)} POIs")
        if pois:
            for i, poi in enumerate(pois[:5], 1):  # Log first 5
                logger.info(f"  POI {i}: {poi.get('name', 'Unnamed')} ({poi.get('type')}) - {poi.get('distance_meters', 0):.0f}m away")
        
        if not pois:
            logger.warning("No POIs found in the area")
            return {
                "user_location": locked_location,
                "pois_discovered": 0,
                "geofences_constructed": 0,
                "inside_geofence": False,
                "primary_match": None,
                "message": "No POIs found in the area"
            }
        
        # Step 3-6: Process each POI and build geofences
        logger.info("-" * 60)
        logger.info("STEP 3-6: Processing POIs and constructing geofences")
        logger.info(f"Function: normalize_poi_geometry() -> project_geometry_to_metric() -> build_geofence()")
        
        geofences = []
        processed_pois = []
        geofence_boundaries = []  # For map visualization
        
        for idx, poi in enumerate(pois, 1):
            logger.info(f"Processing POI {idx}/{len(pois)}: {poi.get('name', 'Unnamed')} (ID: {poi.get('id')})")
            try:
                # Step 3: Classify by geofence strategy (handled by build_geofence)
                # Step 4: Normalize geometry
                logger.info(f"  → Step 4: Calling normalize_poi_geometry() for {poi.get('name', 'Unnamed')}")
                logger.info(f"     POI geometry before normalization: {poi.get('geometry', {})}")
                normalized = normalize_poi_geometry(poi)
                
                if not normalized:
                    logger.warning(f"  ✗ Could not normalize geometry for POI {poi.get('id')} ({poi.get('name', 'Unnamed')})")
                    logger.warning(f"     POI data: {poi}")
                    continue
                logger.info(f"  ✓ Geometry normalized: type={normalized.get('type')}, coords={normalized.get('coordinates')}")
                
                # Step 5: Project to metric
                logger.info(f"  → Step 5: Calling project_geometry_to_metric() for {poi.get('name', 'Unnamed')}")
                logger.info(f"     Normalized geometry: {normalized}")
                projected = project_geometry_to_metric(normalized)
                
                if not projected:
                    logger.warning(f"  ✗ Could not project geometry for POI {poi.get('id')} ({poi.get('name', 'Unnamed')})")
                    logger.warning(f"     Normalized geometry was: {normalized}")
                    continue
                logger.info(f"  ✓ Geometry projected to metric coordinates: {projected.get('coordinates')}")
                
                # Step 6: Construct geofence
                logger.info(f"  → Step 6: Calling build_geofence() for {poi.get('name', 'Unnamed')} (type: {poi.get('type')})")
                logger.info(f"     Projected geometry: {projected}")
                logger.info(f"     POI type: {poi.get('type')}, POI data: {poi}")
                geofence = build_geofence(poi, projected, boundary_buffer=boundary_buffer)
                
                if geofence:
                    logger.info(f"  ✓ Geofence constructed: type={geofence.get('type')}, strategy={poi.get('type')}")
                    logger.info(f"     Geofence geometry type: {type(geofence.get('geofence_geometry'))}")
                    geofences.append(geofence)
                    
                    # Convert geofence back to WGS84 for map display
                    logger.info(f"  → Converting geofence to WGS84 for map display")
                    geofence_geom = geofence.get("geofence_geometry")
                    if geofence_geom:
                        wgs84_boundary = geofence_to_wgs84(geofence_geom)
                        if wgs84_boundary:
                            geofence_boundaries.append({
                                "poi_id": poi.get("id"),
                                "poi_type": poi.get("type"),
                                "poi_name": poi.get("name"),
                                "geofence_type": geofence.get("type"),
                                "boundary": wgs84_boundary,
                                "center": poi.get("center"),
                                "is_primary": False  # Will be set later
                            })
                            logger.info(f"  ✓ Geofence boundary converted to WGS84")
                    
                    processed_pois.append({
                        "id": poi.get("id"),
                        "type": poi.get("type"),
                        "name": poi.get("name"),
                        "distance_meters": poi.get("distance_meters"),
                        "geofence_type": geofence.get("type")
                    })
                else:
                    logger.warning(f"  ✗ build_geofence() returned None for POI {poi.get('id')} ({poi.get('name', 'Unnamed')})")
                    logger.warning(f"     POI type: {poi.get('type')}, Projected: {projected}")
                    
            except Exception as e:
                logger.error(f"  ✗ ERROR processing POI {poi.get('id')} ({poi.get('name', 'Unnamed')}): {e}", exc_info=True)
                continue
            else:
                logger.warning(f"  ✗ Could not build geofence for POI {poi.get('id')}")
        
        logger.info(f"✓ Constructed {len(geofences)} geofences from {len(pois)} POIs")
        
        # Step 7: Evaluate user-in-geofence
        logger.info("-" * 60)
        logger.info("STEP 7: Evaluating user-in-geofence")
        logger.info(f"Function: evaluate_user_in_geofence()")
        logger.info(f"Checking if user location is inside {len(geofences)} geofences")
        evaluation = evaluate_user_in_geofence(user_lat, user_lon, geofences)
        logger.info(f"✓ Evaluation complete: inside={evaluation['inside']}, matches={len(evaluation.get('matched_geofences', []))}")
        
        # Step 8: Conflict resolution (handled in evaluate_user_in_geofence)
        logger.info("-" * 60)
        logger.info("STEP 8: Resolving conflicts (if multiple matches)")
        logger.info(f"Function: resolve_conflicts()")
        
        # Mark primary match in boundaries
        if evaluation["primary_match"]:
            primary_match_info = get_geofence_info(evaluation["primary_match"])
            logger.info(f"✓ Primary match selected: {primary_match_info.get('poi_name')} ({primary_match_info.get('poi_type')})")
            primary_poi_id = evaluation["primary_match"].get("poi", {}).get("id")
            for boundary in geofence_boundaries:
                if boundary["poi_id"] == primary_poi_id:
                    boundary["is_primary"] = True
                    break
        else:
            logger.info("No primary match (user not inside any geofence)")
        
        # Prepare result
        logger.info("-" * 60)
        logger.info("Preparing final result...")
        result = {
            "user_location": locked_location,
            "pois_discovered": len(pois),
            "geofences_constructed": len(geofences),
            "inside_geofence": evaluation["inside"],
            "matched_geofences_count": len(evaluation["matched_geofences"]),
            "primary_match": None,
            "processed_pois": processed_pois,
            "geofence_boundaries": geofence_boundaries,  # For map visualization
            "overpass_api_details": overpass_api_details  # For browser console logging
        }
        
        if evaluation["primary_match"]:
            result["primary_match"] = get_geofence_info(evaluation["primary_match"])
            result["message"] = f"User is inside {result['primary_match']['poi_type']} geofence: {result['primary_match']['poi_name']}"
        elif evaluation["inside"]:
            result["message"] = "User is inside geofence (conflict resolved)"
        else:
            result["message"] = "User is not inside any geofence"
        
        logger.info("=" * 60)
        logger.info("Pipeline completed successfully!")
        logger.info(f"Final result: {result['message']}")
        logger.info("=" * 60)
        
        return result
        
    except Exception as e:
        logger.error("=" * 60)
        logger.error(f"ERROR in geofencing pipeline: {e}", exc_info=True)
        logger.error("=" * 60)
        return {
            "user_location": {"lat": user_lat, "lon": user_lon},
            "error": str(e),
            "message": "Error processing geofencing"
        }

