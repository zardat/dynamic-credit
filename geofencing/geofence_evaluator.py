"""
Geofence Evaluator Module - Evaluates if user is inside geofences
"""
from typing import List, Dict, Optional, Tuple
from shapely.geometry import Point
import logging

logger = logging.getLogger(__name__)

# Priority order for conflict resolution (higher priority first)
POI_PRIORITY = {
    "airport": 1,
    "mall": 2,
    "hotel": 3
}


def evaluate_user_in_geofence(
    user_lat: float,
    user_lon: float,
    geofences: List[Dict],
    target_epsg: int = 3857
) -> Dict:
    """
    Evaluate if user location is inside any geofence.
    
    Args:
        user_lat: User latitude
        user_lon: User longitude
        geofences: List of geofence dictionaries
        target_epsg: EPSG code for metric projection
        
    Returns:
        Dictionary with:
        - inside: bool
        - matched_geofences: List of matching geofences
        - primary_match: Highest priority match (if any)
    """
    from geofencing.geometry_processor import project_point_to_metric
    
    # Project user location to metric
    user_point = project_point_to_metric(user_lat, user_lon, target_epsg)
    
    matched_geofences = []
    
    # Check each geofence
    for geofence in geofences:
        geofence_geom = geofence.get("geofence_geometry")
        
        if not geofence_geom:
            continue
        
        # Check containment
        if geofence_geom.contains(user_point) or geofence_geom.touches(user_point):
            matched_geofences.append(geofence)
    
    # Conflict resolution
    primary_match = resolve_conflicts(matched_geofences)
    
    return {
        "inside": len(matched_geofences) > 0,
        "matched_geofences": matched_geofences,
        "primary_match": primary_match,
        "user_location": {
            "lat": user_lat,
            "lon": user_lon,
            "projected": [user_point.x, user_point.y]
        }
    }


def resolve_conflicts(matched_geofences: List[Dict]) -> Optional[Dict]:
    """
    Resolve conflicts when user is inside multiple geofences.
    
    Priority order:
    1. Airport (highest)
    2. Mall
    3. Hotel (lowest)
    
    Returns the highest priority match.
    """
    if not matched_geofences:
        return None
    
    if len(matched_geofences) == 1:
        return matched_geofences[0]
    
    # Sort by priority
    def get_priority(geofence):
        poi_type = geofence.get("poi", {}).get("type", "")
        return POI_PRIORITY.get(poi_type, 999)
    
    sorted_geofences = sorted(matched_geofences, key=get_priority)
    
    primary = sorted_geofences[0]
    logger.info(
        f"Conflict resolved: {len(matched_geofences)} matches, "
        f"selected {primary.get('poi', {}).get('type')} (priority {get_priority(primary)})"
    )
    
    return primary


def get_geofence_info(geofence: Dict) -> Dict:
    """Extract human-readable info from geofence."""
    poi = geofence.get("poi", {})
    
    return {
        "poi_id": poi.get("id"),
        "poi_type": poi.get("type"),
        "poi_name": poi.get("name"),
        "geofence_type": geofence.get("type"),
        "buffer_meters": geofence.get("buffer_meters"),
        "distance_meters": poi.get("distance_meters")
    }

