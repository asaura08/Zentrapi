import { expect, test } from "@playwright/test";

const email = process.env.ZENTRAPI_DEMO_EMAIL;
const password = process.env.ZENTRAPI_DEMO_PASSWORD;
test.skip(!email || !password, "Live-stack credentials are not configured");

test("authenticates through the live gateway and loads the overview", async ({ page }) => {
  const shellResponse = await page.request.get("/");
  expect(shellResponse.ok()).toBe(true);
  const contentSecurityPolicy = shellResponse.headers()["content-security-policy"];
  expect(contentSecurityPolicy).toContain("script-src 'self'");
  expect(contentSecurityPolicy).toContain("style-src-attr 'unsafe-inline'");

  await page.goto("/login");
  await page.getByLabel("Work email").fill(email as string);
  await page.getByLabel("Password").fill(password as string);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/app\/overview/);
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect(page.getByText("Active licenses", { exact: true })).toBeVisible();
});
