// 빛 번짐(선택 기능). 켤 때만 불러온다(동적 import). 강도 0.6, 반지름 0.4, 임계값 0.2.
import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";

export interface BloomHandle {
  render(): void;
  setSize(w: number, h: number): void;
  dispose(): void;
}

export function createBloom(renderer: THREE.WebGLRenderer, scene: THREE.Scene, camera: THREE.Camera, w: number, h: number): BloomHandle {
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(w, h), 0.6, 0.4, 0.2));
  composer.setSize(w, h);
  return {
    render: () => composer.render(),
    setSize: (nw, nh) => composer.setSize(nw, nh),
    dispose: () => composer.dispose(),
  };
}
