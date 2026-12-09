'use client';

import { useEffect, useRef, type RefObject } from 'react';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

export type Phase = 'idle' | 'listening' | 'thinking' | 'talking' | 'happy';

type Model = 'quetzal' | 'axolotl';

type ModelConfig = {
  url: string;
  yaw: number; // base rotation so the face points at the camera
  range: number; // how far the body turns to follow the cursor
  headY: number;
  bubbleX: number;
  wave: string; // GLSL injected after <begin_vertex>
};

const MODELS: Record<Model, ModelConfig> = {
  quetzal: {
    url: '/models/quetzal.glb',
    yaw: 1.15,
    range: 0.85,
    headY: 0.42,
    bubbleX: 0.08,
    // The body runs along x: the head (-x) stays still, the tail (+x) undulates.
    wave:
      'float w = smoothstep(-0.12, 0.48, position.x); transformed.z += sin(position.x*9.0 - uTime*3.2) * 0.035 * w * uAmp; transformed.y += sin(position.x*7.0 - uTime*3.2) * 0.012 * w * uAmp;',
  },
  axolotl: {
    url: '/models/axolotl.glb',
    yaw: Math.PI,
    range: 0.7,
    headY: 0.5,
    bubbleX: 0.12,
    // Gills (outer, upper vertices) wiggle; the tail (behind, low) sways.
    wave:
      'float g = clamp((abs(position.x) - 0.27) * 7.0, 0.0, 1.0) * step(-0.05, position.y); transformed.y += sin(uTime*4.0 + position.y*12.0 + sign(position.x)) * 0.022 * g * uAmp; float t = clamp((position.z - 0.12) * 6.0, 0.0, 1.0) * step(position.y, -0.18); transformed.x += sin(uTime*2.6) * 0.035 * t * uAmp;',
  },
};

type MascotProps = {
  model: Model;
  label: string;
  phase?: Phase;
  /** While listening, the mascot turns towards this element instead of the cursor. */
  watch?: RefObject<HTMLElement | null>;
  /** Rise and spin in the first time it scrolls into view. */
  entrance?: boolean;
  className?: string;
};

function spriteFrom(w: number, h: number, draw: (g: CanvasRenderingContext2D) => void, sx: number, sy: number) {
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  draw(canvas.getContext('2d')!);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false, toneMapped: false }));
  sprite.scale.set(sx, sy, 1);
  sprite.userData.base = [sx, sy];
  return sprite;
}

function blob(g: CanvasRenderingContext2D, circles: [number, number, number][], line: number) {
  g.lineWidth = line;
  g.strokeStyle = '#c9cdd3';
  g.fillStyle = '#ffffff';
  for (const [x, y, r] of circles) {
    g.beginPath();
    g.arc(x, y, r, 0, Math.PI * 2);
    g.stroke();
  }
  for (const [x, y, r] of circles) {
    g.beginPath();
    g.arc(x, y, r, 0, Math.PI * 2);
    g.fill();
  }
}

/** A comic thought bubble: two puffs rising into a cloud with an ellipsis. Sprites always face the camera. */
function thoughtBubble() {
  const group = new THREE.Group();
  const puff = (r: number) => spriteFrom(64, 64, (g) => blob(g, [[32, 32, 26]], 6), r, r);
  const cloud = spriteFrom(
    320,
    200,
    (g) => {
      blob(g, [[160, 104, 62], [96, 116, 46], [224, 116, 46], [122, 72, 44], [196, 74, 46], [160, 140, 40], [60, 126, 30], [262, 126, 30]], 10);
      g.fillStyle = '#0040dc';
      for (const x of [124, 160, 196]) {
        g.beginPath();
        g.arc(x, 108, 11, 0, Math.PI * 2);
        g.fill();
      }
    },
    0.34,
    0.21,
  );
  const small = puff(0.045);
  const medium = puff(0.07);
  medium.position.set(0.06, 0.08, 0);
  cloud.position.set(0.2, 0.26, 0);
  group.add(small, medium, cloud);
  group.visible = false;
  return group;
}

function scaleSprite(sprite: THREE.Object3D, v: number) {
  const [bx, by] = sprite.userData.base as [number, number];
  sprite.scale.set(bx * v + 1e-4, by * v + 1e-4, 1);
}

export default function Mascot({ model, label, phase = 'idle', watch, entrance = false, className }: MascotProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const phaseRef = useRef<Phase>(phase);
  const phaseStart = useRef(0);

  useEffect(() => {
    if (phaseRef.current !== phase) {
      phaseRef.current = phase;
      phaseStart.current = performance.now();
    }
  }, [phase]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const cfg = MODELS[model];
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(28, 1, 0.1, 20);
    camera.position.set(0, 0.2, 3.35);
    camera.lookAt(0, -0.02, 0);
    scene.add(new THREE.HemisphereLight(0xffffff, 0xdfe3ea, 1.6));
    const key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(1.5, 2.5, 2.5);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0xcfe0ff, 0.8);
    rim.position.set(-2, 1, -2);
    scene.add(rim);

    // Soft contact shadow under the toy.
    const shadowCanvas = document.createElement('canvas');
    shadowCanvas.width = shadowCanvas.height = 128;
    const sg = shadowCanvas.getContext('2d')!;
    const grad = sg.createRadialGradient(64, 64, 0, 64, 64, 64);
    grad.addColorStop(0, 'rgba(17,17,18,.28)');
    grad.addColorStop(1, 'rgba(17,17,18,0)');
    sg.fillStyle = grad;
    sg.fillRect(0, 0, 128, 128);
    const shadow = new THREE.Mesh(
      new THREE.PlaneGeometry(1.3, 0.5),
      new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(shadowCanvas), transparent: true, depthWrite: false }),
    );
    shadow.rotation.x = -Math.PI / 2;
    shadow.position.y = -0.47;
    scene.add(shadow);

    const pivot = new THREE.Group();
    scene.add(pivot);
    const bubble = thoughtBubble();
    scene.add(bubble);

    const uniforms = { uTime: { value: 0 }, uAmp: { value: 1 } };
    let loaded = false;
    let disposed = false;
    new GLTFLoader().load(cfg.url, (gltf) => {
      if (disposed) return;
      const root = gltf.scene;
      root.rotation.y = cfg.yaw;
      root.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        if (!mesh.isMesh) return;
        const mat = mesh.material as THREE.MeshStandardMaterial;
        mat.roughness = 0.55;
        mat.metalness = 0;
        mat.onBeforeCompile = (shader) => {
          Object.assign(shader.uniforms, uniforms);
          shader.vertexShader =
            'uniform float uTime; uniform float uAmp;\n' +
            shader.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>\n${cfg.wave}`);
        };
        mat.customProgramCacheKey = () => model;
      });
      pivot.add(root);
      loaded = true;
      canvas.dataset.ready = 'true';
    });

    const pointer = { x: 0, y: 0 };
    const onPointer = (e: PointerEvent) => {
      pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
      pointer.y = (e.clientY / window.innerHeight) * 2 - 1;
    };
    window.addEventListener('pointermove', onPointer, { passive: true });

    // Only render while on screen; the entrance plays the first time it shows.
    let visible = false;
    let entryStart = -1;
    const observer = new IntersectionObserver(
      ([entry]) => {
        visible = entry.isIntersecting;
      },
      { threshold: 0.15 },
    );
    observer.observe(canvas);

    const look = { x: 0, y: 0 };
    const clock = new THREE.Clock();
    let raf = 0;

    const frame = () => {
      raf = requestAnimationFrame(frame);
      const dt = Math.min(clock.getDelta(), 0.05);
      const t = clock.elapsedTime;
      if (!visible || !loaded) return;
      if (entryStart < 0) entryStart = t;

      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      if (canvas.width !== Math.round(width * renderer.getPixelRatio())) {
        renderer.setSize(width, height, false);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
      }

      const state = phaseRef.current;
      const stateT = (performance.now() - phaseStart.current) / 1000;
      uniforms.uTime.value = reduce ? 0 : t;
      uniforms.uAmp.value = reduce ? 0 : state === 'talking' ? 1.6 : state === 'happy' ? 1.4 : 1;

      // Aim: the cursor, or the text box while listening.
      let tx = pointer.x;
      let ty = pointer.y;
      const target = watch?.current;
      if (state === 'listening' && target) {
        const a = canvas.getBoundingClientRect();
        const b = target.getBoundingClientRect();
        tx = (b.left + b.width / 2 - (a.left + a.width / 2)) / (a.width * 0.6);
        ty = (b.top + b.height / 2 - (a.top + a.height / 2)) / (a.height * 0.6);
        tx = Math.max(-1.3, Math.min(1.3, tx));
        ty = Math.max(-1, Math.min(1, ty));
      }
      const k = 1 - Math.pow(0.0005, dt);
      look.x += ((reduce ? 0 : tx) * cfg.range - look.x) * k;
      look.y += ((reduce ? 0 : ty) * 0.22 - look.y) * k;

      let y = 0;
      let sx = 1;
      let sy = 1;
      let rz = 0;
      let rx = look.y;
      let ry = look.x;
      if (!reduce) {
        y = Math.sin(t * 1.6) * 0.022;
        const breath = Math.sin(t * 2.1) * 0.018;
        sy = 1 + breath;
        sx = 1 - breath * 0.5;
        if (state === 'listening') {
          const l = Math.min(stateT / 0.4, 1);
          rz = 0.1 * l;
          rx += 0.2 * l;
          y = y * 0.4 - 0.02 * l;
        }
        if (state === 'thinking') {
          ry += Math.sin(t * 1.2) * 0.25;
          rz = -0.06;
        }
        if (state === 'talking') {
          const q = Math.abs(Math.sin(t * 9));
          sy *= 1 + q * 0.05;
          sx *= 1 - q * 0.025;
        }
        if (state === 'happy') {
          const h = Math.abs(Math.sin(t * 5.5));
          y += h * 0.12;
          sy *= 1 + (h < 0.2 ? -0.06 : 0.03);
          if (stateT < 0.6) ry += (stateT / 0.6) * Math.PI * 2;
        }
      }

      let scale = 1;
      if (entrance && !reduce) {
        const e = Math.min((t - entryStart) / 1.1, 1);
        const eased = 1 - Math.pow(1 - e, 3);
        y += -(1 - eased) * 0.7 + Math.sin(e * Math.PI) * 0.12;
        ry += (1 - eased) * Math.PI * 1.5;
        scale = 0.4 + 0.6 * eased;
      }

      pivot.position.y = y;
      pivot.scale.set(sx * scale, sy * scale, sx * scale);
      pivot.rotation.set(rx, ry, rz);
      shadow.scale.setScalar((1 - y * 1.5) * scale);

      bubble.visible = state === 'thinking';
      if (bubble.visible) {
        bubble.position.set(cfg.bubbleX, cfg.headY - 0.14 + y, 0.1);
        const [small, medium, cloud] = bubble.children;
        const pop = (delay: number) => Math.min(Math.max((stateT - delay) / 0.25, 0), 1);
        const ease = (v: number) => 1 - Math.pow(1 - v, 3);
        scaleSprite(small, ease(pop(0)));
        scaleSprite(medium, ease(pop(0.2)));
        scaleSprite(cloud, ease(pop(0.4)) * (reduce ? 1 : 1 + Math.sin(t * 3) * 0.04));
        cloud.position.y = 0.26 + (reduce ? 0 : Math.sin(t * 1.5) * 0.015);
      }

      renderer.render(scene, camera);
    };
    raf = requestAnimationFrame(frame);

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      observer.disconnect();
      window.removeEventListener('pointermove', onPointer);
      scene.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        mesh.geometry?.dispose?.();
        const mat = mesh.material as THREE.Material | THREE.Material[] | undefined;
        (Array.isArray(mat) ? mat : mat ? [mat] : []).forEach((m) => {
          (m as THREE.MeshStandardMaterial).map?.dispose();
          m.dispose();
        });
      });
      renderer.dispose();
    };
  }, [model, entrance, watch]);

  return <canvas ref={canvasRef} className={className} role="img" aria-label={label} />;
}
