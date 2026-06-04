"""
Geometry Processing Module - Normalizes and projects geometries for geofencing
"""
from typing import Dict, List, Tuple
from shapely.geometry import Point, Polygon
import pyproj
import logging

logger = logging.getLogger(__name__)


def normalize_poi_geometry(poi: Dict) -> Dict:
    """
    Normalize POI geometry to ensure completeness.
    
    - Points remain as points
    - Ways/Relations converted to polygons
    - Ensures closed polygons where needed
    """
    geometry = poi.get("geometry", {})
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates", [])
    
    if geom_type == "point":
        # Point geometry - keep as is
        # coords format from POI discovery: [[lon, lat]]
        if not coords:
            return None
        
        point_coords = coords[0] if isinstance(coords, list) and len(coords) > 0 else coords
        
        # Ensure it's a list/tuple with 2 elements [lon, lat]
        if not isinstance(point_coords, (list, tuple)) or len(point_coords) != 2:
            logger.warning(f"Invalid point coordinates format: {point_coords}")
            return None
        
        return {
            "type": "point",
            "coordinates": list(point_coords),  # Ensure it's a list [lon, lat]
            "shapely_geom": Point(point_coords[0], point_coords[1])  # Point(lon, lat)
        }
    
    elif geom_type == "polygon":
        # Polygon geometry - ensure closed
        if not coords or not coords[0]:
            return None
        
        polygon_coords = coords[0]
        
        # Ensure polygon is closed
        if len(polygon_coords) < 3:
            # Not enough points for polygon, treat as point
            if not polygon_coords:
                return None
            
            point_coord = polygon_coords[0]
            if not isinstance(point_coord, (list, tuple)) or len(point_coord) != 2:
                logger.warning(f"Invalid point coordinate from polygon: {point_coord}")
                return None
            
            return {
                "type": "point",
                "coordinates": list(point_coord),  # [lon, lat]
                "shapely_geom": Point(point_coord[0], point_coord[1])  # Point(lon, lat)
            }
        
        # Close polygon if not closed
        if polygon_coords[0] != polygon_coords[-1]:
            polygon_coords.append(polygon_coords[0])
        
        try:
            shapely_poly = Polygon(polygon_coords)
            if not shapely_poly.is_valid:
                # Try to fix invalid geometry
                shapely_poly = shapely_poly.buffer(0)
            
            return {
                "type": "polygon",
                "coordinates": polygon_coords,
                "shapely_geom": shapely_poly
            }
        except Exception as e:
            logger.warning(f"Invalid polygon geometry for POI {poi.get('id')}: {e}")
            return None
    
    return None


def project_to_metric(lat: float, lon: float, target_epsg: int = 3857) -> Tuple[float, float]:
    """
    Project lat/lon coordinates to a metric coordinate system.
    
    Default: Web Mercator (EPSG:3857) - meters at equator
    Alternative: UTM zone-specific (more accurate for local areas)
    
    Args:
        lat: Latitude
        lon: Longitude
        target_epsg: Target EPSG code (3857 = Web Mercator)
        
    Returns:
        (x, y) in meters
    """
    # Define projections
    wgs84 = pyproj.CRS('EPSG:4326')  # WGS84 (lat/lon)
    target_crs = pyproj.CRS(f'EPSG:{target_epsg}')
    
    # Create transformer
    transformer = pyproj.Transformer.from_crs(wgs84, target_crs, always_xy=True)
    
    # Transform
    x, y = transformer.transform(lon, lat)
    
    return (x, y)


def project_geometry_to_metric(geometry: Dict, target_epsg: int = 3857) -> Dict:
    """
    Project entire geometry to metric coordinate system.
    
    Returns geometry with projected coordinates.
    """
    wgs84 = pyproj.CRS('EPSG:4326')
    target_crs = pyproj.CRS(f'EPSG:{target_epsg}')
    transformer = pyproj.Transformer.from_crs(wgs84, target_crs, always_xy=True)
    
    geom_type = geometry.get("type")
    
    if geom_type == "point":
        coords = geometry.get("coordinates")
        if not coords:
            return None
        
        # Ensure coords is a list/tuple with [lon, lat]
        if not isinstance(coords, (list, tuple)) or len(coords) != 2:
            logger.warning(f"Invalid point coordinates in projection: {coords}")
            return None
        
        lon, lat = coords[0], coords[1]
        x, y = transformer.transform(lon, lat)
        return {
            "type": "point",
            "coordinates": [x, y],
            "shapely_geom": Point(x, y)
        }
    
    elif geom_type == "polygon":
        coords = geometry.get("coordinates", [])
        if coords:
            # normalize_poi_geometry returns the ring directly ([[lon, lat], ...]);
            # tolerate GeoJSON-style [ring] as well.
            ring = coords[0] if isinstance(coords[0][0], (list, tuple)) else coords

            projected_coords = []
            for coord in ring:  # Outer ring
                x, y = transformer.transform(coord[0], coord[1])
                projected_coords.append([x, y])
            
            # Ensure closed
            if projected_coords[0] != projected_coords[-1]:
                projected_coords.append(projected_coords[0])
            
            try:
                shapely_poly = Polygon(projected_coords)
                if not shapely_poly.is_valid:
                    shapely_poly = shapely_poly.buffer(0)
                
                return {
                    "type": "polygon",
                    "coordinates": [projected_coords],
                    "shapely_geom": shapely_poly
                }
            except Exception as e:
                logger.warning(f"Error creating projected polygon: {e}")
                return None
    
    return None


def project_point_to_metric(lat: float, lon: float, target_epsg: int = 3857) -> Point:
    """Project a single point to metric and return Shapely Point."""
    x, y = project_to_metric(lat, lon, target_epsg)
    return Point(x, y)


def unproject_from_metric(x: float, y: float, source_epsg: int = 3857) -> Tuple[float, float]:
    """
    Unproject metric coordinates back to WGS84 (lat/lon).
    
    Args:
        x: X coordinate in meters
        y: Y coordinate in meters
        source_epsg: Source EPSG code (3857 = Web Mercator)
        
    Returns:
        (lat, lon) in degrees
    """
    wgs84 = pyproj.CRS('EPSG:4326')
    source_crs = pyproj.CRS(f'EPSG:{source_epsg}')
    
    transformer = pyproj.Transformer.from_crs(source_crs, wgs84, always_xy=True)
    
    lon, lat = transformer.transform(x, y)
    
    return (lat, lon)


def geofence_to_wgs84(geofence_geometry, source_epsg: int = 3857) -> Dict:
    """
    Convert a projected geofence geometry back to WGS84 for map display.
    
    Args:
        geofence_geometry: Shapely geometry in projected coordinates
        source_epsg: Source EPSG code
        
    Returns:
        Dictionary with 'type' and 'coordinates' in WGS84 (lat/lon)
    """
    wgs84 = pyproj.CRS('EPSG:4326')
    source_crs = pyproj.CRS(f'EPSG:{source_epsg}')
    transformer = pyproj.Transformer.from_crs(source_crs, wgs84, always_xy=True)
    
    geom_type = geofence_geometry.geom_type
    
    if geom_type == "Point":
        x, y = geofence_geometry.x, geofence_geometry.y
        lon, lat = transformer.transform(x, y)
        return {
            "type": "point",
            "coordinates": [[lat, lon]]  # Leaflet format [lat, lon]
        }
    
    elif geom_type in ["Polygon", "MultiPolygon"]:
        # Extract exterior coordinates
        if geom_type == "Polygon":
            polygons = [geofence_geometry]
        else:
            polygons = list(geofence_geometry.geoms)
        
        wgs84_coords = []
        for poly in polygons:
            exterior = poly.exterior
            ring_coords = []
            for x, y in exterior.coords:
                lon, lat = transformer.transform(x, y)
                ring_coords.append([lat, lon])  # Leaflet format [lat, lon]
            wgs84_coords.append(ring_coords)
        
        return {
            "type": "polygon",
            "coordinates": wgs84_coords
        }
    
    elif geom_type == "Circle":
        # For circles, extract center and radius
        # Note: Shapely doesn't have Circle, but we can approximate
        # For buffer geometries, we'll treat as polygon
        if hasattr(geofence_geometry, 'exterior'):
            exterior = geofence_geometry.exterior
            ring_coords = []
            for x, y in exterior.coords:
                lon, lat = transformer.transform(x, y)
                ring_coords.append([lat, lon])
            return {
                "type": "polygon",
                "coordinates": [ring_coords]
            }
    
    return None

