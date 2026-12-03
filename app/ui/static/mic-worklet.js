// AudioWorklet: capture mic at the context rate, resample to 16 kHz, post 20 ms PCM16 frames (320 samples).
class MicProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000; // input samples per output sample
    this.pos = 0;                    // fractional read position into `buf`
    this.buf = new Float32Array(0);
    this.out = new Int16Array(320);
    this.outLen = 0;
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    const merged = new Float32Array(this.buf.length + ch.length);
    merged.set(this.buf);
    merged.set(ch, this.buf.length);
    let p = this.pos;
    while (p + 1 < merged.length) {
      const i = Math.floor(p);
      const f = p - i;
      const s = merged[i] * (1 - f) + merged[i + 1] * f; // linear interpolation (mic is band-limited by the OS)
      this.out[this.outLen++] = Math.max(-32768, Math.min(32767, Math.round(s * 32767)));
      if (this.outLen === 320) {
        const frame = this.out.slice(0);
        this.port.postMessage(frame.buffer, [frame.buffer]);
        this.outLen = 0;
      }
      p += this.ratio;
    }
    const keep = Math.floor(p);
    this.buf = merged.slice(keep);
    this.pos = p - keep;
    return true;
  }
}
registerProcessor('mic-processor', MicProcessor);
