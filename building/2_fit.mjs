// Step 2: puts Pekora on GTA VI's skeleton with the VicePeds importer's own fitting code (MIT, FrosttysBots), without its
// window. Bundled first with esbuild: the paths @viceped/... are the importer's src folder.
import { readFileSync, writeFileSync } from "node:fs";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { GLTFExporter } from "three/addons/exporters/GLTFExporter.js";
import { describeSource } from "@viceped/source.js";
import { autoMap, SLOTS } from "@viceped/bonemap.js";
import { fit } from "@viceped/fit.js";
import { TARGETS } from "@viceped/skeleton.js";

globalThis.self = globalThis;
globalThis.FileReader = class {
  readAsArrayBuffer(blob) { blob.arrayBuffer().then((b) => { this.result = b; this.onloadend?.(); this.onload?.(); }); }
};
const [, , input, output, tall] = process.argv; // tall: her height in metres, or nothing for the model's own
const bytes = readFileSync(input);
const gltf = await new GLTFLoader().parseAsync(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length), "");
const src = describeSource({ root: gltf.scene, animations: [], fileName: "Pekora.glb", name: "Pekora" });
const target = TARGETS.male; // the only one the character builder takes; her own proportions are kept
const map = autoMap(src.info, target);
console.log("mapped", map.size, "of", SLOTS.length, "| not mapped:", SLOTS.filter((s) => !map.has(s.id)).map((s) => s.id).join(" ") || "none");
const f = fit(src, map, target, tall ? { heightMode: "custom", height: Number(tall) } : { heightMode: "model" });
for (const r of f.report) console.log(`[${r.level}] ${r.text}`);
let tris = 0, off = 0;
for (const m of f.meshes) {
  const g = m.geometry, W = g.attributes.skinWeight;
  tris += (g.index ? g.index.count : g.attributes.position.count) / 3;
  for (let v = 0; v < W.count; v++) off = Math.max(off, Math.abs(W.getX(v) + W.getY(v) + W.getZ(v) + W.getW(v) - 1));
  console.log(" ", m.name, m.material.name, g.attributes.position.count, "points");
}
console.log("triangles", tris, "| worst weight sum error", off.toExponential(1), "| height", f.height.toFixed(3));
writeFileSync(output, new Uint8Array(await new GLTFExporter().parseAsync(f.root, { binary: true, onlyVisible: false })));
