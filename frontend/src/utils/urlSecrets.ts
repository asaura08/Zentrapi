export function consumeFragmentParameter(name: string): string {
  if (typeof window === "undefined" || !window.location.hash) return "";
  const parameters = new URLSearchParams(window.location.hash.slice(1));
  if (!parameters.has(name)) return "";
  const value = parameters.get(name) || "";
  window.history.replaceState(
    window.history.state,
    "",
    `${window.location.pathname}${window.location.search}`,
  );
  return value;
}
