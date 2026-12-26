// Two files: loader.js for the business's website, and embed.html, the chat page as one
// document. The API fills in __CONFIG__ for each assistant and allows exactly this
// script and style by their hashes.
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { gzipSync } from "node:zlib";
import { build } from "vite";

const LOADER_LIMIT = 10 * 1024; // gzipped: it loads on other people's pages

async function bundle(entry, name) {
  const result = await build({
    configFile: false,
    logLevel: "warn",
    build: {
      write: false,
      target: "es2022",
      lib: { entry, name, formats: ["iife"] },
    },
  });
  const [{ output }] = [result].flat();
  return output.find((file) => file.type === "chunk").code.trim();
}

const loader = await bundle("src/loader.ts", "SupportWidgetLoader");
const script = await bundle("src/chat/main.ts", "SupportWidget");
const style = await readFile("src/chat/style.css", "utf8");
const page = await readFile("src/chat/page.html", "utf8");

// A function, so "$" in the code is not read as a pattern.
const embed = page
  .replace("__STYLE__", () => style.replace(/\/\*[\s\S]*?\*\//g, "").trim())
  .replace("__SCRIPT__", () => script.replace(/<\/script/gi, "<\\/script"));

const size = gzipSync(loader).length;
if (size > LOADER_LIMIT) throw new Error(`loader.js is ${size} bytes gzipped`);

await rm("dist", { recursive: true, force: true });
await mkdir("dist");
await writeFile("dist/loader.js", `${loader}\n`);
await writeFile("dist/embed.html", embed);
console.log(`loader.js ${size} bytes gzipped, embed.html ${embed.length} bytes`);
