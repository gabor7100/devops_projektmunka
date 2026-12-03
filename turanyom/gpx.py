"""GPX 1.0/1.1 track- és route-szakaszok kiszámítható összesítése.

A táv gömbi (haversine) közelítés, szakaszok között nincs összekötés.
A szintkülönbség nyers GPS-adatokból készül, simítás nélkül.
"""
import math
from xml.etree.ElementTree import ParseError

from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException

MAX_BYTES = 2 * 1024 * 1024
MAX_POINTS = 50_000
NAMESPACES = {"http://www.topografix.com/GPX/1/1", "http://www.topografix.com/GPX/1/0"}


class InvalidGPX(ValueError):
    pass


def distance_m(a, b):
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    dlat = lat2 - lat1
    dlon = math.radians(b[1] - a[1])
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6_371_008.8 * math.asin(math.sqrt(min(1.0, max(0.0, h))))


def finite_number(value, description):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise InvalidGPX(f"Hiányzó vagy hibás {description}.") from None
    if not math.isfinite(number):
        raise InvalidGPX(f"Nem véges {description}.")
    return number


def summarize(data: bytes):
    if not data or len(data) > MAX_BYTES:
        raise InvalidGPX("Üres vagy 2 MiB-nál nagyobb fájl.")
    try:
        root = fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (ParseError, DefusedXmlException, ValueError, LookupError):
        raise InvalidGPX("Hibás XML vagy tiltott DTD/entitás a GPX-ben.") from None

    namespace = root.tag[1:].split("}", 1)[0] if root.tag.startswith("{") else ""
    if namespace not in NAMESPACES or root.tag != f"{{{namespace}}}gpx":
        raise InvalidGPX("GPX 1.0 vagy 1.1 névtérrel rendelkező fájl szükséges.")
    if root.get("version") != ("1.1" if namespace.endswith("1/1") else "1.0"):
        raise InvalidGPX("A GPX-verzió és a névtér nem egyezik.")
    tag = lambda name: f"{{{namespace}}}{name}"
    tracks = root.findall(tag("trk"))
    routes = root.findall(tag("rte"))
    # Ha track és route is van, a rögzített tracket használjuk, elkerülve a duplázást.
    raw_segments = [seg.findall(tag("trkpt")) for trk in tracks for seg in trk.findall(tag("trkseg"))]
    has_track_points = any(raw_segments)
    source = "track" if has_track_points else "route"
    if not has_track_points:
        raw_segments = [route.findall(tag("rtept")) for route in routes]
    selected = tracks if has_track_points else routes
    title = next((item.findtext(tag("name"), "").strip() for item in selected
                  if item.findtext(tag("name"), "").strip()), "Névtelen útvonal")[:200]

    count = 0
    elevations = []
    segments = []
    total_distance = ascent = descent = 0.0
    connected_pairs = 0
    for raw_segment in raw_segments:
        points = []
        for node in raw_segment:
            count += 1
            if count > MAX_POINTS:
                raise InvalidGPX("Legfeljebb 50 000 útvonalpont dolgozható fel.")
            lat = finite_number(node.get("lat"), "szélességi koordináta")
            lon = finite_number(node.get("lon"), "hosszúsági koordináta")
            if not -90 <= lat <= 90 or not -180 <= lon <= 180:
                raise InvalidGPX("A koordináta a megengedett tartományon kívül esik.")
            ele_node = node.find(tag("ele"))
            ele = None if ele_node is None else finite_number(ele_node.text, "magasság")
            if ele is not None:
                elevations.append(ele)
            points.append((lat, lon, ele))
        if points:
            segments.append(points)
        for previous, current in zip(points, points[1:]):
            connected_pairs += 1
            total_distance += distance_m(previous, current)
            if previous[2] is not None and current[2] is not None:
                change = current[2] - previous[2]
                ascent += max(change, 0)
                descent += max(-change, 0)
    if not connected_pairs:
        raise InvalidGPX("Legalább két összefüggő útvonalpont szükséges egy szakaszban.")
    if not all(math.isfinite(x) for x in (total_distance, ascent, descent)):
        raise InvalidGPX("A számítás eredménye túl nagy; ellenőrizd a magasságadatokat.")

    complete_elevation = len(elevations) == count
    warnings = []
    if not complete_elevation:
        warnings.append("Hiányos magasságadat: az összes szintemelkedés és szintcsökkenés nem számítható.")
    else:
        warnings.append("A szintadat nyers GPS-adatok összege; a mérési zaj miatt eltérhet más alkalmazásoktól.")
    if has_track_points and routes:
        warnings.append("A fájl route elemeit kihagytuk, mert track pontokat is tartalmaz.")
    return {
        "name": title, "source": source, "point_count": count, "segment_count": len(segments),
        "distance_km": round(total_distance / 1000, 3),
        "elevation_gain_m": round(ascent, 1) if complete_elevation else None,
        "elevation_loss_m": round(descent, 1) if complete_elevation else None,
        "elevation_points": len(elevations), "elevation_complete": complete_elevation,
        "min_elevation_m": min(elevations) if elevations else None,
        "max_elevation_m": max(elevations) if elevations else None,
        "warnings": warnings,
    }
