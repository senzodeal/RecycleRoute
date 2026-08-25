import React,{useEffect,useState} from "react";
import {createRoot} from "react-dom/client";
import {MapContainer,TileLayer,Marker,Popup,Polyline} from "react-leaflet";
import "leaflet/dist/leaflet.css";
import "./style.css";

const API=import.meta.env.VITE_API_URL || "/api";
const demoSegments=[
 {segment_id:"S001",street_name:"Rue Alpha",start_lat:45.558,start_lon:-73.616,end_lat:45.561,end_lon:-73.616,demand_tons:.8,service_minutes:12,priority:2},
 {segment_id:"S002",street_name:"Rue Beta",start_lat:45.561,start_lon:-73.614,end_lat:45.558,end_lon:-73.614,demand_tons:.75,service_minutes:10,one_way:true,priority:2},
 {segment_id:"S003",street_name:"Rue Gamma",start_lat:45.558,start_lon:-73.612,end_lat:45.561,end_lon:-73.612,demand_tons:.9,service_minutes:11,priority:1},
 {segment_id:"S004",street_name:"Rue Delta",start_lat:45.561,start_lon:-73.610,end_lat:45.558,end_lon:-73.610,demand_tons:.85,service_minutes:14,one_way:true,priority:2}
];

function App(){
 const [token,setToken]=useState(localStorage.getItem("rrjwt")||"");
 const [routes,setRoutes]=useState([]);
 const [assignments,setAssignments]=useState([]);
 const [events,setEvents]=useState([]);
 const [notifications,setNotifications]=useState([]);
 const [loads,setLoads]=useState([]);
 const [dayReport,setDayReport]=useState(null);
 const [spatialStats,setSpatialStats]=useState(null);
 const [zones,setZones]=useState([]);
 const [login,setLogin]=useState({username:"superviseur",password:"demo123"});

 async function doLogin(){
   await fetch(`${API}/auth/bootstrap`,{method:"POST"});
   const r=await fetch(`${API}/auth/login`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(login)});
   if(!r.ok)return alert("Connexion refusée");
   const d=await r.json();localStorage.setItem("rrjwt",d.token);setToken(d.token);
 }
 const headers=token?{"Authorization":"Bearer "+token}:{};

 async function refreshSpatial(){
   const [s,z]=await Promise.all([
     fetch(`${API}/spatial/stats`,{headers}),
     fetch(`${API}/spatial/zones`,{headers})
   ]);
   if(s.ok)setSpatialStats(await s.json());
   if(z.ok)setZones(await z.json());
 }
 async function refreshLoads(){
   const dayId=assignments[0]?.collection_day_id;if(!dayId)return;
   const r=await fetch(`${API}/operations/load-status/${dayId}`,{headers});if(r.ok)setLoads(await r.json());
 }
 function downloadReport(ext){
   const dayId=assignments[0]?.collection_day_id;if(!dayId)return alert("Aucune journée active");
   fetch(`${API}/reports/day/${dayId}.${ext}`,{headers}).then(async r=>{
     if(!r.ok)return alert("Rapport indisponible");
     const b=await r.blob();const u=URL.createObjectURL(b);const a=document.createElement("a");
     a.href=u;a.download=`recycleroute_day_${dayId}.${ext}`;a.click();URL.revokeObjectURL(u);
   });
 }
 async function endDay(){
   const dayId=assignments[0]?.collection_day_id;if(!dayId)return alert("Aucune journée active");
   if(!confirm("Terminer la journée et générer le rapport ?"))return;
   const r=await fetch(`${API}/operations/end-day`,{method:"POST",headers:{...headers,"Content-Type":"application/json"},body:JSON.stringify({collection_day_id:dayId})});
   if(r.ok)setDayReport(await r.json());
 }
 async function refreshNotifications(){
   if(!token)return;
   const r=await fetch(`${API}/operations/notifications`,{headers});
   if(r.ok)setNotifications(await r.json());
 }
 async function refreshAssignments(){
   if(!token)return;
   const r=await fetch(`${API}/assignments`,{headers});if(r.ok)setAssignments(await r.json());
 }

 useEffect(()=>{
   if(!token)return;
   refreshAssignments();refreshNotifications();
   const ws=new WebSocket(API.replace(/^http/,"ws")+"/ws/live");
   ws.onmessage=e=>{try{setEvents(v=>[JSON.parse(e.data),...v].slice(0,30));refreshAssignments()}catch{}};
   return()=>ws.close();
 },[token]);

 async function truckFailure(id){
   if(!confirm("Déclarer ce camion en panne et redistribuer ses rues restantes ?"))return;
   const r=await fetch(`${API}/operations/truck-failure`,{method:"POST",headers:{...headers,"Content-Type":"application/json"},body:JSON.stringify({assignment_id:id,description:"Panne déclarée par le superviseur"})});
   const d=await r.json();alert(`${d.moved||0} tronçon(s) redistribué(s)`);refreshAssignments();
 }
async function reoptimizeDay(){
   const dayId=assignments[0]?.collection_day_id;
   if(!dayId)return alert("Aucune journée active");
   const r=await fetch(`${API}/operations/reoptimize`,{method:"POST",headers:{...headers,"Content-Type":"application/json"},
     body:JSON.stringify({collection_day_id:dayId,max_eta_minutes:360,capacity_tons:6.5})});
   const d=await r.json();alert(`${d.moves?.length||0} tronçon(s) déplacé(s)`);refreshAssignments();refreshNotifications();
 }
 async function runOptimize(){
   const payload={day_name:"Collecte test",collection_date:new Date().toISOString().slice(0,10),segments:demoSegments,truck_count:4,capacity_tons:6.5,depot_lat:45.56,depot_lon:-73.61,dump_lat:45.55,dump_lon:-73.60};
   const r=await fetch(`${API}/optimize`,{method:"POST",headers:{...headers,"Content-Type":"application/json"},body:JSON.stringify(payload)});
   if(!r.ok)return alert("Erreur optimisation");
   const d=await r.json();setRoutes(d.routes||[]);refreshAssignments();
 }

 if(!token)return <div className="login"><h2>RecycleRoute Supervisor</h2><input value={login.username} onChange={e=>setLogin({...login,username:e.target.value})}/><input type="password" value={login.password} onChange={e=>setLogin({...login,password:e.target.value})}/><button onClick={doLogin}>Connexion</button></div>;

 const lines=routes.flatMap(r=>r.segments.map(s=>[[s.start_lat,s.start_lon],[s.end_lat,s.end_lon]]));

 return <div className="app">
   <header><div><b>RecycleRoute</b><span>Supervisor v2.2</span></div><button onClick={runOptimize}>Optimiser</button></header>
   <main>
     <aside><h3>Opérations</h3><button onClick={runOptimize}>Calculer les routes</button><button onClick={refreshAssignments}>Actualiser</button><button onClick={reoptimizeDay}>Réoptimiser la journée</button><button onClick={refreshLoads}>Charges restantes</button><button onClick={endDay}>Rapport fin de journée</button><button onClick={refreshSpatial}>Stats PostGIS</button><button onClick={()=>downloadReport("pdf")}>Exporter PDF</button><button onClick={()=>downloadReport("xlsx")}>Exporter Excel</button>
       <hr/><h3>Affectations</h3>{assignments.map(a=><div className="mini" key={a.id}>#{a.id} · {a.status} · {a.progress_pct}% · ETA {a.eta_minutes||0} min {a.status!=="disabled"&&a.status!=="completed"?<button className="tinyDanger" onClick={()=>truckFailure(a.id)}>Panne</button>:null}</div>)}
     </aside>
     <section>
       <div className="cards"><article><strong>{assignments.length}</strong><span>Affectations</span></article><article><strong>{routes.length}</strong><span>Routes calculées</span></article><article><strong>{events.length}</strong><span>Événements live</span></article></div>
       <div className="grid">
         <div className="panel mapWrap"><MapContainer center={[45.56,-73.61]} zoom={13} style={{height:"520px",width:"100%"}}><TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/>{lines.map((l,i)=><Polyline key={i} positions={l}/>)}{assignments.filter(a=>a.current_lat&&a.current_lon).map(a=><Marker key={a.id} position={[a.current_lat,a.current_lon]}><Popup>Affectation #{a.id}<br/>{a.status} · {a.progress_pct}%</Popup></Marker>)}</MapContainer></div>
         <div className="panel">
         {spatialStats&&<div className="reportBox"><b>PostgreSQL + PostGIS</b><br/>Tronçons spatiaux: {spatialStats.segments}<br/>Réseau: {spatialStats.network_km} km<br/>Zones: {spatialStats.zones}<br/>Centres: {spatialStats.dump_sites}</div>}
         {zones.length>0&&<div><h3>Zones de collecte</h3>{zones.map(z=><div className="event" key={"z"+z.id}>{z.code} · {z.name} · {z.area_km2} km²</div>)}</div>}
         <h3>Charges</h3>{loads.map(x=><div className="event" key={"l"+x.assignment_id}>#{x.assignment_id} · reste {x.remaining_tons} t · collecté {x.actual_collected_tons} t · {x.progress_pct}%</div>)}
         {dayReport&&<div className="reportBox"><b>Rapport journée</b><br/>Routes: {dayReport.routes_completed}/{dayReport.routes}<br/>Prévu: {dayReport.planned_tons} t<br/>Réel: {dayReport.actual_tons} t<br/>Incidents: {dayReport.incidents}<br/>Complétion: {dayReport.completion_pct}%</div>}
         <h3>Événements</h3>{events.map((e,i)=><div className="event" key={i}>{e.type} — #{e.assignment_id||""}</div>)}
         <h3>Notifications</h3>{notifications.map((n,i)=><div className="event" key={"n"+i}>{n.type} — {n.message}</div>)}</div>
       </div>
     </section>
   </main>
 </div>
}
createRoot(document.getElementById("root")).render(<App/>);
