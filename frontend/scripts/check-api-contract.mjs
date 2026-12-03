import process from "node:process";

const source = process.env.ZENTRAPI_OPENAPI_URL || "http://127.0.0.1:8000/api/openapi.json";
const response = await fetch(source);
if (!response.ok) throw new Error(`OpenAPI request failed with ${response.status}`);
const document = await response.json();
const requiredOperations = [
  ["/api/v1/auth/login", "post"],
  ["/api/v1/auth/refresh", "post"],
  ["/api/v1/overview", "get"],
  ["/api/v1/members", "get"],
  ["/api/v1/products", "get"],
  ["/api/v1/plans", "get"],
  ["/api/v1/licenses", "get"],
  ["/api/v1/licenses/{license_id}", "get"],
  ["/api/v1/billing/subscription", "get"],
  ["/api/v1/billing/checkout", "post"],
  ["/api/v1/billing/portal", "post"],
  ["/api/v1/audit", "get"],
  ["/api/v1/profile", "get"],
];
const missing = requiredOperations.filter(([path, method]) => !document.paths?.[path]?.[method]);
if (missing.length)
  throw new Error(
    `Missing API operations: ${missing.map(([path, method]) => `${method.toUpperCase()} ${path}`).join(", ")}`,
  );
process.stdout.write(
  `Verified ${requiredOperations.length} frontend API operations against ${source}\n`,
);
