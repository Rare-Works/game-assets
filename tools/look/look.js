// The 3D view of the browse page. Built into game_assets/look.min.js, see README.md here.
import { AmbientLight, AnimationMixer, Box3, Color, DirectionalLight, LoopRepeat, PerspectiveCamera, Scene, SkeletonHelper, Timer, Vector3, WebGLRenderer } from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";

/** Shows a .glb in the box. -> {clips: their names, play(number), stop()} */
export async function look(box, data) {
  const { scene: model, animations } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(data, "");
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

  const renderer = new WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  box.replaceChildren(renderer.domElement);
  const camera = new PerspectiveCamera(40, 1, reach / 100, reach * 100), light = new DirectionalLight("#ffffff", 3);
  camera.position.set(0.6, 0.45, 1).normalize().multiplyScalar(reach * 3.1).add(middle);
  light.position.set(0.5, 1, 0.8);  // it moves with the camera, so no side is ever dark
  camera.add(light); scene.add(camera);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.copy(middle); controls.enableDamping = true; controls.minDistance = reach / 5; controls.maxDistance = reach * 20;

  const fit = () => {
    const { clientWidth: w, clientHeight: h } = box;
    if (w && h) { renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); }
  };
  const watch = new ResizeObserver(fit), mixer = new AnimationMixer(model), timer = new Timer();
  watch.observe(box); fit();
  const spot = new Vector3(), way = new Vector3(), one = new Vector3();
  const where = () => { spot.set(0, 0, 0); bones.forEach(b => spot.add(b.getWorldPosition(one))); return spot.divideScalar(bones.length || 1); };
  const was = where().clone();
  renderer.setAnimationLoop(now => {
    timer.update(now); mixer.update(timer.getDelta());
    way.copy(where()).sub(was).setY(0); was.copy(spot);  // the view goes along with a character that runs off
    controls.target.add(way); camera.position.add(way);
    controls.update(); renderer.render(scene, camera);
  });

  return {
    clips: animations.map((a, n) => a.name || `Animation ${n + 1}`),
    play(n) { mixer.stopAllAction(); if (animations[n]) mixer.clipAction(animations[n]).reset().setLoop(LoopRepeat).play(); },
    stop() {
      renderer.setAnimationLoop(null); watch.disconnect(); controls.dispose(); mixer.stopAllAction();
      scene.traverse(o => { o.geometry?.dispose(); [o.material].flat().forEach(m => { if (m) { Object.values(m).forEach(v => v?.isTexture && v.dispose()); m.dispose(); } }); });
      renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove();
    },
  };
}
