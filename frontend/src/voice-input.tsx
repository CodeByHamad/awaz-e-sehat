import {useEffect,useRef,useState} from 'react';
import {LoaderCircle,Mic,Send,Square,X} from 'lucide-react';
import {api} from './api';
import {RecordingIndicator,useRecorder} from './recording';

type VoiceMode='local'|'gemini'|'unconfigured';

export function VoiceInput({ur,mode,onTranscript,onClose}:{ur:boolean;mode:VoiceMode;onTranscript:(text:string)=>void;onClose:()=>void}){
  const [language,setLanguage]=useState(ur?'ur':'auto');
  const [clip,setClip]=useState<Blob>();
  const [playback,setPlayback]=useState('');
  const [error,setError]=useState('');
  const [processing,setProcessing]=useState(false);
  const [complete,setComplete]=useState(false);
  const submitAfterStop=useRef(false);
  const request=useRef<AbortController|null>(null);
  const capture=useRecorder(recorded=>{
    setClip(recorded);
    if(submitAfterStop.current){submitAfterStop.current=false;void interpret(recorded);}
  },message=>{submitAfterStop.current=false;setError(message);},45);

  useEffect(()=>{
    void capture.start();
    return ()=>{request.current?.abort();};
  },[]);
  useEffect(()=>{
    if(!clip){setPlayback('');return;}
    const url=URL.createObjectURL(clip);
    setPlayback(url);
    return ()=>URL.revokeObjectURL(url);
  },[clip]);

  async function interpret(recording:Blob){
    if(request.current)return;
    const controller=new AbortController();
    request.current=controller;
    setError('');setComplete(false);setProcessing(true);
    try{
      const data=new FormData();
      data.set('file',recording,'speech.wav');
      data.set('language',language);
      const result=await api<{transcript:string}>('/voice/transcribe','POST',data,controller.signal);
      if(controller.signal.aborted)return;
      onTranscript(result.transcript);
      setComplete(true);
    }catch(error){
      if(!controller.signal.aborted)setError(error instanceof Error?error.message:'The recording could not be interpreted. Please try again.');
    }finally{
      if(request.current===controller){request.current=null;if(!controller.signal.aborted)setProcessing(false);}
    }
  }

  function submit(){
    if(capture.phase==='recording'){submitAfterStop.current=true;capture.stop();}
    else if(clip)void interpret(clip);
  }

  function retryRecording(){
    setClip(undefined);setError('');setComplete(false);submitAfterStop.current=false;void capture.start();
  }

  const isRecording=capture.phase==='recording';
  const isWaiting=capture.phase==='requesting';
  const isStopping=capture.phase==='stopping';

  return <section className="voice-panel" aria-label="Voice recorder">
    <div className="section-heading"><h3>Voice recorder</h3><button type="button" className="icon" aria-label="Close voice recorder" onClick={onClose}><X size={17}/></button></div>
    <label>Spoken language<select value={language} onChange={event=>setLanguage(event.target.value)} disabled={processing||isStopping}>
      <option value="auto">Detect automatically</option><option value="en">English</option><option value="ur">Urdu</option>
    </select></label>
    {mode==='gemini'&&<p>Submitting sends the recording to Gemini for transcription.</p>}
    {mode==='local'&&<p>Submitting transcribes the recording on the SehatPulse server.</p>}
    {mode==='unconfigured'&&<p>Speech transcription is unavailable on this server. You can still record or type your symptoms.</p>}
    {isWaiting&&<p role="status">Waiting for microphone permission…</p>}
    {isRecording&&<RecordingIndicator seconds={capture.seconds}/>}
    {processing&&<div className="voice-processing" role="status"><LoaderCircle size={18} className="spin"/> Interpreting your recording…</div>}
    {isStopping&&!processing&&<p role="status">Finalizing recording…</p>}
    {complete&&<p role="status">Transcript added to Symptoms. Review and edit it before continuing.</p>}
    {error&&<p role="alert" className="error">{error}</p>}
    {playback&&!isRecording&&<audio controls preload="metadata" src={playback} aria-label="Recorded voice preview"/>}
    <div className="actions">
      {isRecording&&<button type="button" onClick={capture.stop}><Square size={16}/> Stop recording</button>}
      {(isRecording||clip)&&<button type="button" className="primary" onClick={submit} disabled={processing||isStopping||complete||mode==='unconfigured'}><Send size={16}/> Submit recording</button>}
      {capture.phase==='idle'&&!processing&&<button type="button" onClick={retryRecording}><Mic size={16}/> {clip?'Record again':'Retry microphone'}</button>}
    </div>
  </section>;
}
