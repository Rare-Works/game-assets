// The 3D view of the browse page. Built into game_assets/look.min.js, see README.md here.
import {
  ACESFilmicToneMapping, AmbientLight, AnimationMixer, Box3, BoxGeometry, CanvasTexture, Color, DataUtils, DirectionalLight, EquirectangularReflectionMapping, LoadingManager, LoopRepeat, Mesh, MeshMatcapMaterial,
  MeshStandardMaterial, PerspectiveCamera, PlaneGeometry, PMREMGenerator, RepeatWrapping, Scene, SkeletonHelper, SphereGeometry, SRGBColorSpace, Timer, Vector3, WebGLRenderer,
} from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { DRACOLoader } from "three/examples/jsm/loaders/DRACOLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { EXRLoader } from "three/examples/jsm/loaders/EXRLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { HDRLoader } from "three/examples/jsm/loaders/HDRLoader.js";
import { KTX2Loader } from "three/examples/jsm/loaders/KTX2Loader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";

async function read(data, renderer, decoder) {
  const manager = new LoadingManager().setURLModifier(url => /^(blob|data):/.test(url) ? url : decoder(url.split("/").pop()));
  const draco = new DRACOLoader(manager).setDecoderPath("/"), ktx2 = new KTX2Loader(manager).setTranscoderPath("/").detectSupport(renderer);
  if (new TextDecoder().decode(data.slice(20, 20 + new DataView(data).getUint32(12, true))).includes("KHR_texture_basisu")) {
    await ktx2.init();
    const code = await (await fetch(ktx2.workerSourceURL)).text();
    ktx2.workerPool.setWorkerCreator(() => {  // its own way starts it under the rule of the page, which forbids what this decoder does
      const worker = new Worker(decoder("ktx2_worker.js")), transcoderBinary = ktx2.transcoderBinary.slice(0);
      worker.postMessage(code);
      worker.postMessage({ type: "init", config: ktx2.workerConfig, transcoderBinary }, [transcoderBinary]);
      return worker;
    });
  }
  try {
    return await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).setDRACOLoader(draco).setKTX2Loader(ktx2).parseAsync(data, "");
  } finally { draco.dispose(); ktx2.dispose(); }
}

/** Shows a .glb in the box. decoder(file name) -> where the page gets that file. -> {clips: their names, play(number), stop()} */
export async function look(box, data, decoder) {
  const renderer = new WebGLRenderer({ antialias: true });
  try { return show(box, renderer, await read(data, renderer, decoder)); } catch (e) { renderer.dispose(); renderer.forceContextLoss(); throw e; }
}

function show(box, renderer, { scene: model, animations }) {
  let body = false;
  const bones = [];
  model.traverse(o => { body ||= o.isMesh || o.isPoints || o.isLine; if (o.isBone) bones.push(o); });
  if (!body && !bones.length && !animations.length) throw Error("There is nothing to see in this file.");

  const scene = new Scene(), size = new Vector3(), middle = new Vector3();
  scene.background = new Color("#3a3d42");
  scene.add(model, new AmbientLight("#ffffff", 2.2));
  scene.updateMatrixWorld(true);
  const bounds = new Box3().setFromObject(model);
  if (!body) {  // clips alone: their skeleton shows the move
    scene.add(new SkeletonHelper(model));
    model.traverse(o => bounds.expandByPoint(o.getWorldPosition(new Vector3())));
  }
  bounds.getSize(size); bounds.getCenter(middle);
  const reach = size.length() / 2 || 1;

  const camera = new PerspectiveCamera(40, 1, reach / 100, reach * 100), light = new DirectionalLight("#ffffff", 3);
  camera.position.set(0.6, 0.45, 1).normalize().multiplyScalar(reach * 3.1).add(middle);
  light.position.set(0.5, 1, 0.8);  // it moves with the camera, so no side is ever dark
  camera.add(light); scene.add(camera);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.copy(middle); controls.enableDamping = true; controls.minDistance = reach / 5; controls.maxDistance = reach * 20;

  const mixer = new AnimationMixer(model), timer = new Timer();
  const spot = new Vector3(), way = new Vector3(), one = new Vector3();
  const where = () => { spot.set(0, 0, 0); bones.forEach(b => spot.add(b.getWorldPosition(one))); return spot.divideScalar(bones.length || 1); };
  const was = where().clone();
  const stop = run(box, renderer, scene, camera, controls, now => {
    timer.update(now); mixer.update(timer.getDelta());
    way.copy(where()).sub(was).setY(0); was.copy(spot);  // the view goes along with a character that runs off
    controls.target.add(way); camera.position.add(way);
  });

  return {
    clips: animations.map((a, n) => a.name || `Animation ${n + 1}`),
    play(n) { mixer.stopAllAction(); if (animations[n]) mixer.clipAction(animations[n]).reset().setLoop(LoopRepeat).play(); },
    stop() { mixer.stopAllAction(); stop(); },
  };
}

/** Draws the scene in the box until the function it returns is called. */
function run(box, renderer, scene, camera, controls, each) {
  const fit = () => {
    const { clientWidth: w, clientHeight: h } = box;
    if (w && h) { renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); }
  };
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  box.replaceChildren(renderer.domElement);
  const watch = new ResizeObserver(fit);
  watch.observe(box); fit();
  renderer.setAnimationLoop(now => { each?.(now); controls.update(); renderer.render(scene, camera); });
  return () => {
    renderer.setAnimationLoop(null); watch.disconnect(); controls.dispose();
    scene.background?.dispose?.(); scene.environment?.dispose();
    scene.traverse(o => { o.geometry?.dispose(); [o.material].flat().forEach(m => { if (m) { Object.values(m).forEach(v => v?.isTexture && v.dispose()); m.dispose(); } }); });
    renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove();
  };
}

async function picture(blob, colors) {
  const texture = new CanvasTexture(await createImageBitmap(blob, { imageOrientation: "flipY", premultiplyAlpha: "none", colorSpaceConversion: "none" }));
  texture.flipY = false;
  if (colors) texture.colorSpace = SRGBColorSpace;
  return texture;
}

const MAPS = { color: "map", normal: "normalMap", roughness: "roughnessMap", metalness: "metalnessMap", ao: "aoMap", emission: "emissiveMap", opacity: "alphaMap" };
const SHAPES = { Ball: [() => new SphereGeometry(1, 96, 64), 4, 2], Cube: [() => new BoxGeometry(1.5, 1.5, 1.5), 1, 1], "Flat, repeated": [() => new PlaneGeometry(6, 6).rotateX(-Math.PI / 2), 4, 4] };

/** Shows a surface. files: {color: a picture, normal: ..., or matcap: ...} -> {clips: the shapes, play(number), stop()} */
export async function surface(box, files) {
  const maps = {};
  for (const [name, blob] of Object.entries(files)) if (MAPS[name] || name === "matcap") maps[name] = await picture(blob, ["color", "emission", "matcap"].includes(name));
  const renderer = new WebGLRenderer({ antialias: true }), scene = new Scene(), camera = new PerspectiveCamera(40, 1, 0.01, 100), light = new DirectionalLight("#ffffff", 2.5), room = new RoomEnvironment(), soft = new PMREMGenerator(renderer);
  scene.background = new Color("#3a3d42"); scene.environment = soft.fromScene(room, 0.04).texture; scene.environmentIntensity = 0.7;  // metal is black with nothing to reflect
  soft.dispose(); room.dispose();
  for (const map of Object.values(maps)) if (map !== maps.matcap) { map.wrapS = map.wrapT = RepeatWrapping; map.anisotropy = renderer.capabilities.getMaxAnisotropy(); }
  const material = maps.matcap ? new MeshMatcapMaterial({ matcap: maps.matcap }) : new MeshStandardMaterial({
    ...Object.fromEntries(Object.entries(maps).map(([name, map]) => [MAPS[name], map])), roughness: maps.roughness ? 1 : 0.8, metalness: maps.metalness ? 1 : 0,
    ...maps.emission && { emissive: "#ffffff" }, ...maps.opacity && { alphaTest: 0.5 },
  });
  const mesh = new Mesh(undefined, material);
  light.position.set(-1.5, 1.2, 0.5);  // from the side, so what stands out does; it moves with the camera
  camera.add(light); scene.add(mesh, camera);
  camera.position.set(0, 0.9, 3.4);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.minDistance = 1.2; controls.maxDistance = 12;
  const names = maps.matcap ? ["Ball"] : Object.keys(SHAPES);
  return {
    clips: names,
    play(n) {
      const [shape, across, up] = SHAPES[names[n]];
      mesh.geometry.dispose(); mesh.geometry = shape();
      Object.values(maps).forEach(map => map.repeat.set(across, up));
    },
    stop: run(box, renderer, scene, camera, controls),
  };
}

/** How much light to let in, like a camera: every site stores its skies at another brightness. */
function exposure({ data, width, height }) {
  const channels = data.length / (width * height), light = n => data instanceof Uint16Array ? DataUtils.fromHalfFloat(data[n]) : data[n];
  let sum = 0, seen = 0;
  for (let pixel = 0; pixel < width * height; pixel += 211, seen++) {
    const n = pixel * channels;
    sum += Math.log(1e-4 + (channels < 3 ? light(n) : 0.21 * light(n) + 0.72 * light(n + 1) + 0.07 * light(n + 2)));
  }
  return Math.min(16, Math.max(0.1, 0.18 / Math.exp(sum / seen)));
}

/** Shows a sky from the inside. type: hdr, exr, or anything else for a plain picture. -> {clips: [], play(), stop()} */
export async function sky(box, blob, type) {
  let texture;
  if (type === "hdr" || type === "exr") {
    const url = URL.createObjectURL(blob);
    try { texture = await new (type === "hdr" ? HDRLoader : EXRLoader)().loadAsync(url); } finally { URL.revokeObjectURL(url); }
  } else texture = await picture(blob, true);
  const { width, height } = texture.image;
  if (Math.abs(width / height - 2) > 0.1) { texture.dispose(); throw Error("This picture doesn't go all the way around."); }
  texture.mapping = EquirectangularReflectionMapping;
  const renderer = new WebGLRenderer({ antialias: true }), scene = new Scene(), camera = new PerspectiveCamera(75, 1, 0.01, 10);
  if (texture.image.data) { renderer.toneMapping = ACESFilmicToneMapping; renderer.toneMappingExposure = exposure(texture.image); }  // brighter than a screen can show
  scene.background = texture;
  camera.position.set(0, -0.01, 0.1);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.enableZoom = controls.enablePan = false; controls.rotateSpeed = -0.4;  // the picture goes along with the hand
  renderer.domElement.addEventListener("wheel", e => { e.preventDefault(); camera.fov = Math.min(100, Math.max(25, camera.fov + e.deltaY * 0.03)); camera.updateProjectionMatrix(); }, { passive: false });
  return { clips: [], play() {}, stop: run(box, renderer, scene, camera, controls) };
}
