import { build } from "esbuild";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const outHtml = resolve(here, "../../src/sitaka_research/ui/setup_wizard.html");

const result = await build({
  entryPoints: [resolve(here, "main.ts")],
  bundle: true,
  format: "iife",
  platform: "browser",
  target: ["es2022"],
  minify: true,
  write: false,
});

const jsBundle = result.outputFiles[0].text.replace(/<\/script>/gi, "<\\/script>");
const cssText = readFileSync(resolve(here, "styles.css"), "utf8");
const template = readFileSync(resolve(here, "index.html"), "utf8");

const finalHtml = template
  .replace("/* __INLINE_CSS__ */", () => cssText)
  .replace("/* __INLINE_JS__ */", () => jsBundle);

mkdirSync(dirname(outHtml), { recursive: true });
writeFileSync(outHtml, finalHtml, "utf8");
console.log(`Built ${outHtml} (${(Buffer.byteLength(finalHtml, "utf8") / 1024).toFixed(1)} KiB)`);
