import { spawn } from "node:child_process";
import { mkdir, readFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";
import { chromium } from "@playwright/test";

const root = path.resolve(new URL("..", import.meta.url).pathname);
const demo = JSON.parse(await readFile(path.join(root, "e2e/demo-data.json"), "utf8"));
const baseUrl = process.env.CAPTURE_BASE_URL || "http://127.0.0.1:4173";
const outputDirectory = path.resolve(process.env.SCREENSHOT_DIR || path.join(root, "screenshots"));
let server;
let browser;

async function waitForServer() {
  for (let attempt = 0; attempt < 80; attempt += 1) {
    try {
      const response = await fetch(baseUrl);
      if (response.ok) return;
    } catch {
      /* The development server is still starting. */
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`Timed out waiting for ${baseUrl}`);
}

try {
  if (!process.env.CAPTURE_BASE_URL) {
    const viteEntry = path.join(root, "node_modules", "vite", "bin", "vite.js");
    server = spawn(process.execPath, [viteEntry, "--host", "127.0.0.1"], {
      cwd: root,
      stdio: "ignore",
    });
    await waitForServer();
  }

  browser = await chromium.launch();
  await mkdir(outputDirectory, { recursive: true });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    colorScheme: "light",
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();
  const prepareCapture = async () => {
    await page.waitForTimeout(150);
    await page.evaluate(() => {
      window.scrollTo(0, 0);
      const active = document.activeElement;
      if (active instanceof HTMLElement) active.blur();
    });
    await page.waitForTimeout(50);
  };
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const apiPath = url.pathname.replace("/api/v1", "");
    const reply = (body) =>
      route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
    if (apiPath === "/auth/refresh") return reply(demo.session);
    if (apiPath === "/overview") return reply(demo.overview);
    if (apiPath === "/products")
      return reply({ items: demo.products, total: demo.products.length, page: 1, page_size: 100 });
    if (apiPath === "/plans")
      return reply({ items: demo.plans, total: demo.plans.length, page: 1, page_size: 100 });
    if (apiPath === "/licenses")
      return reply({ items: demo.licenses, total: demo.licenses.length, page: 1, page_size: 25 });
    if (apiPath === `/licenses/${demo.licenses[0].id}`) return reply(demo.licenses[0]);
    if (apiPath === `/licenses/${demo.licenses[0].id}/activations`)
      return reply({
        items: demo.activations,
        total: demo.activations.length,
        page: 1,
        page_size: 25,
      });
    if (apiPath === "/billing/subscription") return reply(demo.subscription);
    return reply({ items: [], total: 0, page: 1, page_size: 25 });
  });

  await page.goto(`${baseUrl}/app/overview`);
  await page.getByRole("heading", { name: "Overview" }).waitFor();
  await prepareCapture();
  await page.screenshot({
    path: path.join(outputDirectory, "zentrapi-overview.png"),
    fullPage: false,
  });
  await page.goto(`${baseUrl}/app/licenses`);
  await page.getByText("Engineering workstations").waitFor();
  await prepareCapture();
  await page.screenshot({
    path: path.join(outputDirectory, "zentrapi-licenses.png"),
    fullPage: false,
  });
  await page.goto(`${baseUrl}/app/licenses/${demo.licenses[0].id}`);
  await page.getByRole("heading", { name: "Device activations" }).waitFor();
  await prepareCapture();
  await page.screenshot({
    path: path.join(outputDirectory, "zentrapi-license-detail.png"),
    fullPage: false,
  });
  await page.goto(`${baseUrl}/app/billing`);
  await page.getByText("Business", { exact: true }).waitFor();
  await prepareCapture();
  await page.screenshot({
    path: path.join(outputDirectory, "zentrapi-billing.png"),
    fullPage: false,
  });
  await context.close();
  process.stdout.write(`Screenshots written to ${outputDirectory}\n`);
} finally {
  await browser?.close();
  server?.kill("SIGTERM");
}
