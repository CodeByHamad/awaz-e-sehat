class SehatPulseCapture extends AudioWorkletProcessor {
  constructor(options) {
    super();
    this.remaining = Math.round(options.processorOptions.limit * sampleRate);
    this.buffer = new Float32Array(4096);
    this.used = 0;
    this.active = true;
    this.port.onmessage = ({data}) => { if (data === 'stop') this.finish(); };
  }

  send() {
    if (!this.used) return;
    const samples = this.buffer.slice(0, this.used);
    this.port.postMessage(samples, [samples.buffer]);
    this.used = 0;
  }

  finish() {
    if (!this.active) return;
    this.active = false;
    this.send();
    this.port.postMessage('done');
  }

  process(inputs) {
    if (!this.active) return false;
    const channel = inputs[0]?.[0];
    if (channel) {
      const length = Math.min(channel.length, this.remaining);
      for (let i = 0; i < length; i++) {
        this.buffer[this.used++] = channel[i];
        if (this.used === this.buffer.length) this.send();
      }
      this.remaining -= length;
      if (this.remaining === 0) this.finish();
    }
    // Leave the output silent so the microphone never plays through the speakers.
    return this.active;
  }
}

registerProcessor('sehatpulse-capture', SehatPulseCapture);
