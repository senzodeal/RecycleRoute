import React,{useEffect,useRef,useState} from "react";
import {SafeAreaView,View,Text,TouchableOpacity,TextInput,StyleSheet,ScrollView,Alert,Linking} from "react-native";
import * as Location from "expo-location";

const API="http://YOUR_SERVER_IP:8000/api";

export default function App(){
 const [token,setToken]=useState("");
 const [username,setUsername]=useState("chauffeur1");
 const [password,setPassword]=useState("demo123");
 const [route,setRoute]=useState(null);
 const [position,setPosition]=useState(null);
 const [dumpSite,setDumpSite]=useState(null);
 const timer=useRef(null);

 async function login(){
   await fetch(`${API}/auth/bootstrap`,{method:"POST"});
   const r=await fetch(`${API}/auth/login`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({username,password})});
   if(!r.ok)return Alert.alert("Connexion","Refusée");
   const d=await r.json();setToken(d.token);
 }
 async function loadRoute(t=token){
   const r=await fetch(`${API}/driver/today`,{headers:{"Authorization":"Bearer "+t}});
   if(r.ok)setRoute(await r.json());
 }
 useEffect(()=>{if(token)loadRoute();return()=>{if(timer.current)clearInterval(timer.current)}},[token]);

 async function startTracking(){
   await sendProgress("in_progress");
   if(timer.current)clearInterval(timer.current);
   timer.current=setInterval(async()=>{
     if(!route?.assignment)return;
     const c=await locate();
     if(!c)return;
     await fetch(`${API}/progress`,{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},
       body:JSON.stringify({assignment_id:route.assignment.id,progress_pct:route.assignment.progress_pct,status:"in_progress",
       lat:c.latitude,lon:c.longitude,speed_kmh:(c.speed||0)*3.6})});
   },30000);
   Alert.alert("GPS","Suivi périodique activé toutes les 30 secondes.");
 }

 async function pauseRoute(paused){
   if(!route?.assignment)return;
   await fetch(`${API}/driver/pause`,{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},
     body:JSON.stringify({assignment_id:route.assignment.id,paused})});
   loadRoute();
 }

 async function recommendDump(){
   if(!route?.assignment)return;
   const r=await fetch(`${API}/driver/recommended-dump/${route.assignment.id}`,{headers:{"Authorization":"Bearer "+token}});
   if(r.ok){const d=await r.json();setDumpSite(d.recommended)}
 }
 function navigateDump(){
   if(!dumpSite)return;
   Linking.openURL(`https://www.google.com/maps/dir/?api=1&destination=${dumpSite.lat},${dumpSite.lon}&travelmode=driving`);
 }
 async function dump(action){
   if(!route?.assignment)return;
   let body={assignment_id:route.assignment.id,action};
   if(action==="complete")body.actual_load=0;
   await fetch(`${API}/driver/dump`,{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},body:JSON.stringify(body)});
   loadRoute();
 }

 async function locate(){
   const {status}=await Location.requestForegroundPermissionsAsync();
   if(status!=="granted")return null;
   const p=await Location.getCurrentPositionAsync({});setPosition(p.coords);return p.coords;
 }
 async function sendProgress(status){
   if(!route?.assignment)return;
   const c=await locate();
   await fetch(`${API}/progress`,{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},
     body:JSON.stringify({assignment_id:route.assignment.id,progress_pct:route.assignment.progress_pct,status,
       lat:c?.latitude,lon:c?.longitude,speed_kmh:(c?.speed||0)*3.6})});
   loadRoute();
 }
 async function complete(id){
   await fetch(`${API}/driver/segment-complete`,{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},
     body:JSON.stringify({segment_id:id})});
   loadRoute();
 }
 async function incident(){
   if(!route?.assignment)return;
   const c=await locate();
   await fetch(`${API}/incident`,{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},
     body:JSON.stringify({assignment_id:route.assignment.id,incident_type:"terrain",description:"Incident chauffeur",lat:c?.latitude,lon:c?.longitude})});
   loadRoute();
 }
 function navigate(seg){
   const url=`https://www.google.com/maps/dir/?api=1&destination=${seg.start_lat},${seg.start_lon}&travelmode=driving`;
   Linking.openURL(url);
 }

 if(!token)return <SafeAreaView style={styles.root}><View style={styles.login}>
   <Text style={styles.brand}>RecycleRoute</Text><Text style={styles.sub}>Chauffeur v2.3</Text>
   <TextInput style={styles.input} value={username} onChangeText={setUsername}/>
   <TextInput style={styles.input} value={password} secureTextEntry onChangeText={setPassword}/>
   <TouchableOpacity style={styles.primary} onPress={login}><Text style={styles.btn}>CONNEXION</Text></TouchableOpacity>
 </View></SafeAreaView>;

 const pending=route?.segments?.filter(s=>!s.completed&&!s.blocked)||[];
 const next=pending[0];

 return <SafeAreaView style={styles.root}><ScrollView contentContainerStyle={styles.wrap}>
   <Text style={styles.brand}>RecycleRoute</Text><Text style={styles.sub}>Tournée chauffeur v2.3</Text>
   {route?.assignment?<>
     <View style={styles.card}><Text style={styles.title}>Affectation #{route.assignment.id}</Text>
       <Text>Statut : {route.assignment.status}</Text><Text>Progression : {route.assignment.progress_pct}%</Text>
       <Text>ETA : {route.assignment.eta_minutes||0} min</Text>
       <Text>GPS : {position?`${position.latitude.toFixed(5)}, ${position.longitude.toFixed(5)}`:"—"}</Text>
     </View>
     {next&&<View style={styles.next}><Text style={styles.smallWhite}>PROCHAINE RUE</Text><Text style={styles.nextStreet}>{next.street_name}</Text>
       <TouchableOpacity style={styles.whiteBtn} onPress={()=>navigate(next)}><Text style={styles.navText}>OUVRIR LA NAVIGATION GPS</Text></TouchableOpacity>
       <TouchableOpacity style={styles.doneBtn} onPress={()=>complete(next.id)}><Text style={styles.btn}>TRONÇON TERMINÉ</Text></TouchableOpacity>
     </View>}
     <View style={styles.card}><Text style={styles.title}>Parcours complet</Text>
       {route.segments.map(s=><View key={s.id} style={styles.row}><Text style={s.completed?styles.done:styles.normal}>{s.seq}. {s.street_name}</Text><Text>{s.completed?"✓":s.blocked?"Bloqué":"À faire"}</Text></View>)}
     </View>
     <TouchableOpacity style={styles.primary} onPress={startTracking}><Text style={styles.btn}>DÉMARRER + GPS AUTO</Text></TouchableOpacity>
     <TouchableOpacity style={styles.secondary} onPress={()=>pauseRoute(true)}><Text style={styles.btn}>PAUSE</Text></TouchableOpacity>
     <TouchableOpacity style={styles.secondary} onPress={()=>pauseRoute(false)}><Text style={styles.btn}>REPRENDRE</Text></TouchableOpacity>
     <TouchableOpacity style={styles.dark} onPress={async()=>{await recommendDump();await dump("start")}}><Text style={styles.btn}>CHOISIR LE CENTRE DE VIDAGE</Text></TouchableOpacity>
     {dumpSite&&<View style={styles.card}><Text style={styles.title}>Centre recommandé</Text><Text>{dumpSite.name}</Text><Text>Service estimé : {dumpSite.service_minutes} min</Text><TouchableOpacity style={styles.secondary} onPress={navigateDump}><Text style={styles.btn}>NAVIGATION VERS LE CENTRE</Text></TouchableOpacity></View>}
     <TouchableOpacity style={styles.dark} onPress={()=>dump("complete")}><Text style={styles.btn}>VIDAGE TERMINÉ</Text></TouchableOpacity>
     <TouchableOpacity style={styles.warn} onPress={incident}><Text style={styles.btn}>SIGNALER UN INCIDENT</Text></TouchableOpacity>
   </>:<View style={styles.card}><Text>Aucune tournée affectée.</Text><TouchableOpacity style={styles.secondary} onPress={()=>loadRoute()}><Text style={styles.btn}>ACTUALISER</Text></TouchableOpacity></View>}
 </ScrollView></SafeAreaView>
}
const styles=StyleSheet.create({
 root:{flex:1,backgroundColor:"#eef2f6"},wrap:{padding:18,gap:12},login:{padding:24,gap:12},
 brand:{fontSize:30,fontWeight:"800",color:"#123b5d"},sub:{color:"#667085"},card:{backgroundColor:"white",padding:18,borderRadius:12,gap:6},
 title:{fontSize:18,fontWeight:"700"},input:{backgroundColor:"white",padding:12,borderWidth:1,borderColor:"#d5dce3",borderRadius:8},
 primary:{backgroundColor:"#177245",padding:18,borderRadius:10},secondary:{backgroundColor:"#1f5b89",padding:18,borderRadius:10},
 warn:{backgroundColor:"#b7791f",padding:18,borderRadius:10},dark:{backgroundColor:"#263442",padding:18,borderRadius:10},
 btn:{color:"white",fontWeight:"800",textAlign:"center",fontSize:15},next:{backgroundColor:"#123b5d",padding:20,borderRadius:12,gap:10},
 smallWhite:{color:"white",fontSize:11,fontWeight:"700"},nextStreet:{color:"white",fontSize:27,fontWeight:"800"},
 whiteBtn:{backgroundColor:"white",padding:14,borderRadius:8},navText:{color:"#123b5d",fontWeight:"800",textAlign:"center"},
 doneBtn:{backgroundColor:"#177245",padding:15,borderRadius:8},row:{flexDirection:"row",justifyContent:"space-between",paddingVertical:8,borderBottomWidth:1,borderBottomColor:"#eee"},
 done:{textDecorationLine:"line-through",color:"#7a8490"},normal:{color:"#17202a"}
});
