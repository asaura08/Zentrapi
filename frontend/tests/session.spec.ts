import { beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import type { SessionPayload } from "@/types/api";

const payload: SessionPayload = {
  access_token: "short-lived-access",
  token_type: "bearer",
  user: {
    id: "00000000-0000-4000-8000-000000000001",
    email: "hunter@northstar.example",
    is_platform_admin: false,
  },
  organizations: [
    {
      id: "00000000-0000-4000-8000-000000000010",
      name: "Northstar Systems",
      slug: "northstar-systems",
      role: "tenant_admin",
      status: "active",
    },
  ],
  active_organization_id: "00000000-0000-4000-8000-000000000010",
  capabilities: ["organization:read", "member:read", "license:read"],
};

describe("session store", () => {
  beforeEach(() => setActivePinia(createPinia()));

  it("applies a login session without persisting identity or tokens", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      ),
    );
    const session = useSessionStore();
    await session.login("hunter@northstar.example", "correct-horse-battery-staple");
    expect(session.user?.email).toBe("hunter@northstar.example");
    expect(session.activeOrganization?.name).toBe("Northstar Systems");
    expect(session.can("license:read")).toBe(true);
    expect(localStorage.length).toBe(0);
    vi.unstubAllGlobals();
  });

  it("clears state when refresh is rejected", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Refresh cookie missing" }), {
          status: 401,
          headers: { "content-type": "application/json" },
        }),
      ),
    );
    const session = useSessionStore();
    await session.bootstrap();
    expect(session.ready).toBe(true);
    expect(session.authenticated).toBe(false);
    vi.unstubAllGlobals();
  });

  it("marks an authenticated session as expired when token renewal fails", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Expired" }), {
          status: 401,
          headers: { "content-type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Refresh rejected" }), {
          status: 401,
          headers: { "content-type": "application/json" },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);
    const session = useSessionStore();
    await session.login("hunter@northstar.example", "correct-horse-battery-staple");

    await expect(apiRequest("/overview")).rejects.toEqual(expect.objectContaining({ status: 401 }));
    expect(session.authenticated).toBe(false);
    expect(session.sessionExpired).toBe(true);
    session.acknowledgeSessionExpiry();
    expect(session.sessionExpired).toBe(false);
    vi.unstubAllGlobals();
  });
});
