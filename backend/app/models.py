from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.sql import func
from .db import Base
from geoalchemy2 import Geometry

class Truck(Base):
    __tablename__="trucks"
    id=Column(Integer,primary_key=True)
    name=Column(String(120),nullable=False)
    capacity_tons=Column(Float,default=6.5)
    volume_yards=Column(Float,default=20)
    active=Column(Boolean,default=True)

class Driver(Base):
    __tablename__="drivers"
    id=Column(Integer,primary_key=True)
    name=Column(String(160),nullable=False)
    employee_no=Column(String(80))
    active=Column(Boolean,default=True)

class CollectionDay(Base):
    __tablename__="collection_days"
    id=Column(Integer,primary_key=True)
    name=Column(String(120),nullable=False)
    collection_date=Column(String(20))
    status=Column(String(40),default="planned")
    created_at=Column(DateTime(timezone=True),server_default=func.now())

class Assignment(Base):
    __tablename__="assignments"
    id=Column(Integer,primary_key=True)
    collection_day_id=Column(Integer,ForeignKey("collection_days.id"),nullable=False)
    truck_id=Column(Integer,ForeignKey("trucks.id"))
    driver_id=Column(Integer,ForeignKey("drivers.id"))
    status=Column(String(40),default="planned")
    progress_pct=Column(Float,default=0)
    planned_load=Column(Float,default=0)
    actual_load=Column(Float)
    eta_minutes=Column(Integer,default=0)
    current_lat=Column(Float)
    current_lon=Column(Float)
    updated_at=Column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())

class RouteSegment(Base):
    __tablename__="route_segments"
    id=Column(Integer,primary_key=True)
    assignment_id=Column(Integer,ForeignKey("assignments.id"),nullable=False)
    seq=Column(Integer,nullable=False)
    segment_id=Column(String(120))
    street_name=Column(String(200))
    start_lat=Column(Float); start_lon=Column(Float)
    end_lat=Column(Float); end_lon=Column(Float)
    geom=Column(Geometry("LINESTRING", srid=4326), nullable=True)
    demand_tons=Column(Float,default=0)
    service_minutes=Column(Integer,default=1)
    completed=Column(Boolean,default=False)
    blocked=Column(Boolean,default=False)

class GpsPosition(Base):
    __tablename__="gps_positions"
    id=Column(Integer,primary_key=True)
    assignment_id=Column(Integer,ForeignKey("assignments.id"),nullable=False)
    lat=Column(Float,nullable=False)
    lon=Column(Float,nullable=False)
    speed_kmh=Column(Float,default=0)
    accuracy_m=Column(Float,default=0)
    created_at=Column(DateTime(timezone=True),server_default=func.now())

class Incident(Base):
    __tablename__="incidents"
    id=Column(Integer,primary_key=True)
    assignment_id=Column(Integer,ForeignKey("assignments.id"),nullable=False)
    incident_type=Column(String(120),nullable=False)
    description=Column(Text)
    lat=Column(Float); lon=Column(Float)
    resolved=Column(Boolean,default=False)
    created_at=Column(DateTime(timezone=True),server_default=func.now())


class User(Base):
    __tablename__="users"
    id=Column(Integer,primary_key=True)
    username=Column(String(120),unique=True,nullable=False)
    password_hash=Column(String(255),nullable=False)
    role=Column(String(40),nullable=False,default="driver")
    driver_id=Column(Integer,ForeignKey("drivers.id"))
    active=Column(Boolean,default=True)


class DumpSite(Base):
    __tablename__="dump_sites"
    id=Column(Integer,primary_key=True)
    name=Column(String(160),nullable=False)
    lat=Column(Float,nullable=False)
    lon=Column(Float,nullable=False)
    geom=Column(Geometry("POINT", srid=4326), nullable=True)
    service_minutes=Column(Integer,default=25)
    active=Column(Boolean,default=True)


class CollectionZone(Base):
    __tablename__="collection_zones"
    id=Column(Integer,primary_key=True)
    name=Column(String(160),nullable=False)
    code=Column(String(80),unique=True)
    geom=Column(Geometry("POLYGON", srid=4326), nullable=False)
    active=Column(Boolean,default=True)
