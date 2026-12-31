import {
  BoxGeometry,
  CanvasTexture,
  Color,
  CylinderGeometry,
  DirectionalLight,
  Group,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  NeutralToneMapping,
  PCFShadowMap,
  PerspectiveCamera,
  PlaneGeometry,
  PMREMGenerator,
  PointLight,
  Quaternion,
  Scene,
  SRGBColorSpace,
  TorusGeometry,
  Vector3,
  WebGLRenderer,
} from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

/** One order of the shop is one slab. These two numbers are the incident's own. */
const ORDERS = 436;
const IN_BATCH = 40;

const INK = new Color("#14191d");
const WHITE = new Color("#f7f9fa");
const YELLOW = "#ffe100";

const RINGS = 7;
const INNER = 1.02;
const STEP = 0.29;
const RIM = 3.1;
/** Where the waiting command stands, seen from above, and which way it turns. */
const START = Math.PI * 0.66;
const TURN = -1;

const SWEEP_SECONDS = 2.3;
/** The clock of the sweep runs on until the last slab has fallen. */
export const SWEEP_END = SWEEP_SECONDS + 1.3;

/** Everything that can change on one platter. The picture is a pure function of it, so it can run backwards. */
export interface PlatterState {
  /** 0: the batch holds its locks. 1: committed. */
  committed: number;
  /** Seconds since the waiting command was set free. */
  sweep: number;
  /** 1: the waiting command is there. */
  waiting: number;
  /** How far the waiting command has been lifted out. */
  lifted: number;
}

interface Slab {
  radius: number;
  angle: number;
  hit: number;
  batch: boolean;
  spin: Vector3;
  fly: Vector3;
}

const ease = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
const clamp = (value: number, low = 0, high = 1) => Math.min(high, Math.max(low, value));

/** When does the turning command reach this share of the circle? */
function timeOf(share: number): number {
  let low = 0;
  let high = 1;
  for (let i = 0; i < 24; i++) {
    const middle = (low + high) / 2;
    if (ease(middle) < share) low = middle;
    else high = middle;
  }
  return high * SWEEP_SECONDS;
}

function noise(seed: number): number {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
}

function layOut(): Slab[] {
  const radii = Array.from({ length: RINGS }, (_, i) => INNER + i * STEP);
  const total = radii.reduce((sum, r) => sum + r, 0);
  const counts = radii.map((r) => Math.round((ORDERS * r) / total));
  counts[RINGS - 1] += ORDERS - counts.reduce((sum, n) => sum + n, 0);

  const slabs: Slab[] = [];
  radii.forEach((radius, ring) => {
    const gap = 0.15 / radius;
    for (let i = 0; i < counts[ring]; i++) {
      const ahead = gap + ((2 * Math.PI - 2 * gap) * i) / (counts[ring] - 1);
      const n = slabs.length;
      const angle = START + TURN * ahead;
      const out = new Vector3(Math.cos(angle), 0, Math.sin(angle));
      const along = new Vector3(-out.z, 0, out.x).multiplyScalar(TURN);
      slabs.push({
        radius,
        angle,
        hit: timeOf(ahead / (2 * Math.PI)),
        batch: false,
        spin: new Vector3(noise(n) - 0.5, noise(n + 0.3) - 0.5, noise(n + 0.6) - 0.5).multiplyScalar(5),
        fly: along
          .multiplyScalar(1.5 + noise(n + 0.1) * 1.4)
          .add(out.multiplyScalar(0.5 + noise(n + 0.2) * 1.3))
          .add(new Vector3(0, 2.6 + noise(n + 0.4) * 2, 0)),
      });
    }
  });
  // The batch stands directly in the way of the waiting command. That is what a lock is.
  for (const slab of [...slabs].sort((a, b) => a.hit - b.hit).slice(0, IN_BATCH)) slab.batch = true;
  return slabs;
}

const SLABS = layOut();

function bladeTexture(): CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = 420;
  const pen = canvas.getContext("2d")!;
  pen.fillStyle = YELLOW;
  pen.fillRect(0, 0, 1024, 420);
  pen.fillStyle = "#14191d";
  pen.font = '400 92px "Commit Mono", monospace';
  pen.textBaseline = "top";
  pen.fillText("delete from orders", 26, 34, 972);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

function shadowTexture(): CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 256;
  const pen = canvas.getContext("2d")!;
  const fade = pen.createRadialGradient(128, 128, 20, 128, 128, 128);
  fade.addColorStop(0, "rgba(20,25,29,.55)");
  fade.addColorStop(0.62, "rgba(20,25,29,.34)");
  fade.addColorStop(1, "rgba(20,25,29,0)");
  pen.fillStyle = fade;
  pen.fillRect(0, 0, 256, 256);
  return new CanvasTexture(canvas);
}

class Platter {
  readonly group = new Group();
  readonly state: PlatterState = { committed: 0, sweep: 0, waiting: 1, lifted: 0 };
  private readonly slabs: InstancedMesh;
  private readonly blade: Mesh;
  private readonly arm = new Group();
  private readonly glow = new PointLight(YELLOW, 0, 5, 1.6);
  private readonly bladeSkins: MeshStandardMaterial[];

  constructor(texture: CanvasTexture, shadow: CanvasTexture) {
    const metal = new MeshStandardMaterial({ color: "#c3cace", metalness: 0.92, roughness: 0.34 });
    const disc = new Mesh(new CylinderGeometry(RIM, RIM, 0.16, 128), metal);
    disc.position.y = -0.08;
    disc.receiveShadow = true;
    disc.castShadow = true;

    const hub = new Mesh(
      new CylinderGeometry(0.62, 0.66, 0.2, 64),
      new MeshStandardMaterial({ color: "#8f999f", metalness: 0.95, roughness: 0.28 }),
    );
    hub.position.y = 0.1;
    hub.castShadow = hub.receiveShadow = true;
    const cap = new Mesh(
      new CylinderGeometry(0.2, 0.2, 0.12, 48),
      new MeshStandardMaterial({ color: "#2a3238", metalness: 0.8, roughness: 0.4 }),
    );
    cap.position.y = 0.25;
    const edge = new Mesh(
      new TorusGeometry(RIM, 0.035, 12, 160),
      new MeshStandardMaterial({ color: "#eef2f4", metalness: 1, roughness: 0.2 }),
    );
    edge.rotation.x = Math.PI / 2;

    const under = new Mesh(
      new PlaneGeometry(RIM * 2.75, RIM * 2.75),
      new MeshBasicMaterial({ map: shadow, transparent: true, depthWrite: false }),
    );
    under.rotation.x = -Math.PI / 2;
    under.position.set(0.12, -0.55, 0.25);

    this.slabs = new InstancedMesh(
      new BoxGeometry(0.225, 1, 0.075).translate(0, 0.5, 0),
      new MeshStandardMaterial({ roughness: 0.55, metalness: 0 }),
      ORDERS,
    );
    this.slabs.castShadow = this.slabs.receiveShadow = true;
    this.slabs.frustumCulled = false;
    SLABS.forEach((slab, i) => this.slabs.setColorAt(i, slab.batch ? INK : WHITE));

    const length = RIM - 0.62;
    const skin = (map: CanvasTexture | null) =>
      new MeshStandardMaterial({
        color: map ? "#ffffff" : YELLOW,
        map,
        emissive: map ? "#ffffff" : YELLOW,
        emissiveMap: map,
        emissiveIntensity: 0.62,
        roughness: 0.5,
        transparent: true,
      });
    const plain = skin(null);
    const face = skin(texture);
    this.bladeSkins = [plain, face];
    this.blade = new Mesh(new BoxGeometry(length, 1.02, 0.045), [plain, plain, plain, plain, face, face]);
    this.blade.position.set(0.66 + length / 2, 0.55, 0);
    this.blade.castShadow = true;
    this.glow.position.set(1.9, 0.9, 0);
    this.arm.add(this.blade, this.glow);

    this.group.add(under, disc, edge, hub, cap, this.slabs, this.arm);
    this.draw(0);
  }

  private readonly m = new Matrix4();
  private readonly p = new Vector3();
  private readonly q = new Quaternion();
  private readonly turn = new Quaternion();
  private readonly s = new Vector3();
  private static readonly UP = new Vector3(0, 1, 0);

  draw(time: number) {
    const { committed, sweep, waiting, lifted } = this.state;
    SLABS.forEach((slab, i) => {
      const tall = slab.batch ? 0.86 + (0.4 - 0.86) * committed : 0.4;
      const flown = Math.max(0, sweep - slab.hit);
      this.p.set(Math.cos(slab.angle) * slab.radius, 0, Math.sin(slab.angle) * slab.radius);
      this.q.setFromAxisAngle(Platter.UP, -slab.angle);
      let size = 1;
      if (flown > 0) {
        this.p.addScaledVector(slab.fly, flown);
        this.p.y -= 4.6 * flown * flown;
        const speed = slab.spin.length();
        this.turn.setFromAxisAngle(this.s.copy(slab.spin).divideScalar(speed || 1), speed * flown);
        this.q.premultiply(this.turn);
        size = clamp(1 - (flown - 0.55) / 0.6);
      }
      this.s.set(size, tall * size, size);
      this.slabs.setMatrixAt(i, this.m.compose(this.p, this.q, this.s));
    });
    this.slabs.instanceMatrix.needsUpdate = true;

    const turned = ease(clamp(sweep / SWEEP_SECONDS)) * 2 * Math.PI;
    // While it waits it leans on the batch, again and again.
    const lean = sweep === 0 ? Math.max(0, Math.sin(time * 2.6)) ** 6 * 0.022 : 0;
    this.arm.rotation.y = -(START + TURN * (turned + lean));
    const done = clamp((sweep - SWEEP_SECONDS) / 0.4);
    const there = waiting * (1 - lifted) * (1 - done);
    this.arm.position.y = lifted * 1.5;
    this.arm.visible = there > 0.01;
    this.glow.intensity = there * 9;
    for (const material of this.bladeSkins) material.opacity = there;
  }
}

export interface Stage {
  whole: PlatterState;
  disk: PlatterState;
  /** 0: one machine. 1: two copies, side by side. */
  view: { apart: number };
  /** 0 at the top of the page, 1 once the scene has scrolled away. */
  scrolled: number;
}

export function createScene(canvas: HTMLCanvasElement, frame: HTMLElement, still: boolean): Stage {
  const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.toneMapping = NeutralToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;

  const scene = new Scene();
  const studio = new PMREMGenerator(renderer);
  scene.environment = studio.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.62;
  studio.dispose();

  const sun = new DirectionalLight("#ffffff", 2.1);
  sun.position.set(-5, 9, 5);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -8, right: 8, top: 6, bottom: -6, near: 1, far: 24 });
  sun.shadow.radius = 4;
  sun.shadow.bias = -0.0006;
  scene.add(sun);

  const texture = bladeTexture();
  const shadow = shadowTexture();
  const whole = new Platter(texture, shadow);
  const disk = new Platter(texture, shadow);
  scene.add(whole.group, disk.group);

  const camera = new PerspectiveCamera(24, 1, 0.1, 100);
  const stage: Stage = { whole: whole.state, disk: disk.state, view: { apart: 0 }, scrolled: 0 };
  const pointer = { x: 0, y: 0, atX: 0, atY: 0 };
  let distance = 20;
  let spread = 3.6;

  function fit() {
    const box = canvas.getBoundingClientRect();
    const hole = frame.getBoundingClientRect();
    if (!box.width || !box.height) return;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setSize(box.width, box.height, false);
    const narrow = box.width < 700;
    spread = narrow ? 3.3 : 3.75;
    const units = Math.min(hole.width / (2 * (spread + RIM + 0.15)), hole.height / 4.6);
    // The words stand under their platters: each half of the grid is as wide as the platters are apart.
    frame.parentElement!.style.setProperty("--both", `${Math.round(4 * spread * units)}px`);
    distance = box.height / units / (2 * Math.tan((camera.fov * Math.PI) / 360));
    camera.aspect = box.width / box.height;
    camera.setViewOffset(
      box.width,
      box.height,
      box.left + box.width / 2 - (hole.left + hole.width / 2),
      box.top + box.height / 2 - (hole.top + hole.height / 2),
      box.width,
      box.height,
    );
  }
  new ResizeObserver(fit).observe(canvas);
  new ResizeObserver(fit).observe(frame);
  fit();

  addEventListener("pointermove", (event) => {
    if (still || event.pointerType === "touch") return;
    pointer.x = event.clientX / innerWidth - 0.5;
    pointer.y = event.clientY / innerHeight - 0.5;
  });

  let seen = true;
  new IntersectionObserver(([entry]) => (seen = entry.isIntersecting)).observe(canvas);

  renderer.setAnimationLoop((now) => {
    if (!seen) return;
    const time = still ? 0 : now / 1000;
    pointer.atX += (pointer.x - pointer.atX) * 0.05;
    pointer.atY += (pointer.y - pointer.atY) * 0.05;
    whole.group.position.x = -spread * stage.view.apart;
    disk.group.position.x = spread * stage.view.apart;
    disk.group.visible = stage.view.apart > 0.001;
    // Scrolling lifts the eye until both platters are seen from above.
    const level = 0.56;
    const height = level + pointer.atY * 0.1 + stage.scrolled * 0.6;
    const side = pointer.atX * 0.16;
    camera.position.set(
      Math.sin(side) * Math.cos(height) * distance,
      Math.sin(height) * distance,
      Math.cos(side) * Math.cos(height) * distance,
    );
    // Seen from above a platter is taller. It grows upwards, away from the words below it.
    const grown = (Math.sin(level + stage.scrolled * 0.6) - Math.sin(level)) * RIM;
    camera.lookAt(0, 0.1, 0);
    camera.translateY(-grown);
    whole.draw(time);
    disk.draw(time);
    renderer.render(scene, camera);
  });
  return stage;
}
