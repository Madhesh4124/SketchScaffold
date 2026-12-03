import { mkdir, mkdtemp, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { spawnSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const cliPackagePath = join(root, "node_modules", "@excalidraw", "cli", "package.json");
const cliPackage = JSON.parse(await readFile(cliPackagePath, "utf8"));
const cliPath = join(dirname(cliPackagePath), cliPackage.bin.excalidraw);
let rendered = 0;
for (const collection of ["generated", "mined"]) {
  const scenesDirectory = join(root, "eval", collection, "scenes");
  const imageDirectory = join(root, "eval", collection, "images");
  await mkdir(imageDirectory, { recursive: true });
  const scenes = (await readdir(scenesDirectory)).filter((name) => name.endsWith(".excalidraw"));
  if (scenes.length === 0) throw new Error(`No Excalidraw scenes found in ${scenesDirectory}`);

  for (const scene of scenes.sort()) {
    const source = join(scenesDirectory, scene);
    const target = join(imageDirectory, `${scene.replace(/\.excalidraw$/, "")}.png`);
    const renderSource = await makeRenderCopy(source, scene);
    let result;
    try {
      result = spawnSync(process.execPath, [cliPath, "render", renderSource, "--out", target], {
        cwd: root,
        stdio: "inherit",
      });
    } finally {
      await rm(dirname(renderSource), { recursive: true, force: true });
    }
    if (result.error) throw result.error;
    if (result.status !== 0) throw new Error(`Excalidraw CLI failed for ${scene}`);
    rendered += 1;
  }
}

console.log(`Rendered ${rendered} PNGs from Excalidraw scenes.`);

async function makeRenderCopy(source, sceneName) {
  const sceneData = JSON.parse(await readFile(source, "utf8"));
  let normalized = false;
  for (const element of sceneData.elements ?? []) {
    if (element.type !== "arrow" || !Array.isArray(element.points)) continue;
    if (element.width < 0) {
      element.x += element.width;
      element.points = element.points.map(([x, y]) => [x - element.width, y]);
      element.width = Math.abs(element.width);
      normalized = true;
    }
    if (element.height < 0) {
      element.y += element.height;
      element.points = element.points.map(([x, y]) => [x, y - element.height]);
      element.height = Math.abs(element.height);
      normalized = true;
    }
  }

  // The CLI rejects negative arrow dimensions. Keep original source scenes intact;
  // normalize a temporary copy while preserving each arrow's absolute point positions.
  const temporaryDirectory = await mkdtemp(join(tmpdir(), "sketchscaffold-render-"));
  const renderSource = join(temporaryDirectory, sceneName);
  await writeFile(renderSource, JSON.stringify(sceneData), "utf8");
  if (normalized) console.log(`Normalized negative arrow dimensions in render copy of ${sceneName}`);
  return renderSource;
}
