// three.js 로 그리는 엔진. 별 전부가 THREE.Points 하나(그리기 호출 1회). 별마다 메시를 만들지 않는다.
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { boundingSphere, classifiedIndices, frameTarget, framingDistance, pendingIndices } from "../core/framing";
import { computeHighlight, createHighlightOutput, type HighlightOutput, type HighlightState } from "../core/highlight";
import { labelLevel, selectLabels, type LabelScope } from "../core/labels";
import type { StarModel } from "../core/model";
import { hexToRgb, colorForIndex } from "../core/palette";
import { pickNearest, projectPoints } from "../core/picking";
import type { Galaxy, Vec3 } from "../core/types";
import type { EngineOptions, GalaxyEngine } from "../engine";
import type { BloomHandle } from "./bloom";
import { FRAGMENT_SHADER, VERTEX_SHADER } from "./shaders";

const FOV = 50;
const MAX_DPR = 1.5;
const PICK_RADIUS = 12;
const PICK_INTERVAL_MS = 50;
const LABEL_INTERVAL_MS = 80;
const PULSE_INTERVAL_MS = 66;
const FLIGHT_MS = 700;
const BACKGROUND_STARS = 3000;

function easeInOut(t: number): number {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

function makeMaterial(maxSize: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader: VERTEX_SHADER,
    fragmentShader: FRAGMENT_SHADER,
    uniforms: {
      uScale: { value: 100 },
      uPixelRatio: { value: 1 },
      uTime: { value: 0 },
      uPulseAmp: { value: 0 },
      uMinSize: { value: 2 },
      uMaxSize: { value: maxSize },
    },
    transparent: true,
    depthWrite: false,
    depthTest: false,
    blending: THREE.AdditiveBlending,
  });
}

export class ThreeGalaxyEngine implements GalaxyEngine {
  private readonly renderer: THREE.WebGLRenderer;
  private readonly scene = new THREE.Scene();
  private readonly camera: THREE.PerspectiveCamera;
  private readonly controls: OrbitControls;
  private readonly starMat = makeMaterial(22);
  private readonly nebulaMat = makeMaterial(360);
  private readonly bgMat = new THREE.PointsMaterial({ color: 0x8890a8, size: 1.2, sizeAttenuation: false, transparent: true, opacity: 0.55, depthWrite: false, blending: THREE.AdditiveBlending });
  private background: THREE.Points;
  private stars: THREE.Points | null = null;
  private nebula: THREE.Points | null = null;
  private readonly observer: ResizeObserver;

  private model: StarModel | null = null;
  private galaxy: Galaxy | null = null;
  private target: HighlightOutput = createHighlightOutput(0);
  private shownBright: Float32Array = new Float32Array(0);
  private brightAttr: THREE.BufferAttribute | null = null;
  private colorAttr: THREE.BufferAttribute | null = null;
  private labelScope: LabelScope | null = null;
  private focusColors: Float32Array | null = null;
  private sizeAttr: THREE.BufferAttribute | null = null;
  private flagAttr: THREE.BufferAttribute | null = null;
  private starScreen: Float32Array = new Float32Array(0);
  private catScreen: Float32Array = new Float32Array(0);
  private catCenters: Float32Array = new Float32Array(0);

  private baseDistance = 100;
  private allTarget = new THREE.Vector3();
  private width = 1;
  private height = 1;
  private framed = false;
  /** 사용자가 아직 카메라를 움직이지 않았다 */
  private pristine = true;
  private dirty = true;
  private projDirty = true;
  private labelsDirty = true;
  private animatingBright = false;
  private pulseOn = false;
  private lastPulse = 0;
  private lastLabels = 0;
  private lastPick = 0;
  private pickPending = false;
  private pointer = { x: 0, y: 0, down: false, downX: 0, downY: 0, downT: 0 };
  private hover = -1;
  private selected = -1;
  private matchMaskActive = false;
  private hiddenMask: Uint8Array | null = null;

  private flight: { t0: number; active: boolean; fromPos: THREE.Vector3; toPos: THREE.Vector3; fromTarget: THREE.Vector3; toTarget: THREE.Vector3 } = {
    t0: 0,
    active: false,
    fromPos: new THREE.Vector3(),
    toPos: new THREE.Vector3(),
    fromTarget: new THREE.Vector3(),
    toTarget: new THREE.Vector3(),
  };
  private readonly viewProj = new THREE.Matrix4();
  private readonly tmpV = new THREE.Vector3();
  private readonly tmpDir = new THREE.Vector3();
  private readonly tmpSph = new THREE.Spherical();

  private frames = 0;
  private fpsWindowStart = 0;
  private slowWindows = 0;
  private bloom: BloomHandle | null = null;
  private bloomRequest = 0;
  private raf = 0;
  private disposed = false;
  private lastFrameT = 0;
  private reduced: boolean;
  private continuous: boolean;

  constructor(
    private readonly container: HTMLElement,
    private readonly opts: EngineOptions,
  ) {
    this.reduced = opts.reducedMotion;
    this.continuous = opts.continuous;
    this.renderer = new THREE.WebGLRenderer({ antialias: false, alpha: false, powerPreference: "high-performance" });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, MAX_DPR));
    this.renderer.setClearColor(0x000000, 1);
    const el = this.renderer.domElement;
    el.style.display = "block";
    el.style.touchAction = "none";
    el.setAttribute("aria-hidden", "true");
    container.appendChild(el);

    this.camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 1000);
    this.controls = new OrbitControls(this.camera, el);
    this.controls.enableDamping = !this.reduced;
    this.controls.dampingFactor = 0.08;
    this.controls.screenSpacePanning = true;
    this.controls.addEventListener("change", this.onCameraChange);

    const bg = new THREE.BufferGeometry();
    const bgPos = new Float32Array(BACKGROUND_STARS * 3);
    let seed = 12345;
    const rnd = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);
    for (let i = 0; i < BACKGROUND_STARS; i++) {
      const u = rnd() * 2 - 1;
      const a = rnd() * Math.PI * 2;
      const s = Math.sqrt(1 - u * u);
      bgPos[i * 3] = s * Math.cos(a);
      bgPos[i * 3 + 1] = u;
      bgPos[i * 3 + 2] = s * Math.sin(a);
    }
    bg.setAttribute("position", new THREE.BufferAttribute(bgPos, 3));
    this.background = new THREE.Points(bg, this.bgMat);
    this.background.frustumCulled = false;
    this.background.renderOrder = -1;
    this.scene.add(this.background);

    el.addEventListener("pointermove", this.onPointerMove);
    el.addEventListener("pointerdown", this.onPointerDown);
    el.addEventListener("pointerup", this.onPointerUp);
    el.addEventListener("wheel", this.onWheel, { passive: true });
    el.addEventListener("pointerleave", this.onPointerLeave);
    el.addEventListener("webglcontextlost", this.onContextLost);

    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(container);
    this.resize();
    this.fpsWindowStart = performance.now();
    this.raf = requestAnimationFrame(this.loop);
  }

  // ---------- GalaxyEngine ----------

  setData(galaxy: Galaxy, model: StarModel): void {
    this.galaxy = galaxy;
    this.model = model;
    this.disposeObjects();
    const n = model.count;

    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(model.positions, 3));
    // 초점에 따라 다시 칠할 수 있게 서버 색(model.colors)을 복사한 버퍼를 쓴다
    this.colorAttr = new THREE.BufferAttribute(new Float32Array(model.colors), 3).setUsage(THREE.DynamicDrawUsage);
    if (this.focusColors && this.focusColors.length === model.colors.length) (this.colorAttr.array as Float32Array).set(this.focusColors);
    geo.setAttribute("aColor", this.colorAttr);
    const size = new Float32Array(n);
    this.shownBright = new Float32Array(model.baseBrightness);
    const flag = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      size[i] = model.baseSize[i];
      flag[i] = model.pending[i] ? 3 : 0;
    }
    this.sizeAttr = new THREE.BufferAttribute(size, 1).setUsage(THREE.DynamicDrawUsage);
    this.brightAttr = new THREE.BufferAttribute(this.shownBright, 1).setUsage(THREE.DynamicDrawUsage);
    this.flagAttr = new THREE.BufferAttribute(flag, 1).setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute("aSize", this.sizeAttr);
    geo.setAttribute("aBright", this.brightAttr);
    geo.setAttribute("aFlag", this.flagAttr);
    geo.setAttribute("aPulse", new THREE.BufferAttribute(Float32Array.from(model.recent), 1));
    this.stars = new THREE.Points(geo, this.starMat);
    this.stars.frustumCulled = false;
    this.stars.renderOrder = 1;
    this.scene.add(this.stars);

    // 카테고리 덩어리(성운): 중심마다 크고 흐린 점
    const cats = galaxy.categories;
    this.catCenters = new Float32Array(cats.length * 3);
    const ng = new THREE.BufferGeometry();
    const nc = new Float32Array(cats.length * 3);
    const nsz = new Float32Array(cats.length);
    const nb = new Float32Array(cats.length).fill(0.16);
    const nf = new Float32Array(cats.length).fill(4);
    const np = new Float32Array(cats.length);
    cats.forEach((c, i) => {
      this.catCenters.set(c.center, i * 3);
      nc.set(hexToRgb(colorForIndex(c.color_index)), i * 3);
      nsz[i] = c.parent_id === null ? 200 : 100;
    });
    ng.setAttribute("position", new THREE.BufferAttribute(this.catCenters, 3));
    ng.setAttribute("aColor", new THREE.BufferAttribute(nc, 3));
    ng.setAttribute("aSize", new THREE.BufferAttribute(nsz, 1));
    ng.setAttribute("aBright", new THREE.BufferAttribute(nb, 1));
    ng.setAttribute("aFlag", new THREE.BufferAttribute(nf, 1));
    ng.setAttribute("aPulse", new THREE.BufferAttribute(np, 1));
    this.nebula = new THREE.Points(ng, this.nebulaMat);
    this.nebula.frustumCulled = false;
    this.nebula.renderOrder = 0;
    this.scene.add(this.nebula);

    this.starScreen = new Float32Array(n * 3);
    this.catScreen = new Float32Array(cats.length * 3);
    this.target = createHighlightOutput(n);
    this.target.brightness.set(model.baseBrightness);
    this.target.scale.fill(1);
    this.target.flag.set(flag);
    this.pulseOn = !this.reduced && model.recent.some((v) => v === 1);
    this.starMat.uniforms.uPulseAmp.value = this.pulseOn ? 0.1 : 0;

    this.computeFraming();
    if (!this.framed) {
      // 처음 한 번만 전체가 들어오게 놓는다. 다시 받아 와도 보는 위치를 바꾸지 않는다.
      this.framed = true;
      this.snapToAll();
    }
    this.markAll();
  }

  /** 전체가 들어오는 자리로 곧바로 옮긴다(애니메이션 없음). 보는 방향은 유지한다. */
  private snapToAll(): void {
    this.tmpDir.copy(this.camera.position).sub(this.controls.target);
    if (this.tmpDir.lengthSq() < 1e-9) this.tmpDir.set(0, 0.55, 1);
    this.tmpDir.setLength(this.baseDistance);
    this.controls.target.copy(this.allTarget);
    this.camera.position.copy(this.allTarget).add(this.tmpDir);
    this.flight.active = false;
    this.controls.update();
    this.pristine = true;
  }

  setHighlight(state: HighlightState): void {
    const m = this.model;
    if (!m) return;
    this.hover = state.hover;
    this.selected = state.selected;
    this.matchMaskActive = state.matchMask !== null;
    this.hiddenMask = state.hiddenMask;
    computeHighlight(m, state, this.target);
    // 크기와 링은 바로, 밝기는 --dur-base 만큼 부드럽게
    const size = this.sizeAttr!.array as Float32Array;
    const flag = this.flagAttr!.array as Float32Array;
    for (let i = 0; i < m.count; i++) {
      size[i] = m.baseSize[i] * this.target.scale[i];
      flag[i] = this.target.flag[i];
    }
    this.sizeAttr!.needsUpdate = true;
    this.flagAttr!.needsUpdate = true;
    if (this.reduced) {
      this.shownBright.set(this.target.brightness);
      this.brightAttr!.needsUpdate = true;
    } else {
      this.animatingBright = true;
    }
    this.dirty = true;
  }

  setFocus(scope: LabelScope | null, colors: Float32Array | null): void {
    this.labelScope = scope;
    this.focusColors = colors;
    const attr = this.colorAttr;
    if (attr && this.model) {
      const arr = attr.array as Float32Array;
      arr.set(colors && colors.length === arr.length ? colors : this.model.colors);
      attr.needsUpdate = true;
    }
    this.labelsDirty = true;
    this.dirty = true;
  }

  frameSphere(center: Vec3, radius: number): void {
    if (!this.model) return;
    this.pristine = false;
    const d = Math.max(this.controls.minDistance * 2, framingDistance(Math.max(radius, 1e-3), FOV, this.camera.aspect, 1.1));
    this.flyTo(this.tmpV.set(center[0], center[1], center[2]), Math.min(d, this.controls.maxDistance));
  }

  frameAll(): void {
    this.computeFraming();
    this.flyTo(this.allTarget, this.baseDistance);
    this.pristine = true;
  }

  framePending(): void {
    const m = this.model;
    if (!m) return;
    const idx = pendingIndices(m.pending);
    if (idx.length === 0) return;
    this.pristine = false;
    const s = boundingSphere(m.positions, idx);
    const d = Math.min(framingDistance(s.radius, FOV, this.camera.aspect, 1.1), this.controls.maxDistance);
    this.flyTo(this.tmpV.set(s.center[0], s.center[1], s.center[2]), Math.max(d, this.baseDistance * 0.5));
  }

  frameStars(indices: ArrayLike<number>): void {
    if (!this.model || indices.length === 0) return;
    this.pristine = false;
    const t = frameTarget(this.model.positions, indices, { fov: FOV, aspect: this.camera.aspect, minDistance: this.baseDistance * 0.06 });
    this.flyTo(this.tmpV.set(t.target[0], t.target[1], t.target[2]), Math.min(t.distance, this.baseDistance * 1.5));
  }

  focusStar(index: number): void {
    const m = this.model;
    if (!m || index < 0 || index >= m.count) return;
    this.pristine = false;
    this.tmpV.set(m.positions[index * 3], m.positions[index * 3 + 1], m.positions[index * 3 + 2]);
    const keep = Math.min(this.camera.position.distanceTo(this.controls.target), this.baseDistance * 0.25);
    this.flyTo(this.tmpV, Math.max(this.baseDistance * 0.05, keep));
  }

  zoomBy(factor: number): void {
    this.pristine = false;
    this.tmpDir.copy(this.camera.position).sub(this.controls.target);
    const d = Math.min(this.controls.maxDistance, Math.max(this.controls.minDistance, this.tmpDir.length() * factor));
    this.tmpDir.setLength(d);
    this.camera.position.copy(this.controls.target).add(this.tmpDir);
    this.controls.update();
    this.markAll();
  }

  orbit(dAzimuth: number, dPolar: number): void {
    this.pristine = false;
    this.tmpDir.copy(this.camera.position).sub(this.controls.target);
    this.tmpSph.setFromVector3(this.tmpDir);
    this.tmpSph.theta += dAzimuth;
    this.tmpSph.phi = Math.min(Math.PI - 0.05, Math.max(0.05, this.tmpSph.phi + dPolar));
    this.tmpDir.setFromSpherical(this.tmpSph);
    this.camera.position.copy(this.controls.target).add(this.tmpDir);
    this.camera.lookAt(this.controls.target);
    this.controls.update();
    this.markAll();
  }

  async setBloom(on: boolean): Promise<void> {
    const req = ++this.bloomRequest;
    if (!on) {
      this.bloom?.dispose();
      this.bloom = null;
      this.dirty = true;
      return;
    }
    const mod = await import("./bloom");
    if (this.disposed || req !== this.bloomRequest) return;
    this.bloom?.dispose();
    this.bloom = mod.createBloom(this.renderer, this.scene, this.camera, this.width, this.height);
    this.slowWindows = 0;
    this.dirty = true;
  }

  setReducedMotion(on: boolean): void {
    this.reduced = on;
    this.controls.enableDamping = !on;
    this.pulseOn = !on && !!this.model && this.model.recent.some((v) => v === 1);
    this.starMat.uniforms.uPulseAmp.value = this.pulseOn ? 0.1 : 0;
    this.dirty = true;
  }

  setContinuous(on: boolean): void {
    this.continuous = on;
    this.frames = 0;
    this.fpsWindowStart = performance.now();
  }

  rendererName(): string {
    const gl = this.renderer.getContext();
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    return ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : "unknown";
  }

  dispose(): void {
    this.disposed = true;
    cancelAnimationFrame(this.raf);
    this.observer.disconnect();
    const el = this.renderer.domElement;
    el.removeEventListener("pointermove", this.onPointerMove);
    el.removeEventListener("pointerdown", this.onPointerDown);
    el.removeEventListener("pointerup", this.onPointerUp);
    el.removeEventListener("wheel", this.onWheel);
    el.removeEventListener("pointerleave", this.onPointerLeave);
    el.removeEventListener("webglcontextlost", this.onContextLost);
    this.controls.removeEventListener("change", this.onCameraChange);
    this.controls.dispose();
    this.bloom?.dispose();
    this.disposeObjects();
    this.background.geometry.dispose();
    this.bgMat.dispose();
    this.starMat.dispose();
    this.nebulaMat.dispose();
    this.renderer.dispose();
    el.remove();
  }

  // ---------- 안쪽 ----------

  private disposeObjects(): void {
    for (const p of [this.stars, this.nebula]) {
      if (p) {
        this.scene.remove(p);
        p.geometry.dispose();
      }
    }
    this.stars = null;
    this.nebula = null;
  }

  private computeFraming(): void {
    const m = this.model;
    if (!m) return;
    // 첫 화면은 분류된 별만 맞춘다. 먼 고리의 "처리 중" 별이 들어가면 은하가 점처럼 작아진다.
    const t = frameTarget(m.positions, classifiedIndices(m.pending), { fov: FOV, aspect: this.camera.aspect, minDistance: 10 });
    this.allTarget.set(t.target[0], t.target[1], t.target[2]);
    this.baseDistance = t.distance;
    // 그래도 처리 중 별 쪽으로 날아가 볼 수 있어야 하므로, 움직일 수 있는 범위와 먼 면은 전체가 들어오게 둔다
    const all = boundingSphere(m.positions);
    const reach = Math.hypot(all.center[0] - t.target[0], all.center[1] - t.target[1], all.center[2] - t.target[2]) + all.radius;
    this.controls.maxDistance = Math.max(this.baseDistance * 3, reach * 2.6);
    // 맨 아래 카테고리까지 확대해 들어가도 별이 잘리지 않게 가까운 면을 충분히 당긴다(깊이 검사는 쓰지 않는다)
    this.camera.near = Math.max(0.001, this.baseDistance * 0.0002);
    this.camera.far = Math.max(this.baseDistance * 12, this.controls.maxDistance * 2.2);
    this.camera.updateProjectionMatrix();
    this.controls.minDistance = this.baseDistance * 0.002;
    for (const mat of [this.starMat, this.nebulaMat]) mat.uniforms.uScale.value = this.baseDistance;
    this.background.scale.setScalar(Math.max(this.baseDistance * 6, this.controls.maxDistance * 1.7));
  }

  private flyTo(target: THREE.Vector3, distance: number): void {
    const f = this.flight;
    f.fromPos.copy(this.camera.position);
    f.fromTarget.copy(this.controls.target);
    f.toTarget.copy(target);
    this.tmpDir.copy(this.camera.position).sub(this.controls.target);
    if (this.tmpDir.lengthSq() < 1e-9) this.tmpDir.set(0, 0.55, 1);
    this.tmpDir.setLength(distance);
    f.toPos.copy(target).add(this.tmpDir);
    if (this.reduced) {
      this.camera.position.copy(f.toPos);
      this.controls.target.copy(f.toTarget);
      this.controls.update();
      f.active = false;
      this.markAll();
      return;
    }
    f.t0 = performance.now();
    f.active = true;
    this.dirty = true;
  }

  private markAll(): void {
    this.dirty = true;
    this.projDirty = true;
    this.labelsDirty = true;
  }

  private readonly onCameraChange = (): void => this.markAll();

  private resize(): void {
    const w = Math.max(1, this.container.clientWidth);
    const h = Math.max(1, this.container.clientHeight);
    this.width = w;
    this.height = h;
    this.renderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    const dpr = this.renderer.getPixelRatio();
    for (const mat of [this.starMat, this.nebulaMat]) mat.uniforms.uPixelRatio.value = dpr;
    this.bloom?.setSize(w, h);
    // 아직 사용자가 카메라를 만지지 않았다면, 바뀐 화면 크기에 맞춰 전체가 들어오게 다시 놓는다
    if (this.model && this.framed && this.pristine) {
      this.computeFraming();
      this.snapToAll();
    }
    this.markAll();
  }

  private projectAll(): void {
    if (!this.model || !this.projDirty) return;
    this.camera.updateMatrixWorld();
    this.viewProj.multiplyMatrices(this.camera.projectionMatrix, this.camera.matrixWorldInverse);
    projectPoints(this.model.positions, this.viewProj.elements, this.width, this.height, this.starScreen);
    projectPoints(this.catCenters, this.viewProj.elements, this.width, this.height, this.catScreen);
    this.projDirty = false;
  }

  private pickAt(x: number, y: number): number {
    if (!this.model) return -1;
    this.projectAll();
    return pickNearest(this.starScreen, this.model.count, x, y, PICK_RADIUS, this.hiddenMask);
  }

  private updateLabels(): void {
    if (!this.model || !this.galaxy) return;
    this.projectAll();
    const dist = this.camera.position.distanceTo(this.controls.target);
    const labels = selectLabels({
      level: labelLevel(dist / this.baseDistance),
      scope: this.labelScope,
      categories: this.galaxy.categories,
      catScreen: this.catScreen,
      stars: this.galaxy.stars,
      starScreen: this.starScreen,
      view: { width: this.width, height: this.height },
      selected: this.selected,
    });
    this.opts.callbacks.onLabels(labels);
  }

  private readonly onPointerMove = (e: PointerEvent): void => {
    const r = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = e.clientX - r.left;
    this.pointer.y = e.clientY - r.top;
    if (!this.pointer.down) this.pickPending = true;
  };

  private readonly onPointerLeave = (): void => {
    this.pickPending = false;
    if (this.hover !== -1) this.opts.callbacks.onHover(-1, 0, 0);
  };

  private readonly onPointerDown = (e: PointerEvent): void => {
    const r = this.renderer.domElement.getBoundingClientRect();
    this.pointer.down = true;
    this.pristine = false;
    this.pointer.downX = e.clientX - r.left;
    this.pointer.downY = e.clientY - r.top;
    this.pointer.downT = performance.now();
    this.flight.active = false;
  };

  private readonly onPointerUp = (e: PointerEvent): void => {
    const r = this.renderer.domElement.getBoundingClientRect();
    const x = e.clientX - r.left;
    const y = e.clientY - r.top;
    const click = this.pointer.down && Math.hypot(x - this.pointer.downX, y - this.pointer.downY) < 5 && performance.now() - this.pointer.downT < 500 && e.button === 0;
    this.pointer.down = false;
    if (click) this.opts.callbacks.onSelect(this.pickAt(x, y));
  };

  private readonly onWheel = (): void => {
    this.pristine = false;
  };

  private readonly onContextLost =(e: Event): void => {
    e.preventDefault();
    this.opts.callbacks.onContextLost();
  };

  private readonly loop = (now: number): void => {
    if (this.disposed) return;
    this.raf = requestAnimationFrame(this.loop);
    const dt = Math.min(0.1, (now - (this.lastFrameT || now)) / 1000);
    this.lastFrameT = now;

    const f = this.flight;
    if (f.active) {
      const t = Math.min(1, (now - f.t0) / FLIGHT_MS);
      const k = easeInOut(t);
      this.camera.position.lerpVectors(f.fromPos, f.toPos, k);
      this.controls.target.lerpVectors(f.fromTarget, f.toTarget, k);
      if (t >= 1) f.active = false;
      this.markAll();
    }
    this.controls.update();

    if (this.pickPending && now - this.lastPick >= PICK_INTERVAL_MS) {
      this.pickPending = false;
      this.lastPick = now;
      const i = this.pickAt(this.pointer.x, this.pointer.y);
      if (i !== this.hover) {
        if (i >= 0) this.opts.callbacks.onHover(i, this.starScreen[i * 3], this.starScreen[i * 3 + 1]);
        else this.opts.callbacks.onHover(-1, 0, 0);
      }
    }

    if (this.animatingBright && this.brightAttr) {
      const k = 1 - Math.exp(-dt / 0.06);
      const cur = this.shownBright;
      const tgt = this.target.brightness;
      let maxDiff = 0;
      for (let i = 0; i < cur.length; i++) {
        const d = tgt[i] - cur[i];
        cur[i] += d * k;
        const a = d < 0 ? -d : d;
        if (a > maxDiff) maxDiff = a;
      }
      if (maxDiff < 0.004) {
        cur.set(tgt);
        this.animatingBright = false;
      }
      this.brightAttr.needsUpdate = true;
      this.dirty = true;
    }

    if (this.pulseOn && now - this.lastPulse >= PULSE_INTERVAL_MS) {
      this.lastPulse = now;
      this.dirty = true;
    }

    if (this.labelsDirty && now - this.lastLabels >= LABEL_INTERVAL_MS) {
      this.lastLabels = now;
      this.labelsDirty = false;
      this.updateLabels();
    }

    if (this.dirty || this.continuous) {
      this.dirty = false;
      const secs = now / 1000;
      this.starMat.uniforms.uTime.value = secs;
      this.background.position.copy(this.camera.position);
      if (this.bloom) this.bloom.render();
      else this.renderer.render(this.scene, this.camera);
      this.frames++;
    }

    if (now - this.fpsWindowStart >= 1000) {
      const fps = (this.frames * 1000) / (now - this.fpsWindowStart);
      if (this.continuous) this.opts.callbacks.onFps(Math.round(fps));
      // 켜 둔 번짐이 느리면(그리는 중에 30fps 미만이 3초 이어지면) 스스로 끈다
      if (this.bloom && this.frames >= 10 && fps < 30) this.slowWindows++;
      else this.slowWindows = 0;
      if (this.bloom && this.slowWindows >= 3) {
        this.bloom.dispose();
        this.bloom = null;
        this.slowWindows = 0;
        this.dirty = true;
        this.opts.callbacks.onBloomAutoOff();
      }
      this.frames = 0;
      this.fpsWindowStart = now;
    }
  };
}
