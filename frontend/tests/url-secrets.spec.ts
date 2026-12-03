import { afterEach, describe, expect, it } from "vitest";
import { consumeFragmentParameter } from "@/utils/urlSecrets";

describe("consumeFragmentParameter", () => {
  afterEach(() => {
    window.history.replaceState({}, "", "/");
  });

  it("extracts and decodes a fragment secret, then removes it from browser history", () => {
    window.history.replaceState(
      { navigation: "preserved" },
      "",
      "/invite?source=email#token=opaque%2Fsecret%2Bvalue",
    );

    expect(consumeFragmentParameter("token")).toBe("opaque/secret+value");
    expect(window.location.pathname).toBe("/invite");
    expect(window.location.search).toBe("?source=email");
    expect(window.location.hash).toBe("");
    expect(window.history.state).toEqual({ navigation: "preserved" });
  });

  it("returns an empty value and leaves unrelated fragments untouched", () => {
    window.history.replaceState({}, "", "/invite#section=help");

    expect(consumeFragmentParameter("token")).toBe("");
    expect(window.location.hash).toBe("#section=help");
  });

  it("returns an empty value when no fragment exists", () => {
    window.history.replaceState({}, "", "/reset-password");

    expect(consumeFragmentParameter("token")).toBe("");
    expect(window.location.href).not.toContain("token");
  });
});
