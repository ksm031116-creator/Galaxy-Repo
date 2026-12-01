// three.js 엔진의 생명 주기만 맡는 얇은 React 껍데기. 엔진 코드는 처음 쓸 때 불러온다(다른 화면이 가볍도록).
import { useEffect, useRef } from "react";
import type { EngineCallbacks, EngineOptions, GalaxyEngine } from "../engine";

/** 엔진을 바꿔 끼운다(시험용). 주지 않으면 three.js 엔진을 처음 쓸 때 불러온다. */
export type EngineFactory = (host: HTMLElement, opts: EngineOptions) => GalaxyEngine;

interface Props {
  continuous: boolean;
  reducedMotion: boolean;
  callbacks: EngineCallbacks;
  label: string;
  onEngine: (engine: GalaxyEngine | null) => void;
  createEngine?: EngineFactory;
}

export function GalaxyCanvas({ continuous, reducedMotion, callbacks, label, onEngine, createEngine }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const cb = useRef(callbacks);
  cb.current = callbacks;
  const initial = useRef({ continuous, reducedMotion, onEngine, createEngine });

  useEffect(() => {
    let cancelled = false;
    let engine: GalaxyEngine | null = null;
    const proxy: EngineCallbacks = {
      onHover: (i, x, y) => cb.current.onHover(i, x, y),
      onSelect: (i) => cb.current.onSelect(i),
      onLabels: (l) => cb.current.onLabels(l),
      onFps: (f) => cb.current.onFps(f),
      onBloomAutoOff: () => cb.current.onBloomAutoOff(),
      onContextLost: () => cb.current.onContextLost(),
    };
    void (async () => {
      try {
        const opts = { reducedMotion: initial.current.reducedMotion, continuous: initial.current.continuous, callbacks: proxy };
        const make = initial.current.createEngine;
        if (make) {
          if (cancelled || !host.current) return;
          engine = make(host.current, opts);
        } else {
          const { ThreeGalaxyEngine } = await import("../three/threeEngine");
          if (cancelled || !host.current) return;
          engine = new ThreeGalaxyEngine(host.current, opts);
        }
        initial.current.onEngine(engine);
      } catch {
        if (!cancelled) cb.current.onContextLost();
      }
    })();
    return () => {
      cancelled = true;
      engine?.dispose();
      initial.current.onEngine(null);
    };
  }, []);

  return <div ref={host} className="galaxy-canvas" role="img" aria-label={label} />;
}
