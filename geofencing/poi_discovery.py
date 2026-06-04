"""
POI Discovery Module - Queries Overpass API for nearby Points of Interest
"""
import httpx
from typing import List, Dict, Optional
import logging

logger = logging.getLogger(__name__)

# Overpass API endpoint
OVERPASS_API_URL = "https://overpass-api.de/api/interpreter"

# POI discovery radius (meters) - larger than final geofence
DISCOVERY_RADIUS = 1000  # 1km radius for discovery


def build_overpass_query(lat: float, lon: float, radius: int = DISCOVERY_RADIUS) -> str:
    """
    Build Overpass QL query for POI discovery around a location.
    
    Searches for:
    - Hotels (tourism=hotel)
    - Airports (amenity=airport)
    - Malls (shop=mall, shop=shopping_centre)
    """
    query = f"""
    [out:json][timeout:25];
    (
      node["tourism"="hotel"](around:{radius},{lat},{lon});
      way["tourism"="hotel"](around:{radius},{lat},{lon});
      relation["tourism"="hotel"](around:{radius},{lat},{lon});
      
      node["amenity"="airport"](around:{radius},{lat},{lon});
      way["amenity"="airport"](around:{radius},{lat},{lon});
      relation["amenity"="airport"](around:{radius},{lat},{lon});
      
      node["shop"="mall"](around:{radius},{lat},{lon});
      way["shop"="mall"](around:{radius},{lat},{lon});
      relation["shop"="mall"](around:{radius},{lat},{lon});
      
      node["shop"="shopping_centre"](around:{radius},{lat},{lon});
      way["shop"="shopping_centre"](around:{radius},{lat},{lon});
      relation["shop"="shopping_centre"](around:{radius},{lat},{lon});
    );
    out body;
    >;
    out skel qt;
    """
    return query


async def discover_pois(lat: float, lon: float, radius: int = DISCOVERY_RADIUS, include_api_details: bool = False) -> tuple:
    """
    Discover nearby POIs using Overpass API.
    
    Args:
        lat: Latitude
        lon: Longitude
        radius: Search radius in meters
        include_api_details: If True, returns tuple with (pois, api_details)
        
    Returns:
        If include_api_details=False: List of POI dictionaries
        If include_api_details=True: Tuple of (List of POIs, Dict with API details)
    """
    try:
        # logger.info(f"Function: discover_pois() called with lat={lat}, lon={lon}, radius={radius}m")
        # logger.debug("Building Overpass query...")
        query = build_overpass_query(lat, lon, radius)
        # logger.debug(f"Query built, length: {len(query)} characters")
        
        # Log the full Overpass query
        # logger.info("-" * 80)
        # logger.info("OVERPASS API REQUEST:")
        # logger.info(f"URL: {OVERPASS_API_URL}")
        # logger.info(f"Method: POST")
        # logger.info(f"Headers: Content-Type: text/plain")
        # logger.info("Query Body:")
        # logger.info("-" * 80)
        # Log query with line numbers for readability
        # query_lines = query.strip().split('\n')
        # for i, line in enumerate(query_lines, 1):
        #     logger.info(f"  {i:3d} | {line}")
        # logger.info("-" * 80)
        
        logger.info(f"Calling Overpass API: {OVERPASS_API_URL}")
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                OVERPASS_API_URL,
                data={"data": query},
                headers={"User-Agent": "GeoSmart-Credit-Enablement/1.0"}
            )
            logger.info(f"Overpass API response status: {response.status_code}")
            logger.info(f"Response headers: {dict(response.headers)}")
            
            # Log raw response text (first 2000 chars to avoid huge logs)
            raw_response_text = response.text
            logger.info("-" * 80)
            logger.info("OVERPASS API RESPONSE (Raw):")
            logger.info(f"Response length: {len(raw_response_text)} characters")
            if len(raw_response_text) > 2000:
                logger.info("Response preview (first 2000 chars):")
                logger.info(raw_response_text[:2000] + "... [truncated]")
            else:
                logger.info("Full response:")
                logger.info(raw_response_text)
            logger.info("-" * 80)
            
            response.raise_for_status()
            data = response.json()
            
            # Log parsed JSON structure
            logger.info("-" * 80)
            logger.info("OVERPASS API RESPONSE (Parsed JSON):")
            logger.info(f"Response type: {type(data)}")
            if isinstance(data, dict):
                logger.info(f"Top-level keys: {list(data.keys())}")
                elements = data.get('elements', [])
                logger.info(f"Elements count: {len(elements)}")
                if elements:
                    logger.info(f"First element structure: {list(elements[0].keys()) if isinstance(elements[0], dict) else type(elements[0])}")
                    # Log first few elements for debugging
                    logger.info("Sample elements (first 3):")
                    for i, elem in enumerate(elements[:3], 1):
                        logger.info(f"  Element {i}: type={elem.get('type')}, id={elem.get('id')}, tags={elem.get('tags', {})}")
            logger.info("-" * 80)
            
        # Parse Overpass response
        logger.debug("Parsing Overpass response...")
        logger.debug(f"Function: _parse_overpass_response() called")
        pois = _parse_overpass_response(data, lat, lon)
        logger.info(f"✓ Discovered {len(pois)} POIs near ({lat}, {lon})")
        
        # Log parsed POIs details
        if pois:
            logger.info("Parsed POIs details:")
            for i, poi in enumerate(pois[:10], 1):  # Log first 10
                logger.info(f"  POI {i}: ID={poi.get('id')}, Name={poi.get('name')}, Type={poi.get('type')}, "
                          f"Distance={poi.get('distance_meters', 0):.0f}m, Geometry={poi.get('geometry', {}).get('type')}")
        
        # Prepare API details if requested
        api_details = None
        if include_api_details:
            elements = data.get('elements', [])
            api_details = {
                "request": {
                    "url": OVERPASS_API_URL,
                    "method": "POST",
                    "headers": {"User-Agent": "GeoSmart-Credit-Enablement/1.0"},
                    "query": query,
                    "query_length": len(query)
                },
                "response": {
                    "status_code": response.status_code,
                    "headers": dict(response.headers),
                    "raw_response_length": len(raw_response_text),
                    "raw_response_preview": raw_response_text[:2000] if len(raw_response_text) > 2000 else raw_response_text,
                    "parsed_elements_count": len(elements),
                    "sample_elements": [
                        {
                            "type": elem.get('type'),
                            "id": elem.get('id'),
                            "tags": elem.get('tags', {})
                        }
                        for elem in elements[:3]
                    ] if elements else []
                }
            }
            return (pois, api_details)
        
        return pois
        
    except httpx.HTTPError as e:
        logger.error(f"✗ Overpass API HTTP error: {e}")
        if include_api_details:
            return ([], None)
        return []
    except Exception as e:
        logger.error(f"✗ POI discovery error: {e}", exc_info=True)
        if include_api_details:
            return ([], None)
        return []


def _parse_overpass_response(data: Dict, user_lat: float, user_lon: float) -> List[Dict]:
    """
    Parse Overpass API response into structured POI list.
    
    Handles nodes, ways, and relations.
    """
    pois = []
    elements = data.get("elements", [])
    
    # Build node coordinate lookup
    node_coords = {}
    for elem in elements:
        if elem.get("type") == "node":
            node_coords[elem["id"]] = (elem.get("lat"), elem.get("lon"))
    
    # Process POI elements
    processed_ids = set()
    
    for elem in elements:
        elem_type = elem.get("type")
        elem_id = elem.get("id")
        
        # Skip if already processed
        if elem_id in processed_ids:
            continue
        
        tags = elem.get("tags", {})
        
        # Determine POI type
        poi_type = None
        if tags.get("tourism") == "hotel":
            poi_type = "hotel"
        elif tags.get("amenity") == "airport":
            poi_type = "airport"
        elif tags.get("shop") in ["mall", "shopping_centre"]:
            poi_type = "mall"
        
        if not poi_type:
            continue
        
        # Extract geometry
        geometry = _extract_geometry(elem, node_coords, elements)
        
        if not geometry:
            continue
        
        # Calculate distance to user (for sorting)
        center_lat, center_lon = _get_geometry_center(geometry)
        distance = _haversine_distance(user_lat, user_lon, center_lat, center_lon)
        
        poi = {
            "id": elem_id,
            "type": poi_type,
            "osm_type": elem_type,
            "name": tags.get("name", "Unnamed"),
            "geometry": geometry,
            "tags": tags,
            "distance_meters": distance,
            "center": {"lat": center_lat, "lon": center_lon}
        }
        
        pois.append(poi)
        processed_ids.add(elem_id)
    
    # Sort by distance
    pois.sort(key=lambda x: x["distance_meters"])
    
    return pois


def _extract_geometry(elem: Dict, node_coords: Dict, all_elements: List[Dict]) -> Optional[Dict]:
    """
    Extract geometry from Overpass element.
    
    Returns:
        Dict with 'type' ('point' or 'polygon') and 'coordinates'
    """
    elem_type = elem.get("type")
    
    if elem_type == "node":
        lat = elem.get("lat")
        lon = elem.get("lon")
        if lat and lon:
            return {
                "type": "point",
                "coordinates": [[lon, lat]]  # GeoJSON format [lon, lat]
            }
    
    elif elem_type == "way":
        nodes = elem.get("nodes", [])
        if not nodes:
            return None
        
        coords = []
        for node_id in nodes:
            if node_id in node_coords:
                lat, lon = node_coords[node_id]
                coords.append([lon, lat])
        
        if not coords:
            return None
        
        # Check if closed polygon
        if len(coords) >= 3 and coords[0] == coords[-1]:
            return {
                "type": "polygon",
                "coordinates": [coords]
            }
        else:
            # Open way - treat as point (use first coordinate)
            return {
                "type": "point",
                "coordinates": [[coords[0][0], coords[0][1]]]
            }
    
    elif elem_type == "relation":
        # For relations, try to get outer way
        members = elem.get("members", [])
        outer_ways = [m for m in members if m.get("type") == "way" and m.get("role") == "outer"]
        
        if outer_ways:
            # Find the way element
            way_id = outer_ways[0].get("ref")
            for way_elem in all_elements:
                if way_elem.get("type") == "way" and way_elem.get("id") == way_id:
                    return _extract_geometry(way_elem, node_coords, all_elements)
        
        # Fallback: use first member
        if members:
            member = members[0]
            if member.get("type") == "way":
                way_id = member.get("ref")
                for way_elem in all_elements:
                    if way_elem.get("type") == "way" and way_elem.get("id") == way_id:
                        return _extract_geometry(way_elem, node_coords, all_elements)
    
    return None


def _get_geometry_center(geometry: Dict) -> tuple:
    """Get center point of geometry."""
    if geometry["type"] == "point":
        coords = geometry["coordinates"][0]
        return (coords[1], coords[0])  # (lat, lon)
    
    elif geometry["type"] == "polygon":
        coords = geometry["coordinates"][0]
        # Calculate centroid
        lats = [c[1] for c in coords]
        lons = [c[0] for c in coords]
        return (sum(lats) / len(lats), sum(lons) / len(lons))
    
    return (0, 0)


def _haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate haversine distance between two points in meters."""
    from math import radians, sin, cos, sqrt, atan2
    
    R = 6371000  # Earth radius in meters
    
    lat1_rad = radians(lat1)
    lat2_rad = radians(lat2)
    delta_lat = radians(lat2 - lat1)
    delta_lon = radians(lon2 - lon1)
    
    a = sin(delta_lat / 2) ** 2 + cos(lat1_rad) * cos(lat2_rad) * sin(delta_lon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    
    return R * c

