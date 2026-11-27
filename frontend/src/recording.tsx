import {useEffect,useRef,useState} from 'react';
import {Mic} from 'lucide-react';
import {samplesToWav} from './wav';

type Phase='idle'|'requesting'|'recording'|'stopping';

export function useRecorder(onClip:(clip:Blob)=>void,onError:(message:string)=>void,limit:number){
  const [phase,setPhase]=useState<Phase>('idle');
  const [seconds,setSeconds]=useState(0);
  const stream=useRef<MediaStream|null>(null);
  const audio=useRef<AudioContext|null>(null);
  const source=useRef<MediaStreamAudioSourceNode|null>(null);
  const recorder=useRef<AudioWorkletNode|null>(null);
  const timeout=useRef<number>(0);
  const interval=useRef<number>(0);
  const finalizing=useRef(false);
  const generation=useRef(0);
  const busy=useRef(false);
  const callbacks=useRef({onClip,onError});
  callbacks.current={onClip,onError};

  function release(){
    window.clearTimeout(timeout.current);window.clearInterval(interval.current);
    source.current?.disconnect();source.current=null;
    if(recorder.current){
      recorder.current.port.close();recorder.current.disconnect();recorder.current=null;
    }
    stream.current?.getTracks().forEach(track=>track.stop());stream.current=null;
    if(audio.current){void audio.current.close().catch(()=>{});audio.current=null;}
    busy.current=false;finalizing.current=false;
  }
  useEffect(()=>()=>{generation.current++;release();},[]);

  function cancel(){
    generation.current++;release();setPhase('idle');setSeconds(0);
  }

  function stop(){
    if(!recorder.current||finalizing.current)return;
    finalizing.current=true;
    setPhase('stopping');
    recorder.current.port.postMessage('stop');
    timeout.current=window.setTimeout(()=>{
      cancel();callbacks.current.onError('The recording could not be finalized. Please try again.');
    },1800);
  }

  async function start(){
    if(busy.current)return;
    if(!navigator.mediaDevices?.getUserMedia||typeof AudioWorkletNode==='undefined'){
      callbacks.current.onError('Microphone recording is unavailable in this browser. Use localhost or HTTPS, or try a supported browser.');
      return;
    }
    busy.current=true;
    const token=++generation.current;
    setPhase('requesting');setSeconds(0);
    try{
      const context=new AudioContext();
      audio.current=context;
      const resumed=context.resume().catch(()=>false);
      const access=await navigator.mediaDevices.getUserMedia({audio:true});
      if(token!==generation.current){access.getTracks().forEach(track=>track.stop());return;}
      stream.current=access;
      await context.audioWorklet.addModule('/pcm-capture.js');
      await resumed;
      if(token!==generation.current)return;
      if(context.state!=='running')await context.resume();
      if(token!==generation.current)return;
      const node=new AudioWorkletNode(context,'sehatpulse-capture',{
        channelCount:1,channelCountMode:'explicit',processorOptions:{limit},
      });
      recorder.current=node;
      const chunks:Float32Array[]=[];
      let frames=0;
      node.port.onmessage=({data})=>{
        if(token!==generation.current)return;
        if(data instanceof Float32Array){
          chunks.push(data);frames+=data.length;
          setSeconds(Math.floor(frames/context.sampleRate));
          return;
        }
        if(data!=='done')return;
        release();setPhase('idle');
        if(frames<context.sampleRate){
          callbacks.current.onError('Record for at least one second before stopping.');
          return;
        }
        const signal=new Float32Array(frames);
        let offset=0;
        for(const chunk of chunks){signal.set(chunk,offset);offset+=chunk.length;}
        callbacks.current.onClip(samplesToWav(signal,context.sampleRate,limit));
      };
      node.onprocessorerror=()=>{
        if(token!==generation.current)return;
        cancel();callbacks.current.onError('Microphone recording stopped unexpectedly. Try again.');
      };
      source.current=context.createMediaStreamSource(access);
      source.current.connect(node).connect(context.destination);
      access.getAudioTracks().forEach(track=>track.addEventListener('ended',()=>{
        if(token===generation.current)stop();
      },{once:true}));
      setPhase('recording');
      timeout.current=window.setTimeout(stop,(limit+1)*1000);
    }catch(error){
      if(token!==generation.current)return;
      release();setPhase('idle');
      const denied=error instanceof DOMException&&error.name==='NotAllowedError';
      callbacks.current.onError(denied?'Microphone permission was denied. Allow it in your browser and try again.':'Microphone recording could not start. Check that an input device is connected.');
    }
  }
  return {phase,seconds,start,stop,cancel};
}

export function RecordingIndicator({seconds}:{seconds:number}){
  const elapsed=`${String(Math.floor(seconds/60)).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')}`;
  return <div className="recording-indicator">
    <span className="recording-mic"><Mic size={20} aria-hidden="true"/></span>
    <span role="status">Recording</span><time aria-label={`${seconds} seconds elapsed`}>{elapsed}</time>
  </div>;
}
