from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException, Header, UploadFile, File, Form
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse, Response
from typing import Optional, List
import io, csv
import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session
from sqlalchemy import select, text
from .optimizer import optimize
from .db import SessionLocal, engine, Base
from .models import Truck, Driver, CollectionDay, Assignment, RouteSegment, GpsPosition, Incident, User, DumpSite, CollectionZone
from .security import create_token, verify_password, hash_password, decode_token

Base.metadata.create_all(bind=engine)
api_router=APIRouter()

def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()

def current_user(authorization:str=Header(default=""), db:Session=Depends(get_db)):
    token=authorization.replace("Bearer ","")
    payload=decode_token(token)
    if not payload: raise HTTPException(401,"Unauthorized")
    user=db.scalar(select(User).where(User.username==payload["sub"],User.active==True))
    if not user: raise HTTPException(401,"Unauthorized")
    return user

class LoginIn(BaseModel):
    username:str
    password:str

class SegmentIn(BaseModel):
    segment_id:str
    street_name:str
    start_lat:float
    start_lon:float
    end_lat:float
    end_lon:float
    demand_tons:float=0.1
    service_minutes:int=3
    one_way:bool=False
    collection_side:str="both"
    truck_allowed:bool=True
    priority:int=3

class OptimizeIn(BaseModel):
    day_name:str="Collecte"
    collection_date:str=""
    segments:List[SegmentIn]
    truck_count:int=4
    capacity_tons:float=6.5
    depot_lat:float
    depot_lon:float
    dump_lat:float
    dump_lon:float
    dump_threshold_pct:float=85
    dump_minutes:int=25

class ProgressIn(BaseModel):
    assignment_id:int
    progress_pct:float=Field(ge=0,le=100)
    status:str
    lat:Optional[float]=None
    lon:Optional[float]=None
    speed_kmh:float=0

class IncidentIn(BaseModel):
    assignment_id:int
    incident_type:str
    description:str=""
    lat:Optional[float]=None
    lon:Optional[float]=None

@api_router.post("/auth/bootstrap")
def bootstrap(db:Session=Depends(get_db)):
    if db.scalar(select(User).where(User.username=="superviseur")):
        return {"ok":True,"existing":True}
    sup=User(username="superviseur",password_hash=hash_password("demo123"),role="supervisor")
    drv=Driver(name="Chauffeur 1",employee_no="CH001")
    db.add(drv);db.flush()
    usr=User(username="chauffeur1",password_hash=hash_password("demo123"),role="driver",driver_id=drv.id)
    for i in range(1,5): db.add(Truck(name=f"Camion {i}",capacity_tons=6.5,volume_yards=20))
    db.add_all([sup,usr])
    db.add_all([
      DumpSite(name="Centre principal",lat=45.5500,lon=-73.6000,service_minutes=25),
      DumpSite(name="Centre secondaire",lat=45.5750,lon=-73.5900,service_minutes=25)
    ])
    db.flush()
    db.execute(text("UPDATE dump_sites SET geom=ST_SetSRID(ST_MakePoint(lon,lat),4326) WHERE geom IS NULL"))
    db.commit()
    return {"ok":True,"existing":False}

@api_router.post("/auth/login")
def login(payload:LoginIn,db:Session=Depends(get_db)):
    user=db.scalar(select(User).where(User.username==payload.username,User.active==True))
    if not user or not verify_password(payload.password,user.password_hash):
        raise HTTPException(401,"Invalid credentials")
    return {"token":create_token(user.username,user.role),"role":user.role,"username":user.username}

@api_router.get("/dashboard")
def dashboard(user:User=Depends(current_user), db:Session=Depends(get_db)):
    active=db.scalars(select(Assignment).where(Assignment.status.in_(["planned","in_progress","incident"]))).all()
    return {"active_trucks":len(active),"routes_in_progress":sum(1 for a in active if a.status=="in_progress"),"alerts":[]}

@api_router.get("/assignments")
def assignments(user:User=Depends(current_user), db:Session=Depends(get_db)):
    q=select(Assignment)
    if user.role=="driver" and user.driver_id:
        q=q.where(Assignment.driver_id==user.driver_id)
    rows=db.scalars(q.order_by(Assignment.id.desc())).all()
    return [{
      "id":a.id,"collection_day_id":a.collection_day_id,"truck_id":a.truck_id,"driver_id":a.driver_id,
      "status":a.status,"progress_pct":a.progress_pct,"planned_load":a.planned_load,
      "actual_load":a.actual_load,"eta_minutes":a.eta_minutes,
      "current_lat":a.current_lat,"current_lon":a.current_lon
    } for a in rows]

@api_router.get("/assignments/{assignment_id}")
def assignment_detail(assignment_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Assignment,assignment_id)
    if not a: raise HTTPException(404,"Not found")
    segs=db.scalars(select(RouteSegment).where(RouteSegment.assignment_id==assignment_id).order_by(RouteSegment.seq)).all()
    return {"assignment":{"id":a.id,"status":a.status,"progress_pct":a.progress_pct,"planned_load":a.planned_load,"eta_minutes":a.eta_minutes},
            "segments":[{"id":s.id,"seq":s.seq,"street_name":s.street_name,"start_lat":s.start_lat,"start_lon":s.start_lon,"end_lat":s.end_lat,"end_lon":s.end_lon,"completed":s.completed,"blocked":s.blocked} for s in segs]}

@api_router.post("/optimize")
def optimize_routes(payload:OptimizeIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor": raise HTTPException(403,"Supervisor only")
    allowed=[s.model_dump() for s in payload.segments if s.truck_allowed]
    routes=optimize(allowed,payload.truck_count,payload.capacity_tons,
                    (payload.depot_lat,payload.depot_lon),(payload.dump_lat,payload.dump_lon),
                    payload.dump_threshold_pct,payload.dump_minutes)

    day=CollectionDay(name=payload.day_name,collection_date=payload.collection_date,status="planned")
    db.add(day);db.flush()
    trucks=db.scalars(select(Truck).where(Truck.active==True).order_by(Truck.id).limit(payload.truck_count)).all()
    drivers=db.scalars(select(Driver).where(Driver.active==True).order_by(Driver.id).limit(payload.truck_count)).all()

    for i,r in enumerate(routes):
        a=Assignment(collection_day_id=day.id,
                     truck_id=trucks[i].id if i<len(trucks) else None,
                     driver_id=drivers[i].id if i<len(drivers) else None,
                     status="planned",planned_load=r["total_load"],eta_minutes=r["estimated_minutes"])
        db.add(a);db.flush()
        for seq,s in enumerate(r["segments"],1):
            rs=RouteSegment(
                assignment_id=a.id,seq=seq,segment_id=s["segment_id"],street_name=s["street_name"],
                start_lat=s["start_lat"],start_lon=s["start_lon"],end_lat=s["end_lat"],end_lon=s["end_lon"],
                demand_tons=s.get("demand_tons",0),service_minutes=s.get("service_minutes",1)
            )
            db.add(rs);db.flush()
            db.execute(text("""
              UPDATE route_segments
              SET geom=ST_SetSRID(ST_MakeLine(ST_MakePoint(:slon,:slat),ST_MakePoint(:elon,:elat)),4326)
              WHERE id=:id
            """),{"slon":s["start_lon"],"slat":s["start_lat"],"elon":s["end_lon"],"elat":s["end_lat"],"id":rs.id})
        r["assignment_id"]=a.id
    db.commit()
    return {"ok":True,"day_id":day.id,"routes":routes}


class SegmentCompleteIn(BaseModel):
    segment_id:int

class TruckFailureIn(BaseModel):
    assignment_id:int
    description:str="Panne camion"

@api_router.get("/driver/today")
def driver_today(user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="driver" or not user.driver_id:
        raise HTTPException(403,"Driver only")
    a=db.scalar(select(Assignment).where(
        Assignment.driver_id==user.driver_id,
        Assignment.status.in_(["planned","in_progress","incident","dump"])
    ).order_by(Assignment.id.desc()))
    if not a:return {"assignment":None,"segments":[]}
    segs=db.scalars(select(RouteSegment).where(RouteSegment.assignment_id==a.id).order_by(RouteSegment.seq)).all()
    return {
      "assignment":{"id":a.id,"status":a.status,"progress_pct":a.progress_pct,
                    "planned_load":a.planned_load,"eta_minutes":a.eta_minutes,"truck_id":a.truck_id},
      "segments":[{"id":s.id,"seq":s.seq,"street_name":s.street_name,
                   "start_lat":s.start_lat,"start_lon":s.start_lon,
                   "end_lat":s.end_lat,"end_lon":s.end_lon,
                   "completed":s.completed,"blocked":s.blocked} for s in segs]
    }

@api_router.post("/driver/segment-complete")
async def segment_complete(payload:SegmentCompleteIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    s=db.get(RouteSegment,payload.segment_id)
    if not s:raise HTTPException(404,"Segment")
    a=db.get(Assignment,s.assignment_id)
    if user.role=="driver" and a.driver_id!=user.driver_id:raise HTTPException(403,"Not your route")
    s.completed=True
    allsegs=db.scalars(select(RouteSegment).where(RouteSegment.assignment_id==a.id)).all()
    done=sum(1 for x in allsegs if x.completed)
    a.progress_pct=round(done/max(1,len(allsegs))*100,1)
    if done==len(allsegs):a.status="completed"
    elif a.status=="planned":a.status="in_progress"
    db.commit()
    await manager.broadcast({"type":"segment_complete","assignment_id":a.id,"segment_id":s.id,
                             "progress_pct":a.progress_pct,"status":a.status})
    return {"ok":True,"progress_pct":a.progress_pct,"status":a.status}

@api_router.post("/operations/truck-failure")
async def truck_failure(payload:TruckFailureIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor":raise HTTPException(403,"Supervisor only")
    failed=db.get(Assignment,payload.assignment_id)
    if not failed:raise HTTPException(404,"Assignment")
    failed.status="disabled"
    db.add(Incident(assignment_id=failed.id,incident_type="truck_failure",description=payload.description))
    remaining=db.scalars(select(RouteSegment).where(
        RouteSegment.assignment_id==failed.id,
        RouteSegment.completed==False,
        RouteSegment.blocked==False
    ).order_by(RouteSegment.seq)).all()
    active=db.scalars(select(Assignment).where(
        Assignment.collection_day_id==failed.collection_day_id,
        Assignment.id!=failed.id,
        Assignment.status.in_(["planned","in_progress","dump"])
    )).all()
    moves=[]
    if active:
        for seg in remaining:
            target=min(active,key=lambda x:(x.eta_minutes or 0))
            maxseq=db.scalars(select(RouteSegment.seq).where(RouteSegment.assignment_id==target.id)).all()
            seg.assignment_id=target.id
            seg.seq=(max(maxseq) if maxseq else 0)+1
            target.eta_minutes=(target.eta_minutes or 0)+(seg.service_minutes or 0)+3
            moves.append({"segment_id":seg.id,"street_name":seg.street_name,
                          "from_assignment":failed.id,"to_assignment":target.id})
    db.commit()
    await manager.broadcast({"type":"truck_failure","assignment_id":failed.id,"moves":moves})
    return {"ok":True,"moved":len(moves),"moves":moves}

@api_router.get("/operations/live")
def operations_live(user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor":raise HTTPException(403,"Supervisor only")
    rows=db.scalars(select(Assignment).where(
        Assignment.status.in_(["planned","in_progress","incident","dump","disabled"])
    ).order_by(Assignment.id.desc())).all()
    return [{"id":a.id,"truck_id":a.truck_id,"driver_id":a.driver_id,"status":a.status,
             "progress_pct":a.progress_pct,"eta_minutes":a.eta_minutes,
             "lat":a.current_lat,"lon":a.current_lon,"collection_day_id":a.collection_day_id} for a in rows]



class PauseIn(BaseModel):
    assignment_id:int
    paused:bool=True

class DumpIn(BaseModel):
    assignment_id:int
    action:str="start"  # start / complete
    actual_load:Optional[float]=None

class ReoptimizeIn(BaseModel):
    collection_day_id:int
    max_eta_minutes:int=360
    capacity_tons:float=6.5

@api_router.post("/driver/pause")
async def driver_pause(payload:PauseIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Assignment,payload.assignment_id)
    if not a:raise HTTPException(404,"Assignment")
    if user.role=="driver" and a.driver_id!=user.driver_id:raise HTTPException(403,"Not your route")
    a.status="paused" if payload.paused else "in_progress"
    db.commit()
    await manager.broadcast({"type":"pause","assignment_id":a.id,"status":a.status})
    return {"ok":True,"status":a.status}

@api_router.post("/driver/dump")
async def driver_dump(payload:DumpIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Assignment,payload.assignment_id)
    if not a:raise HTTPException(404,"Assignment")
    if user.role=="driver" and a.driver_id!=user.driver_id:raise HTTPException(403,"Not your route")
    if payload.action=="start":
        a.status="dump"
    elif payload.action=="complete":
        a.status="in_progress"
        if payload.actual_load is not None:
            a.actual_load=(a.actual_load or 0)+payload.actual_load
    else:
        raise HTTPException(400,"Invalid action")
    db.commit()
    await manager.broadcast({"type":"dump","assignment_id":a.id,"status":a.status,"actual_load":a.actual_load})
    return {"ok":True,"status":a.status,"actual_load":a.actual_load}

@api_router.post("/operations/reoptimize")
async def reoptimize(payload:ReoptimizeIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor":raise HTTPException(403,"Supervisor only")
    assignments=db.scalars(select(Assignment).where(
        Assignment.collection_day_id==payload.collection_day_id,
        Assignment.status.in_(["planned","in_progress","paused","dump","incident"])
    )).all()
    if not assignments:return {"ok":False,"reason":"no_assignments"}

    # collect remaining work
    remaining=[]
    for a in assignments:
        segs=db.scalars(select(RouteSegment).where(
            RouteSegment.assignment_id==a.id,
            RouteSegment.completed==False,
            RouteSegment.blocked==False
        )).all()
        for s in segs:
            remaining.append((s,a.id))

    # estimate current load/time and balance to the lightest assignment
    stats={a.id:{
        "assignment":a,
        "eta":a.eta_minutes or 0,
        "load":sum((s.demand_tons or 0) for s in db.scalars(select(RouteSegment).where(
            RouteSegment.assignment_id==a.id,
            RouteSegment.completed==False,
            RouteSegment.blocked==False
        )).all())
    } for a in assignments}

    # Sort larger segments first
    movable=sorted(remaining,key=lambda x:(x[0].service_minutes or 0),reverse=True)
    moves=[]
    for seg,old_id in movable:
        best=min(stats.values(),key=lambda x:(x["eta"],x["load"]))
        if best["assignment"].id==old_id:
            continue
        projected_eta=best["eta"]+(seg.service_minutes or 0)+3
        projected_load=best["load"]+(seg.demand_tons or 0)
        if projected_eta<=payload.max_eta_minutes and projected_load<=payload.capacity_tons:
            maxseq=db.scalars(select(RouteSegment.seq).where(RouteSegment.assignment_id==best["assignment"].id)).all()
            seg.assignment_id=best["assignment"].id
            seg.seq=(max(maxseq) if maxseq else 0)+1
            stats[old_id]["eta"]=max(0,stats[old_id]["eta"]-(seg.service_minutes or 0))
            stats[old_id]["load"]=max(0,stats[old_id]["load"]-(seg.demand_tons or 0))
            best["eta"]=projected_eta
            best["load"]=projected_load
            moves.append({"segment_id":seg.id,"street_name":seg.street_name,
                          "from_assignment":old_id,"to_assignment":best["assignment"].id})

    for aid,st in stats.items():
        st["assignment"].eta_minutes=round(st["eta"])
    db.commit()
    await manager.broadcast({"type":"reoptimized","collection_day_id":payload.collection_day_id,"moves":moves})
    return {"ok":True,"moves":moves,"assignments":[
        {"assignment_id":aid,"eta_minutes":round(st["eta"]),"remaining_load":round(st["load"],2)}
        for aid,st in stats.items()
    ]}

@api_router.get("/operations/notifications")
def notifications(user:User=Depends(current_user),db:Session=Depends(get_db)):
    # Prototype notification feed generated from incident/assignment state
    items=[]
    if user.role=="supervisor":
        incidents=db.scalars(select(Incident).where(Incident.resolved==False).order_by(Incident.id.desc())).all()
        for i in incidents:
            items.append({"type":"incident","assignment_id":i.assignment_id,"message":f"{i.incident_type}: {i.description or ''}"})
        delayed=db.scalars(select(Assignment).where(Assignment.eta_minutes>360)).all()
        for a in delayed:
            items.append({"type":"delay","assignment_id":a.id,"message":f"ETA élevée: {a.eta_minutes} min"})
    else:
        routes=db.scalars(select(Assignment).where(Assignment.driver_id==user.driver_id,
                                                   Assignment.status.in_(["planned","in_progress","dump","paused"]))).all()
        for a in routes:
            items.append({"type":"route","assignment_id":a.id,"message":f"Statut: {a.status} · ETA {a.eta_minutes or 0} min"})
    return items



class DumpSiteIn(BaseModel):
    name:str
    lat:float
    lon:float
    service_minutes:int=25
    active:bool=True

class EndDayIn(BaseModel):
    collection_day_id:int


@api_router.get("/dump-sites")
def dump_sites(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(DumpSite).where(DumpSite.active==True).order_by(DumpSite.id)).all()
    return [{"id":x.id,"name":x.name,"lat":x.lat,"lon":x.lon,"service_minutes":x.service_minutes,"active":x.active} for x in rows]

@api_router.post("/dump-sites")
def create_dump_site(payload:DumpSiteIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor": raise HTTPException(403,"Supervisor only")
    site=DumpSite(name=payload.name,lat=payload.lat,lon=payload.lon,service_minutes=payload.service_minutes,active=payload.active)
    db.add(site);db.flush()
    db.execute(text("UPDATE dump_sites SET geom=ST_SetSRID(ST_MakePoint(:lon,:lat),4326) WHERE id=:id"),
               {"lon":payload.lon,"lat":payload.lat,"id":site.id})
    db.commit()
    return {"ok":True,"id":site.id}

@api_router.get("/driver/recommended-dump/{assignment_id}")
def recommended_dump(assignment_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Assignment,assignment_id)
    if not a: raise HTTPException(404,"Assignment")
    if user.role=="driver" and a.driver_id!=user.driver_id: raise HTTPException(403,"Not your route")
    lat=a.current_lat or 45.56; lon=a.current_lon or -73.61
    row=db.execute(text("""
      SELECT id,name,lat,lon,service_minutes,
             ST_DistanceSphere(geom, ST_SetSRID(ST_MakePoint(:lon,:lat),4326)) AS meters
      FROM dump_sites
      WHERE active=TRUE
      ORDER BY geom <-> ST_SetSRID(ST_MakePoint(:lon,:lat),4326)
      LIMIT 1
    """),{"lon":lon,"lat":lat}).mappings().first()
    if not row: raise HTTPException(404,"No dump site")
    return {"recommended":dict(row),"reason":"centre actif le plus proche selon PostGIS"}

@api_router.get("/operations/load-status/{collection_day_id}")
def load_status(collection_day_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor":raise HTTPException(403,"Supervisor only")
    rows=db.scalars(select(Assignment).where(Assignment.collection_day_id==collection_day_id)).all()
    result=[]
    for a in rows:
        pending=db.scalars(select(RouteSegment).where(
            RouteSegment.assignment_id==a.id,RouteSegment.completed==False,RouteSegment.blocked==False)).all()
        remaining=round(sum((s.demand_tons or 0) for s in pending),2)
        result.append({"assignment_id":a.id,"truck_id":a.truck_id,"status":a.status,
                       "remaining_tons":remaining,"actual_collected_tons":round(a.actual_load or 0,2),
                       "eta_minutes":a.eta_minutes or 0,"progress_pct":a.progress_pct})
    return result

@api_router.post("/operations/end-day")
def end_day(payload:EndDayIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor":raise HTTPException(403,"Supervisor only")
    day=db.get(CollectionDay,payload.collection_day_id)
    if not day:raise HTTPException(404,"Day")
    assignments=db.scalars(select(Assignment).where(Assignment.collection_day_id==day.id)).all()
    incidents=db.scalars(select(Incident).join(Assignment,Incident.assignment_id==Assignment.id).where(
        Assignment.collection_day_id==day.id)).all()
    total_planned=round(sum((a.planned_load or 0) for a in assignments),2)
    total_actual=round(sum((a.actual_load or 0) for a in assignments),2)
    completed=sum(1 for a in assignments if a.status=="completed")
    day.status="completed";db.commit()
    return {"day_id":day.id,"day_name":day.name,"collection_date":day.collection_date,
            "routes":len(assignments),"routes_completed":completed,
            "planned_tons":total_planned,"actual_tons":total_actual,
            "incidents":len(incidents),
            "completion_pct":round(completed/max(1,len(assignments))*100,1)}

@api_router.get("/reports/day/{day_id}.xlsx")
def export_day_excel(day_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor": raise HTTPException(403,"Supervisor only")
    day=db.get(CollectionDay,day_id)
    if not day: raise HTTPException(404,"Day")
    assignments=db.scalars(select(Assignment).where(Assignment.collection_day_id==day_id)).all()
    rows=[]
    for a in assignments:
        rows.append({"Affectation":a.id,"Camion":a.truck_id,"Chauffeur":a.driver_id,"Statut":a.status,
                     "Progression %":a.progress_pct,"Charge prévue t":a.planned_load,
                     "Charge réelle t":a.actual_load,"ETA min":a.eta_minutes})
    bio=io.BytesIO()
    with pd.ExcelWriter(bio,engine="openpyxl") as writer:
        pd.DataFrame(rows).to_excel(writer,index=False,sheet_name="Journée")
    bio.seek(0)
    return StreamingResponse(bio,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition":f'attachment; filename="recycleroute_day_{day_id}.xlsx"'})

@api_router.get("/reports/day/{day_id}.pdf")
def export_day_pdf(day_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor": raise HTTPException(403,"Supervisor only")
    day=db.get(CollectionDay,day_id)
    if not day: raise HTTPException(404,"Day")
    assignments=db.scalars(select(Assignment).where(Assignment.collection_day_id==day_id)).all()
    bio=io.BytesIO()
    c=canvas.Canvas(bio,pagesize=letter)
    y=760
    c.setFont("Helvetica-Bold",16);c.drawString(50,y,f"RecycleRoute - Rapport {day.name}");y-=24
    c.setFont("Helvetica",10);c.drawString(50,y,f"Date: {day.collection_date or ''}");y-=22
    for a in assignments:
        c.drawString(50,y,f"Affectation #{a.id} | Camion {a.truck_id} | Statut {a.status} | {a.progress_pct}% | prévu {a.planned_load or 0} t | réel {a.actual_load or 0} t")
        y-=18
        if y<70:
            c.showPage();y=760
    c.save();bio.seek(0)
    return StreamingResponse(bio,media_type="application/pdf",
                             headers={"Content-Disposition":f'attachment; filename="recycleroute_day_{day_id}.pdf"'})



class ZoneIn(BaseModel):
    name:str
    code:str
    coordinates:List[List[float]]  # [[lon,lat],...]

@api_router.post("/spatial/import-csv")
async def import_segments_csv(file:UploadFile=File(...),user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor": raise HTTPException(403,"Supervisor only")
    text_data=(await file.read()).decode("utf-8-sig")
    reader=csv.DictReader(io.StringIO(text_data))
    imported=0
    for row in reader:
        try:
            slat=float(row["start_lat"]); slon=float(row["start_lon"])
            elat=float(row["end_lat"]); elon=float(row["end_lon"])
        except Exception:
            continue
        rs=RouteSegment(
            assignment_id=int(row.get("assignment_id") or 0),
            seq=int(row.get("seq") or imported+1),
            segment_id=row.get("segment_id") or f"IMP{imported+1:06d}",
            street_name=row.get("street_name") or "Sans nom",
            start_lat=slat,start_lon=slon,end_lat=elat,end_lon=elon,
            demand_tons=float(row.get("demand_tons") or 0),
            service_minutes=int(float(row.get("service_minutes") or 1)),
            completed=False,blocked=False
        )
        # Assignment 0 is not valid in production; this importer is best used with assignment_id column.
        if rs.assignment_id<=0:
            continue
        db.add(rs);db.flush()
        db.execute(text("""
          UPDATE route_segments
          SET geom=ST_SetSRID(ST_MakeLine(ST_MakePoint(:slon,:slat),ST_MakePoint(:elon,:elat)),4326)
          WHERE id=:id
        """),{"slon":slon,"slat":slat,"elon":elon,"elat":elat,"id":rs.id})
        imported+=1
    db.commit()
    return {"ok":True,"imported":imported}

@api_router.post("/spatial/import-geojson")
async def import_geojson(file:UploadFile=File(...),assignment_id:int=Form(...),
                         user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor": raise HTTPException(403,"Supervisor only")
    data=json.loads((await file.read()).decode("utf-8"))
    imported=0
    seqmax=db.scalars(select(RouteSegment.seq).where(RouteSegment.assignment_id==assignment_id)).all()
    seq=(max(seqmax) if seqmax else 0)+1
    for i,f in enumerate(data.get("features",[]),1):
        g=f.get("geometry",{})
        if g.get("type")!="LineString" or len(g.get("coordinates",[]))<2:
            continue
        props=f.get("properties",{})
        coords=g["coordinates"]
        a,b=coords[0],coords[-1]
        rs=RouteSegment(
            assignment_id=assignment_id,seq=seq,
            segment_id=str(props.get("segment_id",f"GJ{i:05d}")),
            street_name=str(props.get("street_name",props.get("name",f"Tronçon {i}"))),
            start_lat=float(a[1]),start_lon=float(a[0]),end_lat=float(b[1]),end_lon=float(b[0]),
            demand_tons=float(props.get("demand_tons",0.1)),
            service_minutes=int(props.get("service_minutes",3))
        )
        db.add(rs);db.flush()
        # Preserve complete polyline geometry in PostGIS.
        wkt="LINESTRING("+",".join(f"{float(p[0])} {float(p[1])}" for p in coords)+")"
        db.execute(text("UPDATE route_segments SET geom=ST_GeomFromText(:wkt,4326) WHERE id=:id"),
                   {"wkt":wkt,"id":rs.id})
        imported+=1;seq+=1
    db.commit()
    return {"ok":True,"imported":imported,"assignment_id":assignment_id}

@api_router.post("/spatial/zones")
def create_zone(payload:ZoneIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!="supervisor": raise HTTPException(403,"Supervisor only")
    pts=payload.coordinates[:]
    if len(pts)<3: raise HTTPException(400,"Polygon needs at least 3 points")
    if pts[0]!=pts[-1]: pts.append(pts[0])
    wkt="POLYGON(("+",".join(f"{float(p[0])} {float(p[1])}" for p in pts)+"))"
    zone=CollectionZone(name=payload.name,code=payload.code,geom=f"SRID=4326;{wkt}",active=True)
    db.add(zone);db.commit();db.refresh(zone)
    return {"ok":True,"id":zone.id}

@api_router.get("/spatial/zones")
def list_zones(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.execute(text("""
      SELECT id,name,code,active,ST_AsGeoJSON(geom) geojson,
             ST_Area(geom::geography)/1000000.0 area_km2
      FROM collection_zones ORDER BY id
    """)).mappings().all()
    return [{"id":r["id"],"name":r["name"],"code":r["code"],"active":r["active"],
             "geojson":json.loads(r["geojson"]),"area_km2":round(r["area_km2"],3)} for r in rows]

@api_router.get("/spatial/zones/{zone_id}/segments")
def zone_segments(zone_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.execute(text("""
      SELECT rs.id,rs.assignment_id,rs.seq,rs.segment_id,rs.street_name,
             rs.demand_tons,rs.service_minutes,ST_AsGeoJSON(rs.geom) geojson
      FROM route_segments rs
      JOIN collection_zones z ON z.id=:zone_id
      WHERE rs.geom IS NOT NULL AND ST_Intersects(rs.geom,z.geom)
      ORDER BY rs.assignment_id,rs.seq
    """),{"zone_id":zone_id}).mappings().all()
    return [{"id":r["id"],"assignment_id":r["assignment_id"],"seq":r["seq"],
             "segment_id":r["segment_id"],"street_name":r["street_name"],
             "demand_tons":r["demand_tons"],"service_minutes":r["service_minutes"],
             "geojson":json.loads(r["geojson"])} for r in rows]

@api_router.get("/spatial/nearest-segments")
def nearest_segments(lat:float,lon:float,limit:int=10,user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.execute(text("""
      SELECT id,street_name,assignment_id,
             ST_DistanceSphere(geom,ST_SetSRID(ST_MakePoint(:lon,:lat),4326)) meters
      FROM route_segments
      WHERE geom IS NOT NULL AND completed=FALSE AND blocked=FALSE
      ORDER BY geom <-> ST_SetSRID(ST_MakePoint(:lon,:lat),4326)
      LIMIT :limit
    """),{"lat":lat,"lon":lon,"limit":max(1,min(limit,100))}).mappings().all()
    return [{"id":r["id"],"street_name":r["street_name"],"assignment_id":r["assignment_id"],
             "distance_m":round(r["meters"],1)} for r in rows]

@api_router.get("/spatial/stats")
def spatial_stats(user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=db.execute(text("""
      SELECT
        (SELECT COUNT(*) FROM route_segments WHERE geom IS NOT NULL) segment_count,
        (SELECT COUNT(*) FROM collection_zones WHERE active=TRUE) zone_count,
        (SELECT COUNT(*) FROM dump_sites WHERE active=TRUE) dump_count,
        (SELECT COALESCE(SUM(ST_Length(geom::geography)),0)/1000.0 FROM route_segments WHERE geom IS NOT NULL) network_km
    """)).mappings().first()
    return {"segments":row["segment_count"],"zones":row["zone_count"],"dump_sites":row["dump_count"],
            "network_km":round(row["network_km"],2)}


class ConnectionManager:
    def __init__(self): self.active=[]
    async def connect(self,ws:WebSocket):
        await ws.accept();self.active.append(ws)
    def disconnect(self,ws:WebSocket):
        if ws in self.active:self.active.remove(ws)
    async def broadcast(self,message:dict):
        dead=[]
        for ws in self.active:
            try: await ws.send_json(message)
            except Exception: dead.append(ws)
        for ws in dead:self.disconnect(ws)

manager=ConnectionManager()

@api_router.post("/progress")
async def progress(payload:ProgressIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Assignment,payload.assignment_id)
    if not a: raise HTTPException(404,"Assignment")
    a.progress_pct=payload.progress_pct;a.status=payload.status
    if payload.lat is not None and payload.lon is not None:
        a.current_lat=payload.lat;a.current_lon=payload.lon
        db.add(GpsPosition(assignment_id=a.id,lat=payload.lat,lon=payload.lon,speed_kmh=payload.speed_kmh))
    db.commit()
    event={"type":"progress","assignment_id":a.id,"progress_pct":a.progress_pct,"status":a.status,"lat":a.current_lat,"lon":a.current_lon}
    await manager.broadcast(event)
    return {"ok":True}

@api_router.post("/incident")
async def incident(payload:IncidentIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=db.get(Assignment,payload.assignment_id)
    if not a: raise HTTPException(404,"Assignment")
    db.add(Incident(assignment_id=a.id,incident_type=payload.incident_type,description=payload.description,lat=payload.lat,lon=payload.lon))
    a.status="incident";db.commit()
    await manager.broadcast({"type":"incident",**payload.model_dump()})
    return {"ok":True}

@api_router.websocket("/ws/live")
async def live_ws(ws:WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)
