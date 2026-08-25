import math
from typing import List, Dict, Tuple

def haversine(a:Tuple[float,float], b:Tuple[float,float]) -> float:
    R=6371.0
    lat1,lon1,lat2,lon2=map(math.radians,[a[0],a[1],b[0],b[1]])
    dlat=lat2-lat1; dlon=lon2-lon1
    h=math.sin(dlat/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return 2*R*math.asin(math.sqrt(h))

def assign_segments(segments:List[Dict], truck_count:int, depot:Tuple[float,float]):
    routes=[{"truck_index":i,"segments":[],"load":0.0,"service":0} for i in range(truck_count)]
    def angle(s):
        ml=(s["start_lat"]+s["end_lat"])/2
        mn=(s["start_lon"]+s["end_lon"])/2
        return math.atan2(ml-depot[0],mn-depot[1])

    for s in sorted(segments,key=lambda x:(angle(x),x.get("priority",3))):
        r=min(routes,key=lambda x:(x["service"],x["load"],len(x["segments"])))
        r["segments"].append(dict(s))
        r["load"]+=float(s.get("demand_tons",0))
        r["service"]+=int(s.get("service_minutes",1))
    return routes

def order_segments(segments:List[Dict], start:Tuple[float,float]):
    remaining=[dict(s) for s in segments]
    ordered=[]
    cur=start
    while remaining:
        best=None; best_score=10**9; reverse=False
        for s in remaining:
            d1=haversine(cur,(s["start_lat"],s["start_lon"]))
            d2=haversine(cur,(s["end_lat"],s["end_lon"]))
            rev=(not bool(s.get("one_way",False)) and d2<d1)
            score=(d2 if rev else d1)-((4-int(s.get("priority",3)))*0.15)
            if score<best_score:
                best=s;best_score=score;reverse=rev
        s=dict(best)
        if reverse:
            s["start_lat"],s["end_lat"]=s["end_lat"],s["start_lat"]
            s["start_lon"],s["end_lon"]=s["end_lon"],s["start_lon"]
        s["reversed"]=reverse
        ordered.append(s)
        cur=(s["end_lat"],s["end_lon"])
        remaining=[x for x in remaining if x.get("segment_id")!=s.get("segment_id")]
    return ordered

def split_trips(segments:List[Dict], capacity_tons:float, threshold_pct:float):
    trips=[];cur=[];load=0.0
    limit=capacity_tons*(threshold_pct/100.0)
    for s in segments:
        demand=float(s.get("demand_tons",0))
        if cur and load+demand>limit:
            trips.append({"segments":cur,"load":round(load,3)})
            cur=[];load=0.0
        cur.append(s);load+=demand
    if cur:
        trips.append({"segments":cur,"load":round(load,3)})
    return trips

def estimate_route(ordered:List[Dict], depot:Tuple[float,float], dump:Tuple[float,float], dump_minutes:int):
    cur=depot; total_km=0.0; total_min=0
    for s in ordered:
        total_km += haversine(cur,(s["start_lat"],s["start_lon"]))*1.25
        total_km += haversine((s["start_lat"],s["start_lon"]),(s["end_lat"],s["end_lon"]))
        total_min += int(s.get("service_minutes",1))
        cur=(s["end_lat"],s["end_lon"])
    total_km += haversine(cur,dump)*1.25
    total_min += int(total_km/22*60) + dump_minutes
    return round(total_km,2), total_min

def optimize(segments:List[Dict], truck_count:int, capacity_tons:float, depot:Tuple[float,float],
             dump:Tuple[float,float], dump_threshold_pct:float=85, dump_minutes:int=25):
    base=assign_segments(segments,truck_count,depot)
    result=[]
    for r in base:
        ordered=order_segments(r["segments"],depot)
        trips=split_trips(ordered,capacity_tons,dump_threshold_pct)
        km,mins=estimate_route(ordered,depot,dump,dump_minutes)
        result.append({
            "truck":r["truck_index"]+1,
            "segments":ordered,
            "trips":trips,
            "total_load":round(sum(float(x.get("demand_tons",0)) for x in ordered),3),
            "distance_km":km,
            "estimated_minutes":mins,
            "trip_count":len(trips)
        })
    return result
