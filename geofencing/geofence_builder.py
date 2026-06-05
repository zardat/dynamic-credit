"""
Geofence Builder Module - Constructs geofences according to policy rules
"""
from math import radians, cos
from typing import Dict, Optional
from shapely.geometry import Point, Polygon
import logging

logger = logging.getLogger(__name__)

# Geofence policy constants
HOTEL_BUFFER_METERS = 50  # 50-meter buffer for hotels


def build_geofence(poi: Dict, normalized_geom: Dict, boundary_buffer: int = 0) -> Optional[Dict]:
    """
    Build geofence according to policy rules.

    Policy:
    - Hotel: 50-meter buffer around point/building
    - Airport: Exact boundary (no buffer)
    - Mall: Exact boundary (no buffer)

    Args:
        poi: POI dictionary with type and metadata
        normalized_geom: Normalized geometry from geometry_processor
        boundary_buffer: Extra meters to expand the final geofence outward
            (e.g. for GPS-jitter tolerance during live tracking). 0 = no expansion.

    Returns:
        Geofence dictionary with projected geometry
    """
    logger.info(f"Function: build_geofence() called")
    logger.info(f"  POI type: {poi.get('type')}, POI name: {poi.get('name', 'Unnamed')}")
    logger.info(f"  Normalized geom type: {normalized_geom.get('type') if normalized_geom else None}")
    logger.info(f"  Normalized geom has shapely_geom: {normalized_geom.get('shapely_geom') is not None if normalized_geom else False}")
    
    poi_type = poi.get("type")
    
    if not normalized_geom:
        logger.warning(f"  ✗ No normalized geometry provided")
        return None
    
    if not normalized_geom.get("shapely_geom"):
        logger.warning(f"  ✗ Normalized geometry has no shapely_geom")
        logger.warning(f"     Normalized geom keys: {normalized_geom.keys() if isinstance(normalized_geom, dict) else 'Not a dict'}")
        return None
    
    base_geom = normalized_geom["shapely_geom"]
    logger.info(f"  Base geometry type: {type(base_geom)}, geom_type: {base_geom.geom_type if hasattr(base_geom, 'geom_type') else 'N/A'}")
    
    if poi_type == "hotel":
        # Buffer-based geofence: 50 meters
        logger.info(f"  → Building buffer geofence for hotel (50m buffer)")
        geofence = _build_buffer_geofence(base_geom, HOTEL_BUFFER_METERS, poi)

    elif poi_type in ["airport", "mall"]:
        # Exact boundary geofence
        logger.info(f"  → Building exact boundary geofence for {poi_type}")
        geofence = _build_exact_geofence(base_geom, poi)

    else:
        logger.warning(f"  ✗ Unknown POI type: {poi_type}")
        return None

    # Optional outward expansion (e.g. GPS-jitter tolerance for live tracking)
    if geofence and boundary_buffer > 0:
        geofence = _expand_geofence(geofence, boundary_buffer, poi)

    return geofence


def _expand_geofence(geofence: Dict, boundary_buffer: int, poi: Dict) -> Dict:
    """
    Expand a geofence's boundary outward by `boundary_buffer` meters.

    Geometry is in Web Mercator (EPSG:3857), which inflates distances by
    ~1/cos(latitude). We divide by cos(lat) so the expansion is ~true meters
    on the ground rather than over-expanded projected units.
    """
    try:
        geom = geofence.get("geofence_geometry")
        if geom is None:
            return geofence

        lat = (poi.get("center") or {}).get("lat", 0.0)
        scale = cos(radians(lat)) or 1.0  # guard against the (impossible) pole case
        expand_units = boundary_buffer / scale

        expanded = geom.buffer(expand_units)
        if not expanded.is_valid:
            expanded = expanded.buffer(0)

        geofence["geofence_geometry"] = expanded
        geofence["boundary_buffer_meters"] = boundary_buffer
        logger.info(f"  ✓ Expanded geofence outward by {boundary_buffer}m "
                    f"({expand_units:.1f} projected units at lat {lat:.4f})")
        return geofence
    except Exception as e:
        logger.error(f"Error expanding geofence for POI {poi.get('id')}: {e}")
        return geofence


def _build_buffer_geofence(base_geom, buffer_meters: float, poi: Dict) -> Dict:
    """
    Build buffer-based geofence.
    
    For points: create circular buffer
    For polygons: buffer outward
    """
    try:
        # Apply buffer in meters
        # Note: base_geom should already be in metric coordinates
        buffered = base_geom.buffer(buffer_meters)
        
        # Ensure valid geometry
        if not buffered.is_valid:
            buffered = buffered.buffer(0)
        
        return {
            "type": "buffer",
            "buffer_meters": buffer_meters,
            "base_geometry_type": base_geom.geom_type,
            "geofence_geometry": buffered,
            "poi": poi
        }
    except Exception as e:
        logger.error(f"Error building buffer geofence for POI {poi.get('id')}: {e}")
        return None


def _build_exact_geofence(base_geom, poi: Dict) -> Dict:
    """
    Build exact boundary geofence.
    
    Uses the exact OSM boundary without modification.
    """
    try:
        # For points, we can't create an exact boundary
        # Fall back to a small buffer (e.g., 10m) for points
        if base_geom.geom_type == "Point":
            logger.warning(f"POI {poi.get('id')} ({poi.get('type')}) is a point, using small buffer")
            buffered = base_geom.buffer(10)  # 10m fallback
            return {
                "type": "exact_boundary",
                "fallback_buffer": 10,
                "geofence_geometry": buffered,
                "poi": poi
            }
        
        # For polygons, use exact boundary
        if not base_geom.is_valid:
            base_geom = base_geom.buffer(0)
        
        return {
            "type": "exact_boundary",
            "geofence_geometry": base_geom,
            "poi": poi
        }
    except Exception as e:
        logger.error(f"Error building exact geofence for POI {poi.get('id')}: {e}")
        return None

