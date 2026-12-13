import { execSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const outDir = path.join(frontendDir, "dist-firebase");
const vtuOutDir = path.join(outDir, "vtu");

const hasApiBase = Boolean((process.env.VITE_API_BASE_URL || "").trim());
const sharedEnv = {
  ...process.env,
  VITE_USE_MOCK_FALLBACK: process.env.VITE_USE_MOCK_FALLBACK || (hasApiBase ? "false" : "true"),
  VITE_VTU_PORTAL_URL: process.env.VITE_VTU_PORTAL_URL || "/vtu/",
  VITE_MAIN_APP_URL: process.env.VITE_MAIN_APP_URL || "/",
};

execSync("npx vite build", { cwd: frontendDir, stdio: "inherit", env: sharedEnv });
execSync("npx vite build --config vite.vtu.config.js", {
  cwd: frontendDir,
  stdio: "inherit",
  env: { ...sharedEnv, VITE_VTU_BASE: "/vtu/" },
});

fs.rmSync(outDir, { recursive: true, force: true });
fs.cpSync(path.join(frontendDir, "dist"), outDir, { recursive: true });
fs.cpSync(path.join(frontendDir, "dist-vtu"), vtuOutDir, { recursive: true });

console.log(`Built unified Firebase bundle into ${outDir}`);
