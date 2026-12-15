"""
Prepares the map data from the Overpass Turbo exports.

Folders:
  tools/raw/         GeoJSON files exported from Overpass Turbo (input, see overpass_queries.txt)
  data/geojson/      cleaned GeoJSON files (output of step 1) + the two areas drawn in geojson.io
  data/js/           the same GeoJSON saved as JavaScript variables (output of step 2), loaded by index.html

Step 1 - clean (tools/raw -> data/geojson):
  - buildings (Polygon) become a point at the mean of their vertices;
  - features without a name are removed;
  - features outside the Etna Park boundary are removed (point-in-polygon, ray casting);
  - duplicates are removed: same name closer than 500 m, or any two points closer than 30 m;
  - only the properties used by the map are kept, and category / subtype / difficulty / osm are added.

Step 2 - convert (data/geojson -> data/js):
  every file NAME.geojson becomes NAME.js containing   var NAME = { ...the same GeoJSON... };
  so that index.html can load it with a <script> tag even when opened with a double click (file://),
  where the browser blocks fetch() of local .geojson files (CORS).

Usage:   python3 prepare_data.py      (standard library only, nothing to install)
"""
import json
import math
import os
import re

TOOLS = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(TOOLS, "raw")
GEOJSON = os.path.join(TOOLS, "..", "data", "geojson")
JS = os.path.join(TOOLS, "..", "data", "js")
PARK_ID = "relation/14398078"          # Parco dell'Etna on OpenStreetMap


# ---------- geometry ----------

def distance_m(a, b):
    """Distance in metres between two [lon, lat] points (haversine formula)."""
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def in_ring(p, ring):
    """Ray casting: True if point p is inside the ring (list of [lon, lat])."""
    x, y = p
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def in_park(p, park):
    """park = list of polygons, each one [outer ring, holes...]."""
    for polygon in park:
        if in_ring(p, polygon[0]) and not any(in_ring(p, hole) for hole in polygon[1:]):
            return True
    return False


def point_of(geometry):
    """Point -> its coordinates; Polygon -> mean of the outer ring vertices (the last one repeats the first)."""
    if geometry["type"] == "Point":
        return geometry["coordinates"][:2]
    if geometry["type"] == "Polygon":
        ring = geometry["coordinates"][0][:-1]
        return [sum(c[0] for c in ring) / len(ring), sum(c[1] for c in ring) / len(ring)]
    return None


def line_vertices(geometry):
    if geometry["type"] == "LineString":
        return geometry["coordinates"]
    if geometry["type"] == "MultiLineString":
        return [c for part in geometry["coordinates"] for c in part]
    return []


def rounded(coords):
    """Round coordinates to 5 decimals (about 1 m) to keep the files small."""
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], 5), round(coords[1], 5)]
    return [rounded(c) for c in coords]


# ---------- OSM tags -> map properties ----------

def elevation(tags):
    number = re.sub(r"[^0-9.]", "", tags.get("ele", ""))
    return round(float(number)) if number else None


def hut_type(t):
    if t.get("tourism") == "alpine_hut":
        return "Mountain hut"
    if t.get("tourism") == "hotel":
        return "Hotel / staffed hut"
    if t.get("tourism") == "wilderness_hut":
        return "Wilderness hut"
    return "Shelter"


def viewpoint_type(t):
    return "Viewpoint" if t.get("tourism") == "viewpoint" else "Peak"


def monument_type(t):
    if t.get("natural") == "tree":
        return "Monumental tree"
    if t.get("man_made") == "observatory":
        return "Observatory"
    return "Monument"


def nature_type(t):
    return "Crater" if t.get("natural") == "volcano" else "Cave"


DIFFICULTY = {"T": "easy", "E": "moderate", "EE": "difficult", "EEA": "difficult"}   # CAI scale


# ---------- step 1: clean ----------

def read_raw(name):
    path = os.path.join(RAW, name)
    if not os.path.exists(path):
        return []
    return json.load(open(path, encoding="utf-8"))["features"]


def read_park():
    for f in read_raw("boundaries.geojson"):
        if f.get("id") == PARK_ID or f["properties"].get("@id") == PARK_ID:
            g = f["geometry"]
            park = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            return park, f
    raise SystemExit("Park boundary (" + PARK_ID + ") not found in tools/raw/boundaries.geojson")


def clean_points(features, park, category, type_function):
    kept = []
    unnamed = outside = duplicates = 0
    for f in features:
        t = f["properties"]
        name = t.get("name", "").strip()
        p = point_of(f["geometry"])
        if not name or p is None:
            unnamed += 1
            continue
        if not in_park(p, park):
            outside += 1
            continue
        duplicate = False
        for k in kept:
            q = k["geometry"]["coordinates"]
            same_name = k["properties"]["name"].lower() == name.lower()
            if (same_name and distance_m(p, q) < 500) or distance_m(p, q) < 30:
                duplicate = True
                break
        if duplicate:
            duplicates += 1
            continue
        kept.append({"type": "Feature",
                     "properties": {"category": category, "subtype": type_function(t), "name": name,
                                    "name_en": t.get("name:en", ""),
                                    "ele": elevation(t), "osm": "https://www.openstreetmap.org/" + t["@id"]},
                     "geometry": {"type": "Point", "coordinates": rounded(p)}})
    print(f"  {category:10} {len(features):4} read -> {len(kept):4} kept "
          f"(no name {unnamed}, outside the park {outside}, duplicates {duplicates})")
    return kept


def clean_trails(features, park):
    kept = []
    not_lines = outside = duplicates = 0
    names = set()
    for f in features:
        t = f["properties"]
        vertices = line_vertices(f["geometry"])
        if not vertices:                                   # the export also contains some Points
            not_lines += 1
            continue
        if not any(in_park(v[:2], park) for v in vertices):
            outside += 1
            continue
        name = t.get("name") or " - ".join(x for x in (t.get("from"), t.get("to")) if x) or "Trail " + t.get("ref", "")
        if name.lower() in names:
            duplicates += 1
            continue
        names.add(name.lower())
        kept.append({"type": "Feature",
                     "properties": {"category": "trail", "name": name, "name_en": t.get("name:en", ""), "ref": t.get("ref", ""),
                                    "difficulty": DIFFICULTY.get(t.get("cai_scale"), "unknown"),
                                    "from": t.get("from", ""), "to": t.get("to", ""),
                                    "osm": "https://www.openstreetmap.org/" + t["@id"]},
                     "geometry": {"type": f["geometry"]["type"], "coordinates": rounded(f["geometry"]["coordinates"])}})
    print(f"  {'trail':10} {len(features):4} read -> {len(kept):4} kept "
          f"(not lines {not_lines}, outside the park {outside}, duplicates {duplicates})")
    return kept


def save_geojson(name, features):
    lines = ",\n".join(json.dumps(f, ensure_ascii=False, separators=(",", ":")) for f in features)
    with open(os.path.join(GEOJSON, name + ".geojson"), "w", encoding="utf-8") as out:
        out.write('{"type":"FeatureCollection","features":[\n' + lines + "\n]}\n")


# ---------- step 2: convert ----------

def geojson_to_js():
    for file in sorted(os.listdir(GEOJSON)):
        if file.endswith(".geojson"):
            name = file[:-len(".geojson")]
            text = open(os.path.join(GEOJSON, file), encoding="utf-8").read().strip()
            with open(os.path.join(JS, name + ".js"), "w", encoding="utf-8") as out:
                out.write("var " + name + " = " + text + ";\n")
            print("  data/js/" + name + ".js")


if __name__ == "__main__":
    os.makedirs(GEOJSON, exist_ok=True)
    os.makedirs(JS, exist_ok=True)

    print("Step 1 - cleaning tools/raw -> data/geojson")
    park, park_feature = read_park()
    save_geojson("park", [{"type": "Feature",
                           "properties": {"name": park_feature["properties"].get("name", "Parco dell'Etna"),
                                          "osm": "https://www.openstreetmap.org/" + PARK_ID},
                           "geometry": {"type": park_feature["geometry"]["type"],
                                        "coordinates": rounded(park_feature["geometry"]["coordinates"])}}])
    save_geojson("huts", clean_points(read_raw("shelter.geojson"), park, "hut", hut_type))
    save_geojson("viewpoints", clean_points(read_raw("viewpoints.geojson"), park, "viewpoint", viewpoint_type)
                 + clean_points(read_raw("monuments.geojson"), park, "viewpoint", monument_type))
    save_geojson("craters_and_caves", clean_points(read_raw("caves.geojson"), park, "nature", nature_type))
    save_geojson("trails", clean_trails(read_raw("hiking.geojson"), park))
    # restricted.geojson and valledelbove.geojson are drawn by hand in geojson.io: they are not touched here

    print("Step 2 - converting data/geojson -> data/js")
    geojson_to_js()
