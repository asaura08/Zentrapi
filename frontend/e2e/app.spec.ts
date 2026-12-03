import { expect, test, type Page, type Route } from "@playwright/test";
import demo from "./demo-data.json" with { type: "json" };

async function installApi(
  page: Page,
  authenticated = true,
  options: { session?: typeof demo.session; subscription?: Record<string, unknown> | null } = {},
): Promise<void> {
  let signedIn = authenticated;
  const session = options.session || demo.session;
  const subscription = options.subscription ?? null;
  await page.route("**/api/v1/**", async (route: Route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace("/api/v1", "");
    const json = (body: unknown, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/auth/refresh")
      return signedIn ? json(session) : json({ detail: "Refresh cookie missing" }, 401);
    if (path === "/auth/login") {
      signedIn = true;
      return json(session);
    }
    if (path === "/overview") return json(demo.overview);
    if (path === "/products")
      return json({ items: demo.products, total: demo.products.length, page: 1, page_size: 100 });
    if (path === "/plans")
      return json({ items: demo.plans, total: demo.plans.length, page: 1, page_size: 100 });
    if (path === "/licenses")
      return json({ items: demo.licenses, total: demo.licenses.length, page: 1, page_size: 25 });
    if (path === "/billing/subscription") return json(subscription);
    return json({ items: [], total: 0, page: 1, page_size: 25 });
  });
}

test("signs in and loads live overview data", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error" && !message.text().includes("401 (Unauthorized)"))
      errors.push(message.text());
  });
  await installApi(page, false);
  await page.goto("/login");
  await page.getByLabel("Work email").fill("avery@northstar.example");
  await page.getByLabel("Password").fill("correct-horse-battery-staple");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect(page).toHaveTitle("Overview · Zentrapi");
  await expect(page.getByRole("heading", { name: "Overview" })).toBeFocused();
  const workspaceTotals = page.getByRole("region", { name: "Workspace totals" });
  await expect(workspaceTotals.getByText("14", { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});

test("renders a responsive license inventory", async ({ page }) => {
  await installApi(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/app/licenses");
  await expect(page.getByRole("heading", { name: "Licenses" })).toBeVisible();
  await expect(page.getByText("Engineering workstations")).toBeVisible();
  await expect(page.getByRole("button", { name: "Open navigation" })).toBeVisible();
  const navigationToggle = page.locator("button[aria-controls='primary-navigation']");
  const navigation = page.locator("#primary-navigation");
  await expect(navigation).toHaveAttribute("aria-hidden", "true");
  await page.getByRole("button", { name: "Open navigation" }).click();
  await expect(navigationToggle).toHaveAttribute("aria-expanded", "true");
  await expect(navigation.getByRole("button", { name: "Close navigation" })).toBeFocused();
  await expect(navigation).not.toHaveAttribute("aria-hidden", "true");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Open navigation" })).toBeFocused();
  await expect(navigation).toHaveAttribute("aria-hidden", "true");
});

test("hides platform catalog writes from tenant administrators", async ({ page }) => {
  await installApi(page, true, {
    session: { ...demo.session, user: { ...demo.session.user, is_platform_admin: false } },
  });
  await page.goto("/app/products");
  await expect(page.getByText("Northstar Desktop")).toBeVisible();
  await expect(page.getByRole("button", { name: "New product" })).toHaveCount(0);
  await page.goto("/app/plans");
  await expect(page.getByText("Business", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "New plan" })).toHaveCount(0);
});

test("uses the billing portal for an active subscription", async ({ page }) => {
  await installApi(page, true, {
    subscription: {
      id: "00000000-0000-4000-8000-000000000401",
      plan_id: demo.plans[0].id,
      status: "active",
      current_period_start: "2026-12-01T00:00:00Z",
      current_period_end: "2027-01-01T00:00:00Z",
    },
  });
  await page.goto("/app/billing");
  await expect(page.getByRole("button", { name: "Manage billing" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue to checkout" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Start a plan" })).toHaveCount(0);
});
