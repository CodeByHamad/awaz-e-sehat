import {useEffect,useRef} from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';

type Point={latitude:number;longitude:number;label?:string};
export function DoctorMap({position,points}:{position?:Point;points:Point[]}){
  const node=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const locations=position?[position,...points]:points;
    if(!node.current||!locations.length)return;
    const map=L.map(node.current,{scrollWheelZoom:false});
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
      attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    const bounds=L.latLngBounds([]);
    for (const [i,point] of locations.entries()){
      const latLng=L.latLng(point.latitude,point.longitude);
      bounds.extend(latLng);
      const label=document.createElement('span');
      label.textContent=position&&i===0?'Your approximate location':point.label??'Healthcare listing';
      L.circleMarker(latLng,{radius:8,color:position&&i===0?'#1957af':'#08766d'}).addTo(map).bindPopup(label);
    }
    map.fitBounds(bounds.pad(.25),{maxZoom:14});
    return ()=>{map.remove();};
  },[position,points]);
  return <div ref={node} className="doctor-map" aria-label="Map of nearby healthcare listings"/>;
}
