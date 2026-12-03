import { describe, expect, it, vi } from "vitest";
import { apiRequest, configureTokenRefresh, setAccessToken } from "@/api/client";

describe("apiRequest", () => {
  it("keeps the access token in memory and sends credentials", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    setAccessToken("memory-token");

    await expect(apiRequest<{ ok: boolean }>("/overview")).resolves.toEqual({ ok: true });
    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(options.credentials).toBe("include");
    expect(new Headers(options.headers).get("Authorization")).toBe("Bearer memory-token");
    expect(localStorage.length).toBe(0);
    setAccessToken(null);
    vi.unstubAllGlobals();
  });

  it("exposes API error details without leaking response bodies", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Permission denied" }), {
          status: 403,
          headers: { "content-type": "application/json" },
        }),
      ),
    );
    await expect(apiRequest("/audit")).rejects.toEqual(
      expect.objectContaining({ message: "Permission denied", status: 403 }),
    );
    vi.unstubAllGlobals();
  });

  it("refreshes once and retries an expired authenticated request", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Expired" }), {
          status: 401,
          headers: { "content-type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ ok: true }), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      );
    const refresh = vi.fn(async () => "renewed-token");
    vi.stubGlobal("fetch", fetchMock);
    setAccessToken("expired-token");
    configureTokenRefresh(refresh);

    await expect(apiRequest<{ ok: boolean }>("/overview")).resolves.toEqual({ ok: true });
    expect(refresh).toHaveBeenCalledOnce();
    const [, retryOptions] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(new Headers(retryOptions.headers).get("Authorization")).toBe("Bearer renewed-token");

    configureTokenRefresh(null);
    setAccessToken(null);
    vi.unstubAllGlobals();
  });
});
