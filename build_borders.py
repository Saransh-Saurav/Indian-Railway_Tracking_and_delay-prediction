"""Build data/map_borders.json: India's outline and states, with the full official extent. Needs pyshp and shapely."""
import json
from io import BytesIO

import requests
import shapefile
import shapely
from shapely.geometry import mapping, shape

# DataMeet India community, CC BY 4.0. Includes all of Jammu & Kashmir, Ladakh and Arunachal Pradesh
SOURCE = "https://raw.githubusercontent.com/datameet/maps/master/States/Admin2"


def fetch(extension):
    reply = requests.get(f"{SOURCE}.{extension}", timeout=60)
    reply.raise_for_status()
    return BytesIO(reply.content)


def feature(kind, geometry, **properties):
    return {"type": "Feature", "properties": {"kind": kind, **properties}, "geometry": mapping(geometry)}


def main():
    reader = shapefile.Reader(shp=fetch("shp"), dbf=fetch("dbf"), shx=fetch("shx"))
    names = [record["ST_NM"] for record in reader.records()]
    states = [shape(s.__geo_interface__).buffer(0) for s in reader.shapes()]
    # Neighbours are simplified together, so no gaps appear between them
    states = shapely.set_precision(shapely.coverage_simplify(states, 0.01), 0.0001)
    # Growing and shrinking by about 2 km closes narrow river mouths, which would look like a white blob
    country = shapely.union_all(shapely.buffer(states, 0.02)).buffer(-0.02)

    features = [feature("country", shapely.set_precision(country.simplify(0.004), 0.0001).boundary)]
    features.append(feature("state", shapely.line_merge(shapely.union_all([s.boundary for s in states]))))  # shared borders once
    features += [feature("name", s.representative_point(), name=n) for n, s in zip(names, states)]
    text = json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":"))
    with open("data/map_borders.json", "w", encoding="utf-8") as f:
        f.write(text)
    print(f"{len(states)} states, {len(text) // 1024} KB")


if __name__ == "__main__":
    main()
