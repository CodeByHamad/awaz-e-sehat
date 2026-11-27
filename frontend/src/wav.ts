export function makeWav(samples:number,valueAt:(i:number)=>number){
  const rate=16000;
  const buffer=new ArrayBuffer(44+samples*2);
  const view=new DataView(buffer);
  function tag(offset:number,value:string){[...value].forEach((character,i)=>view.setUint8(offset+i,character.charCodeAt(0)));}
  tag(0,'RIFF');view.setUint32(4,buffer.byteLength-8,true);tag(8,'WAVE');tag(12,'fmt ');
  view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);
  view.setUint32(24,rate,true);view.setUint32(28,rate*2,true);view.setUint16(32,2,true);view.setUint16(34,16,true);
  tag(36,'data');view.setUint32(40,samples*2,true);
  for(let i=0;i<samples;i++){
    view.setInt16(44+i*2,Math.max(-1,Math.min(1,valueAt(i)))*32767,true);
  }
  return new Blob([buffer],{type:'audio/wav'});
}

export function samplesToWav(signal:Float32Array,sourceRate:number,limit:number){
  const ratio=sourceRate/16000;
  const count=Math.min(limit*16000,Math.floor(signal.length/ratio));
  return makeWav(count,index=>{
    const start=Math.floor(index*ratio);
    const end=Math.min(signal.length,Math.max(start+1,Math.floor((index+1)*ratio)));
    let total=0;
    for(let sample=start;sample<end;sample++)total+=signal[sample];
    return total/(end-start);
  });
}
