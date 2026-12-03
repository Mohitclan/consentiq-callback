// Browser audio for the call screen: mic -> 16 kHz PCM16 frames, agent PCM16 24 kHz -> speakers,
// barge-in flush, and the client-side latency clock (end of customer speech -> first agent audio).

export class Mic {
  constructor(onFrame, onLevel) {
    this.onFrame = onFrame;
    this.onLevel = onLevel;
  }

  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    this.ctx = new AudioContext();
    await this.ctx.audioWorklet.addModule('/static/mic-worklet.js');
    this.src = this.ctx.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.ctx, 'mic-processor');
    this.node.port.onmessage = (e) => {
      const pcm = new Int16Array(e.data);
      this.onLevel?.(dbfs(pcm));
      this.onFrame(e.data);
    };
    this.src.connect(this.node);
    // Worklet must be pulled by the graph; route through a muted gain so nothing is heard.
    this.mute = this.ctx.createGain();
    this.mute.gain.value = 0;
    this.node.connect(this.mute).connect(this.ctx.destination);
  }

  stop() {
    this.stream?.getTracks().forEach((t) => t.stop());
    this.ctx?.close();
  }
}

export class Player {
  constructor(rate = 24000) {
    this.ctx = new AudioContext({ sampleRate: rate });
    this.rate = rate;
    this.next = 0;
    this.sources = new Set();
    // analyser on the output: what the customer actually hears drives the visual
    this.analyser = this.ctx.createAnalyser();
    this.analyser.fftSize = 512;
    this.analyser.connect(this.ctx.destination);
    this.buf = new Float32Array(this.analyser.fftSize);
  }

  level() { // 0..1, roughly perceptual
    this.analyser.getFloatTimeDomainData(this.buf);
    let sum = 0;
    for (let i = 0; i < this.buf.length; i++) sum += this.buf[i] * this.buf[i];
    const db = 20 * Math.log10(Math.sqrt(sum / this.buf.length) + 1e-9);
    return Math.max(0, Math.min(1, (db + 50) / 40));
  }

  play(buf) {
    const pcm = new Int16Array(buf);
    if (!pcm.length) return;
    const audio = this.ctx.createBuffer(1, pcm.length, this.rate);
    const ch = audio.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
    const src = this.ctx.createBufferSource();
    src.buffer = audio;
    src.connect(this.analyser);
    const t = Math.max(this.ctx.currentTime + 0.02, this.next);
    src.start(t);
    this.next = t + audio.duration;
    this.sources.add(src);
    src.onended = () => this.sources.delete(src);
  }

  get speaking() {
    return this.next > this.ctx.currentTime;
  }

  flush() { // barge-in: stop everything queued right now
    for (const s of this.sources) { try { s.stop(); } catch { /* already stopped */ } }
    this.sources.clear();
    this.next = 0;
  }

  close() { this.flush(); this.ctx.close(); }
}

export function dbfs(pcm) {
  let sum = 0;
  for (let i = 0; i < pcm.length; i++) sum += pcm[i] * pcm[i];
  const rms = Math.sqrt(sum / Math.max(1, pcm.length)) / 32768;
  return rms > 0 ? 20 * Math.log10(rms) : -120;
}

// Client-side latency: the customer must speak >= minSpeechMs; the clock runs from their last loud frame
// to the first agent audio frame that arrives afterwards.
export class LatencyClock {
  constructor(thresholdDb = -45, minSpeechMs = 160) {
    this.threshold = thresholdDb;
    this.minSpeech = minSpeechMs;
    this.voicedMs = 0;
    this.awaiting = false;
    this.lastLoud = null;
  }

  onMicFrame(db, frameMs = 20) {
    if (db > this.threshold) {
      this.voicedMs += frameMs;
      this.lastLoud = performance.now();
      if (this.voicedMs >= this.minSpeech) this.awaiting = true;
    } else if (!this.awaiting) {
      this.voicedMs = 0;
    }
  }

  cancel() { // agent audio arrived while the agent was still audibly talking: not a reply, do not time it
    this.awaiting = false;
  }

  onAgentAudio() {
    if (!this.awaiting || this.lastLoud == null) return null;
    this.awaiting = false;
    this.voicedMs = 0;
    return Math.round(performance.now() - this.lastLoud);
  }
}

export function percentile(xs, q) {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  return s[Math.min(s.length - 1, Math.round(q * (s.length - 1)))];
}
