// The call "line": a three.js voice body that listens. Teal swells with the agent's voice, saffron with the
// customer's; a barge-in sends a shock ripple through it; the final outcome recolours it.
import { THREE, gsap, reducedMotion } from '/static/fx.js';

const NOISE = /* glsl */`
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0); const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy)); vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz); vec3 l=1.0-g; vec3 i1=min(g.xyz,l.zxy); vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx; vec3 x2=x0-i2+C.yyy; vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857; vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z); vec4 x_=floor(j*ns.z); vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy; vec4 y=y_*ns.x+ns.yyyy; vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy); vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0; vec4 s1=floor(b1)*2.0+1.0; vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy; vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x); vec3 p1=vec3(a0.zw,h.y); vec3 p2=vec3(a1.xy,h.z); vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x; p1*=norm.y; p2*=norm.z; p3*=norm.w;
  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0); m=m*m;
  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}`;

const DISPLACE = /* glsl */`
uniform float uTime, uAgent, uCust, uPulse, uCalm;
${NOISE}
float displace(vec3 p){
  float speed = 0.25 + uAgent*0.9 + uCust*0.7;
  float n = snoise(p*1.4 + vec3(uTime*speed, uTime*0.2, 0.0));
  float fine = snoise(p*4.0 + uTime*0.6) * (uAgent*0.35 + uCust*0.25);
  // shock ring from a barge-in: sweeps across from the customer's side
  float ring = sin((p.x*3.0 - (1.0-uPulse)*9.0)) * uPulse * 0.25;
  return n*(0.06*uCalm + uAgent*0.28 + uCust*0.2) + fine*0.12 + ring;
}`;

const VERT = /* glsl */`
${DISPLACE}
varying vec3 vN; varying vec3 vView; varying float vDisp;
void main(){
  float d = displace(position); vDisp = d;
  vec4 mv = modelViewMatrix * vec4(position + normal*d*0.92, 1.0);
  vView = normalize(-mv.xyz); vN = normalize(normalMatrix * normal);
  gl_Position = projectionMatrix * mv;
}`;

const PVERT = /* glsl */`
${DISPLACE}
uniform float uPx;
varying float vFace; varying float vDisp;
void main(){
  float d = displace(position); vDisp = d;
  vec4 mv = modelViewMatrix * vec4(position + normal*d, 1.0);
  vFace = max(dot(normalize(normalMatrix*normal), normalize(-mv.xyz)), 0.0);
  gl_Position = projectionMatrix * mv;
  gl_PointSize = (1.1 + max(d,0.0)*9.0) * uPx * (4.2 / -mv.z);
}`;

const VOICE = /* glsl */`
uniform vec3 uAgentCol, uCustCol, uBase; uniform float uAgent, uCust, uTime;
vec3 voice(){
  // rests in the agent's teal; leans to saffron only while the customer is louder
  float who = smoothstep(-0.05, 0.25, uCust - uAgent);
  return mix(uAgentCol, uCustCol, who);
}`;

// dark core: almost black, lit only at the rim, so the lattice reads as a volume
const FRAG = /* glsl */`
${VOICE}
varying vec3 vN; varying vec3 vView; varying float vDisp;
void main(){
  float fres = pow(1.0 - max(dot(normalize(vN), normalize(vView)), 0.0), 3.0);
  vec3 col = uBase + voice()*fres*(0.55 + uAgent + uCust);
  gl_FragColor = vec4(col, 1.0);
}`;

const PFRAG = /* glsl */`
${VOICE}
varying float vFace; varying float vDisp;
void main(){
  vec2 c = gl_PointCoord - 0.5; float r = length(c);
  if (r > 0.5) discard;
  float rim = pow(1.0 - vFace, 1.6);
  float a = (0.18 + rim*0.85 + max(vDisp,0.0)*2.5) * (1.0 - r*2.0);
  gl_FragColor = vec4(voice()*(0.7 + rim*0.6) + vec3(max(vDisp,0.0)*0.8), a);
}`;

// Evenly spread points with a little jitter: no visible grid / moiré like a subdivided mesh has.
function fibonacciSphere(n, radius) {
  const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3);
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i++) {
    const y = 1 - ((i + 0.5) / n) * 2, r = Math.sqrt(1 - y * y), a = i * golden + (Math.random() - 0.5) * 0.02;
    const x = Math.cos(a) * r, z = Math.sin(a) * r, k = radius * (1 + (Math.random() - 0.5) * 0.012);
    pos.set([x * k, y * k, z * k], i * 3);
    nor.set([x, y, z], i * 3);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  return g;
}

export class Stage {
  constructor(canvas) {
    this.canvas = canvas;
    this.levels = { agent: 0, cust: 0 };
    this.target = { agent: 0, cust: 0 };
    this.mouse = { x: 0, y: 0 };
    if (!THREE) { canvas.classList.add('no-3d'); return; }
    this.ok = true;
    const r = this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    r.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100);
    this.camera.position.set(0, 0, 6.2);
    this.group = new THREE.Group();
    this.scene.add(this.group);

    const css = getComputedStyle(document.documentElement);
    const col = (v) => new THREE.Color(css.getPropertyValue(v).trim() || '#ffffff');
    this.u = {
      uTime: { value: 0 }, uAgent: { value: 0 }, uCust: { value: 0 }, uPulse: { value: 0 }, uCalm: { value: 1 },
      uAgentCol: { value: col('--agent') }, uCustCol: { value: col('--cust') }, uBase: { value: col('--orb-base') },
    };
    this.core = new THREE.Mesh(new THREE.IcosahedronGeometry(1.2, 48),
      new THREE.ShaderMaterial({ uniforms: this.u, vertexShader: VERT, fragmentShader: FRAG }));
    this.u.uPx = { value: r.getPixelRatio() };
    this.lattice = new THREE.Points(fibonacciSphere(26000, 1.25),
      new THREE.ShaderMaterial({ uniforms: this.u, vertexShader: PVERT, fragmentShader: PFRAG, transparent: true,
        depthWrite: false, blending: THREE.AdditiveBlending }));
    this.group.add(this.core, this.lattice);
    this.group.scale.setScalar(0.82);

    // halo: a thin band of particles = the phone line; it tightens while someone is speaking
    const N = 2200, pos = new Float32Array(N * 3), seed = new Float32Array(N);
    for (let i = 0; i < N; i++) {
      const a = Math.random() * Math.PI * 2, rr = 1.9 + Math.pow(Math.random(), 3) * 0.9;
      pos.set([Math.cos(a) * rr, (Math.random() - 0.5) * 0.08 * rr, Math.sin(a) * rr], i * 3);
      seed[i] = Math.random();
    }
    const hg = new THREE.BufferGeometry();
    hg.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    hg.setAttribute('seed', new THREE.BufferAttribute(seed, 1));
    this.haloMat = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      uniforms: { uTime: this.u.uTime, uAgent: this.u.uAgent, uCust: this.u.uCust, uCol: { value: col('--line-ink') },
        uPx: { value: r.getPixelRatio() } },
      vertexShader: `attribute float seed; uniform float uTime,uAgent,uCust,uPx; varying float vA;
        void main(){ vec3 p=position; float k=1.0-(uAgent+uCust)*0.18; p.xz*=k+sin(uTime*0.7+seed*20.0)*0.015;
        p.y += sin(uTime*2.0+seed*40.0)*0.02*(1.0+uAgent*6.0);
        vec4 mv=modelViewMatrix*vec4(p,1.0); gl_Position=projectionMatrix*mv;
        vA=0.35+seed*0.6; gl_PointSize=(1.4+seed*2.2)*uPx*(3.4/-mv.z); }`,
      fragmentShader: `uniform vec3 uCol; varying float vA; void main(){ vec2 c=gl_PointCoord-0.5; float d=length(c);
        if(d>0.5) discard; gl_FragColor=vec4(uCol, vA*(1.0-d*2.0)); }`,
    });
    this.halo = new THREE.Points(hg, this.haloMat);
    this.halo.rotation.x = 0.32;
    this.group.add(this.halo);

    this.resize();
    new ResizeObserver(() => this.resize()).observe(canvas.parentElement);
    addEventListener('pointermove', (e) => {
      this.mouse.x = (e.clientX / innerWidth) * 2 - 1;
      this.mouse.y = (e.clientY / innerHeight) * 2 - 1;
    });
    this.clock = new THREE.Clock();
    gsap.from(this.group.scale, { x: 0.15, y: 0.15, z: 0.15, duration: 1.8, ease: 'expo.out' });
    const tick = () => { this.frame(); this.raf = requestAnimationFrame(tick); };
    tick();
  }

  resize() {
    const host = this.canvas.parentElement;
    const w = host.clientWidth, h = host.clientHeight;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    // keep the orb a similar on-screen size on narrow screens
    this.camera.position.z = w / h < 0.9 ? 6.2 / Math.max(w / h, 0.55) : 6.2;
    this.camera.updateProjectionMatrix();
  }

  /** 0..1 levels; called from the audio code at frame rate. */
  setLevels(agent, cust) { this.target.agent = agent; this.target.cust = cust; }

  frame() {
    const dt = Math.min(this.clock.getDelta(), 0.05);
    this.u.uTime.value += dt * (reducedMotion ? 0.3 : 1);
    for (const k of ['agent', 'cust']) { // fast attack, slow release (feels like a VU needle)
      const t = this.target[k], v = this.levels[k];
      this.levels[k] = v + (t - v) * (t > v ? 0.45 : 0.08);
    }
    this.u.uAgent.value = this.levels.agent;
    this.u.uCust.value = this.levels.cust;
    const m = reducedMotion ? 0 : 1;
    this.group.rotation.y += (this.mouse.x * 0.35 * m - this.group.rotation.y) * 0.04 + dt * 0.05 * m;
    this.group.rotation.x += (this.mouse.y * 0.2 * m - this.group.rotation.x) * 0.04;
    this.halo.rotation.z += dt * (0.04 + this.levels.agent * 0.4) * m;
    this.renderer.render(this.scene, this.camera);
  }

  /** Customer barged in: shock ring + quick shrink-and-recover. */
  interrupt() {
    if (!this.ok) return;
    gsap.fromTo(this.u.uPulse, { value: 1 }, { value: 0, duration: 1.4, ease: 'power2.out' });
    gsap.fromTo(this.group.scale, { x: 0.74, y: 0.74, z: 0.74 }, { x: 0.82, y: 0.82, z: 0.82, duration: 0.9, ease: 'elastic.out(1, 0.4)' });
  }

  /** Call connected / ended: wake up or settle. */
  live(on) {
    if (!this.ok) return;
    gsap.to(this.u.uCalm, { value: on ? 1.6 : 1, duration: 1.2 });
    gsap.to(this.camera.position, { z: on ? 5.4 : 6.2, duration: 1.6, ease: 'power3.inOut',
      onUpdate: () => this.camera.updateProjectionMatrix() });
  }

  /** Recolour for the outcome ('--good' etc.) or back to the voice colours (null). */
  tint(cssVar) {
    if (!this.ok) return;
    const css = getComputedStyle(document.documentElement);
    const to = (u, v) => {
      const c = new THREE.Color(css.getPropertyValue(v).trim());
      gsap.to(u.value, { r: c.r, g: c.g, b: c.b, duration: 1.2, ease: 'power2.inOut' });
    };
    to(this.u.uAgentCol, cssVar || '--agent');
    to(this.u.uCustCol, cssVar || '--cust');
    if (cssVar) gsap.fromTo(this.u.uPulse, { value: 0.8 }, { value: 0, duration: 2, ease: 'power3.out' });
  }
}
