// Experiment only. Generates a two-colour cloth with unequal texture scale above and below the waist.
import { Document, NodeIO } from "@gltf-transform/core";
import { compactPrimitive } from "@gltf-transform/functions";
import { MeshoptSimplifier as simplify } from "meshoptimizer";
import sharp from "sharp";

const io = new NodeIO();
const doc = new Document();
const buffer = doc.createBuffer();
const pos = [], uv = [], indices = [], locks = [];
const n = Number(process.argv[2] || 16);
for (let row = 0; row <= n; row++) {
    for (let col = 0; col <= n; col++) {
        const x = col / n, y = row / n;
        pos.push(x, y, 0);
        uv.push(x, .5 + (y - .5) * (y < .5 ? .9 : .3));
        locks.push(Number(row === n / 2));
        if (row && col) {
            const j = row * (n + 1) + col;
            indices.push(j - n - 2, j - n - 1, j - 1, j - 1, j - n - 1, j);
        }
    }
}
const pixels = Buffer.alloc(64 * 64 * 3);
pixels.fill(Buffer.from([28, 54, 83]), 0, pixels.length / 2);
pixels.fill(Buffer.from([219, 52, 48]), pixels.length / 2);
const image = await sharp(pixels, {raw: {width:64, height:64, channels:3}}).png().toBuffer();
const texture = doc.createTexture().setImage(image).setMimeType("image/png");
const mat = doc.createMaterial().setDoubleSided(true).setBaseColorTexture(texture).setMetallicFactor(0);
const accessor = (data, type) => doc.createAccessor().setBuffer(buffer).setType(type).setArray(data);
const prim = doc.createPrimitive().setMaterial(mat)
    .setAttribute("POSITION", accessor(new Float32Array(pos), "VEC3"))
    .setAttribute("TEXCOORD_0", accessor(new Float32Array(uv), "VEC2"))
    .setIndices(accessor(new Uint16Array(indices), "SCALAR"));
doc.createScene().addChild(doc.createNode().setMesh(doc.createMesh().addPrimitive(prim)));
await io.write("source.glb", doc);

await simplify.ready;
for (const mode of ["uv", "locked"]) {
    const [faces] = simplify.simplifyWithAttributes(new Uint32Array(indices), new Float32Array(pos), 3,
        new Float32Array(uv), 2, [.5, .5], mode === "locked" ? new Uint8Array(locks) : null,
        indices.length / 2, .01);
    const copy = await io.read("source.glb");
    const mesh = copy.getRoot().listMeshes()[0].listPrimitives()[0];
    mesh.getIndices().setArray(new Uint16Array(faces));
    compactPrimitive(mesh);
    await io.write(mode + ".glb", copy);
}
