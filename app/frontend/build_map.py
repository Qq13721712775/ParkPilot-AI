"""Build a compact illustrated-map layer from the public OpenStreetMap extract.
Usage: python build_map.py park.osm [project root]
The source bounding box and attribution are in README.md.
"""
from collections import defaultdict
import csv
import heapq
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

root = Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).resolve().parents[2]
data = root / "attractions"
def rows(file):
    with (data / file).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

rides = {int(r["ride_key"]): r for r in rows("Attractions.csv")}
points = {0: "1051269071", **{k:r["osm_approach_node"] for k,r in rides.items()}}
meters = {int(r["ride_key"]): r for r in rows("Walking_distances_m.csv")}
osm = ET.parse(sys.argv[1]).getroot()

def xy(lat,lon):
    return (round((float(lon)-7.71)*74016,2),round((48.27-float(lat))*111195,2))

nodes = {n.get("id"): xy(n.get("lat"),n.get("lon")) for n in osm.findall("node")}
edges = defaultdict(dict)
layers = defaultdict(list)
def path(ids):
    return "M"+" ".join("%d,%d"%tuple(map(round,nodes[i])) for i in ids)

for w in osm.findall("way"):
    tags = {t.get("k"):t.get("v") for t in w.findall("tag")}
    ids = [t.get("ref") for t in w.findall("nd")]
    road = tags.get("highway")
    if road in {"footway","path","steps","corridor","pedestrian"} and tags.get("access") not in {"private","no","emergency","permit"} and tags.get("foot") not in {"private","no"} and tags.get("oneway")!="yes" and tags.get("oneway:foot")!="yes" and tags.get("queue")!="yes" and tags.get("attraction")!="queue":
        # Allow plaza boundaries at the northern entrance to reach Voletarium.
        if tags.get("area")=="yes" and max(nodes[n][1] for n in ids)>170:
            continue
        for a,b in zip(ids,ids[1:]):
            edges[a][b] = edges[b][a] = math.dist(nodes[a],nodes[b])
    if not any(520<x<1140 and 25<y<1030 for x,y in map(nodes.get,ids)):
        continue
    if tags.get("natural")=="water" or tags.get("water"):
        layers["water"].append(path(ids))
    elif tags.get("waterway") in ("river","stream","canal"):
        layers["river"].append(path(ids))
    elif tags.get("natural") in ("wood","scrub") or tags.get("landuse") in ("forest","grass"):
        layers["grove"].append(path(ids))
    elif "building" in tags and len(ids)>3:
        layers["roofs"].append(path(ids))

def routes(start):
    dist = {start:0}
    prev = {}
    todo = [(0,start)]
    while todo:
        d,i = heapq.heappop(todo)
        if d>dist[i]:
            continue
        for j,weight in edges[i].items():
            if d+weight < dist.get(j,math.inf):
                prev[j] = i
                dist[j] = d+weight
                heapq.heappush(todo,(d+weight,j))
    return dist,prev

paths,delta = {},[]
for a,start in points.items():
    dist,prev = routes(start)
    for b,finish in points.items():
        if b<=a:
            continue
        if finish not in dist:
            print("unreachable",a,b)
            continue
        delta.append((round(dist[finish]-float(meters[a][str(b)]),1),a,b))
        p = [finish]
        while p[-1]!=start:
            p.append(prev[p[-1]])
        paths[f"{a}-{b}"]=p[::-1]
print("Routes",len(paths),"differences above 2 m",sum(abs(d)>2 for d,a,b in delta))

if len(paths)!=len(points)*(len(points)-1)//2 or any(abs(d)>2 for d,a,b in delta):
    raise ValueError("Check the walking network against the route matrix.")
used = sorted({n for p in paths.values() for n in p})
index = {n:i for i,n in enumerate(used)}
streets = {tuple(sorted((a,b))) for p in paths.values() for a,b in zip(p,p[1:])}
layers["walk"] = [path(pair) for pair in sorted(streets)]
def info(k,r):
    return dict(id=k, title=r["official_name"], area=r["area"], url=r["official_en"],
                location=xy(r["latitude"],r["longitude"]), seconds=int(r["ride_time_seconds"] or 0) or None,
                age=int(r["min_age_years"] or 0), height=int(r["min_height_cm"] or 0),
                max=int(r["max_height_cm"] or 0), adultAge=int(r["adult_if_under_age"] or 0),
                adultHeight=int(r["adult_if_under_cm"] or 0), seasonal=r["season_group"]=="seasonal",
                last=r["last_regular_date"])
result = dict(rides=[info(k,r) for k,r in rides.items()], gate=nodes[points[0]],
              layers={k:"".join(v) for k,v in layers.items()},
              points=[nodes[n] for n in used],paths={k:[index[n] for n in v] for k,v in paths.items()})
file = Path(__file__).parent / "src" / "park.json"
file.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
print(len(used),"walking nodes",file.stat().st_size,"bytes")
