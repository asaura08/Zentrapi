import { computed, ref } from "vue";
import { defineStore } from "pinia";
import { apiRequest, configureTokenRefresh, setAccessToken } from "@/api/client";
import type { Capability, OrganizationSummary, SessionPayload, SessionUser } from "@/types/api";

export const useSessionStore = defineStore("session", () => {
  const user = ref<SessionUser | null>(null);
  const organizations = ref<OrganizationSummary[]>([]);
  const activeOrganizationId = ref<string | null>(null);
  const capabilities = ref<Capability[]>([]);
  const ready = ref(false);
  const busy = ref(false);
  const sessionExpired = ref(false);

  const authenticated = computed(() => user.value !== null);
  const activeOrganization = computed(
    () =>
      organizations.value.find((organization) => organization.id === activeOrganizationId.value) ||
      null,
  );

  function applySession(payload: SessionPayload): void {
    setAccessToken(payload.access_token);
    user.value = payload.user;
    organizations.value = payload.organizations;
    activeOrganizationId.value = payload.active_organization_id;
    capabilities.value = payload.capabilities;
    sessionExpired.value = false;
  }

  function clearSession(): void {
    setAccessToken(null);
    user.value = null;
    organizations.value = [];
    activeOrganizationId.value = null;
    capabilities.value = [];
  }

  configureTokenRefresh(async () => {
    try {
      const payload = await apiRequest<SessionPayload>("/auth/refresh", {
        method: "POST",
        authenticated: false,
      });
      applySession(payload);
      return payload.access_token;
    } catch {
      const hadAuthenticatedSession = authenticated.value;
      clearSession();
      sessionExpired.value = hadAuthenticatedSession;
      return null;
    }
  });

  async function bootstrap(): Promise<void> {
    if (ready.value) return;
    try {
      const payload = await apiRequest<SessionPayload>("/auth/refresh", {
        method: "POST",
        authenticated: false,
      });
      applySession(payload);
    } catch {
      clearSession();
    } finally {
      ready.value = true;
    }
  }

  async function login(email: string, password: string): Promise<void> {
    busy.value = true;
    try {
      const payload = await apiRequest<SessionPayload>("/auth/login", {
        method: "POST",
        authenticated: false,
        body: { email, password },
      });
      applySession(payload);
      ready.value = true;
    } finally {
      busy.value = false;
    }
  }

  async function logout(): Promise<void> {
    try {
      await apiRequest<void>("/auth/logout", { method: "POST" });
    } finally {
      clearSession();
      sessionExpired.value = false;
      ready.value = true;
    }
  }

  async function switchOrganization(organizationId: string): Promise<void> {
    const payload = await apiRequest<SessionPayload>("/auth/switch-organization", {
      method: "POST",
      body: { organization_id: organizationId },
    });
    applySession(payload);
  }

  function can(capability?: Capability): boolean {
    return capability === undefined || capabilities.value.includes(capability);
  }

  function acknowledgeSessionExpiry(): void {
    sessionExpired.value = false;
  }

  return {
    user,
    organizations,
    activeOrganizationId,
    activeOrganization,
    capabilities,
    ready,
    busy,
    sessionExpired,
    authenticated,
    bootstrap,
    login,
    logout,
    switchOrganization,
    acknowledgeSessionExpiry,
    can,
  };
});
