<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import {
  Boxes,
  Building2,
  ChevronDown,
  CreditCard,
  FileClock,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Package,
  Sun,
  Users,
  X,
} from "lucide-vue-next";
import BrandMark from "@/components/BrandMark.vue";
import { useSessionStore } from "@/stores/session";
import { useThemeStore } from "@/stores/theme";
import type { Capability } from "@/types/api";

const session = useSessionStore();
const theme = useThemeStore();
const router = useRouter();
const mobileOpen = ref(false);
const isMobile = ref(false);
const mobileToggle = ref<HTMLButtonElement | null>(null);
const sidebar = ref<HTMLElement | null>(null);
let mobileMedia: MediaQueryList | null = null;
let previousBodyOverflow = "";

const navItems: Array<{
  label: string;
  to: string;
  icon: typeof LayoutDashboard;
  capability?: Capability;
  platformAdmin?: boolean;
}> = [
  {
    label: "Overview",
    to: "/app/overview",
    icon: LayoutDashboard,
    capability: "organization:read",
  },
  { label: "Members", to: "/app/members", icon: Users, capability: "member:read" },
  { label: "Products", to: "/app/products", icon: Package, capability: "catalog:read" },
  { label: "Plans", to: "/app/plans", icon: Boxes, capability: "catalog:read" },
  { label: "Licenses", to: "/app/licenses", icon: KeyRound, capability: "license:read" },
  { label: "Billing", to: "/app/billing", icon: CreditCard, capability: "billing:read" },
  { label: "Audit", to: "/app/audit", icon: FileClock, capability: "audit:read" },
  { label: "Organizations", to: "/platform/organizations", icon: Building2, platformAdmin: true },
];

const visibleItems = computed(() =>
  navItems.filter(
    (item) =>
      session.can(item.capability) && (!item.platformAdmin || session.user?.is_platform_admin),
  ),
);

const focusableSelector =
  "a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";

function drawerFocusables(): HTMLElement[] {
  const elements = sidebar.value
    ? Array.from(sidebar.value.querySelectorAll<HTMLElement>(focusableSelector))
    : [];
  return elements.filter(
    (element) => !element.hidden && element.getAttribute("aria-hidden") !== "true",
  );
}

async function openMobileNavigation(): Promise<void> {
  mobileOpen.value = true;
  await nextTick();
  sidebar.value?.querySelector<HTMLElement>(focusableSelector)?.focus({ preventScroll: true });
}

async function closeMobileNavigation(restoreFocus = true): Promise<void> {
  if (!mobileOpen.value) return;
  mobileOpen.value = false;
  await nextTick();
  if (restoreFocus) mobileToggle.value?.focus({ preventScroll: true });
}

function toggleMobileNavigation(): void {
  if (mobileOpen.value) void closeMobileNavigation();
  else void openMobileNavigation();
}

function handleDrawerKeydown(event: KeyboardEvent): void {
  if (!isMobile.value || !mobileOpen.value) return;
  if (event.key === "Escape") {
    event.preventDefault();
    void closeMobileNavigation();
    return;
  }
  if (event.key !== "Tab") return;
  const elements = drawerFocusables();
  if (!elements.length) return;
  const activeIndex = elements.indexOf(document.activeElement as HTMLElement);
  if (event.shiftKey && activeIndex <= 0) {
    event.preventDefault();
    elements[elements.length - 1]!.focus();
  } else if (!event.shiftKey && activeIndex === elements.length - 1) {
    event.preventDefault();
    elements[0]!.focus();
  }
}

function containDrawerFocus(event: FocusEvent): void {
  if (!isMobile.value || !mobileOpen.value || !(event.target instanceof Node)) return;
  if (sidebar.value?.contains(event.target)) return;
  sidebar.value?.querySelector<HTMLElement>(focusableSelector)?.focus({ preventScroll: true });
}

function updateMobileState(event?: MediaQueryListEvent): void {
  isMobile.value = event?.matches ?? mobileMedia?.matches ?? false;
  if (!isMobile.value) void closeMobileNavigation(false);
}

async function changeOrganization(event: Event): Promise<void> {
  const value = (event.target as HTMLSelectElement).value;
  if (!value || value === session.activeOrganizationId) return;
  await session.switchOrganization(value);
  await router.push("/app/overview");
}

async function logout(): Promise<void> {
  await session.logout();
  await router.push("/login");
}

watch(
  () => isMobile.value && mobileOpen.value,
  (open) => {
    if (open) {
      previousBodyOverflow = document.body.style.overflow;
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = previousBodyOverflow;
    }
  },
);

onMounted(() => {
  mobileMedia = window.matchMedia("(max-width: 960px)");
  updateMobileState();
  mobileMedia.addEventListener("change", updateMobileState);
  document.addEventListener("keydown", handleDrawerKeydown);
  document.addEventListener("focusin", containDrawerFocus);
});

onBeforeUnmount(() => {
  mobileMedia?.removeEventListener("change", updateMobileState);
  document.removeEventListener("keydown", handleDrawerKeydown);
  document.removeEventListener("focusin", containDrawerFocus);
  document.body.style.overflow = previousBodyOverflow;
});
</script>

<template>
  <div class="app-shell">
    <header
      class="utility-header"
      :inert="isMobile && mobileOpen"
      :aria-hidden="isMobile && mobileOpen ? 'true' : undefined"
    >
      <div class="utility-header__inner">
        <BrandMark />
        <div class="utility-context">
          <span class="utility-context__label">Workspace</span>
          <label class="organization-select">
            <span class="sr-only">Active organization</span>
            <Building2 :size="17" aria-hidden="true" />
            <select :value="session.activeOrganizationId || ''" @change="changeOrganization">
              <option
                v-for="organization in session.organizations"
                :key="organization.id"
                :value="organization.id"
              >
                {{ organization.name }}
              </option>
            </select>
            <ChevronDown :size="15" aria-hidden="true" />
          </label>
        </div>
        <div class="utility-actions">
          <button
            class="icon-button"
            type="button"
            :aria-label="`Use ${theme.theme === 'dark' ? 'light' : 'dark'} theme`"
            @click="theme.toggle"
          >
            <Sun v-if="theme.theme === 'dark'" :size="18" aria-hidden="true" />
            <Moon v-else :size="18" aria-hidden="true" />
          </button>
          <router-link class="profile-link utility-account" to="/app/profile">
            <span class="avatar" aria-hidden="true">{{
              session.user?.email.slice(0, 1).toUpperCase()
            }}</span>
            <span
              ><strong>{{ session.user?.email }}</strong
              ><small>{{
                session.activeOrganization?.role?.replaceAll("_", " ") || "Platform administrator"
              }}</small></span
            >
          </router-link>
          <button
            class="icon-button utility-account"
            type="button"
            aria-label="Sign out"
            @click="logout"
          >
            <LogOut :size="18" aria-hidden="true" />
          </button>
          <button
            ref="mobileToggle"
            class="icon-button mobile-menu"
            type="button"
            aria-controls="primary-navigation"
            :aria-expanded="mobileOpen"
            :aria-label="mobileOpen ? 'Close navigation' : 'Open navigation'"
            @click="toggleMobileNavigation"
          >
            <X v-if="mobileOpen" :size="20" aria-hidden="true" />
            <Menu v-else :size="20" aria-hidden="true" />
          </button>
        </div>
      </div>
    </header>

    <aside
      id="primary-navigation"
      ref="sidebar"
      class="navigation-panel"
      :class="{ 'navigation-panel--open': mobileOpen }"
      :inert="isMobile && !mobileOpen"
      :aria-hidden="isMobile && !mobileOpen ? 'true' : undefined"
      :role="isMobile ? 'dialog' : undefined"
      :aria-modal="isMobile && mobileOpen ? 'true' : undefined"
      :aria-label="isMobile ? 'Primary navigation' : undefined"
    >
      <div class="navigation-panel__inner">
        <div class="navigation-panel__header">
          <BrandMark />
          <button
            class="icon-button"
            type="button"
            aria-label="Close navigation"
            @click="closeMobileNavigation()"
          >
            <X :size="18" aria-hidden="true" />
          </button>
        </div>
        <div class="navigation-panel__context">
          <router-link class="profile-link" to="/app/profile" @click="closeMobileNavigation(false)">
            <span class="avatar" aria-hidden="true">{{
              session.user?.email.slice(0, 1).toUpperCase()
            }}</span>
            <span
              ><strong>{{ session.user?.email }}</strong
              ><small>{{
                session.activeOrganization?.role?.replaceAll("_", " ") || "Platform administrator"
              }}</small></span
            >
          </router-link>
          <label class="organization-select organization-select--mobile">
            <span class="sr-only">Active organization</span>
            <Building2 :size="17" aria-hidden="true" />
            <select :value="session.activeOrganizationId || ''" @change="changeOrganization">
              <option
                v-for="organization in session.organizations"
                :key="organization.id"
                :value="organization.id"
              >
                {{ organization.name }}
              </option>
            </select>
            <ChevronDown :size="15" aria-hidden="true" />
          </label>
        </div>
        <nav aria-label="Primary navigation">
          <router-link
            v-for="item in visibleItems"
            :key="item.to"
            :to="item.to"
            class="nav-link"
            @click="closeMobileNavigation(false)"
          >
            <component :is="item.icon" :size="17" aria-hidden="true" />
            <span>{{ item.label }}</span>
          </router-link>
        </nav>
        <button class="drawer-theme" type="button" @click="theme.toggle">
          <Sun v-if="theme.theme === 'dark'" :size="17" aria-hidden="true" />
          <Moon v-else :size="17" aria-hidden="true" />
          Use {{ theme.theme === "dark" ? "light" : "dark" }} theme
        </button>
        <button class="drawer-signout" type="button" @click="logout">
          <LogOut :size="17" aria-hidden="true" /> Sign out
        </button>
      </div>
    </aside>

    <div v-if="mobileOpen" class="backdrop" aria-hidden="true" @click="closeMobileNavigation()" />
    <section
      class="workspace"
      :inert="isMobile && mobileOpen"
      :aria-hidden="isMobile && mobileOpen ? 'true' : undefined"
    >
      <main id="main-content" class="content"><router-view /></main>
    </section>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
}
.utility-header {
  background: var(--header);
  border-bottom: 1px solid var(--border);
  height: 3.75rem;
  position: sticky;
  top: 0;
  z-index: 30;
}
.utility-header__inner {
  align-items: center;
  display: flex;
  gap: 1.5rem;
  height: 100%;
  margin: 0 auto;
  max-width: 100rem;
  padding: 0 clamp(1rem, 3vw, 2rem);
}
.utility-context {
  align-items: center;
  border-left: 1px solid var(--border);
  display: flex;
  gap: 0.75rem;
  margin-left: 0.5rem;
  padding-left: 1.5rem;
}
.utility-context__label {
  color: var(--text-muted);
  font-size: 0.875rem;
  font-weight: 700;
}
.utility-actions {
  align-items: center;
  display: flex;
  gap: 0.45rem;
  margin-left: auto;
}
.organization-select {
  align-items: center;
  background: var(--surface-1);
  border: 1px solid var(--border);
  border-radius: 0.3rem;
  color: var(--text-muted);
  display: flex;
  min-height: 2.45rem;
  padding: 0 0.55rem;
}
.organization-select select {
  appearance: none;
  background: transparent;
  border: 0;
  color: var(--text);
  cursor: pointer;
  font: inherit;
  font-size: 0.875rem;
  font-weight: 700;
  min-width: 10rem;
  outline: 0;
  padding: 0.45rem 1.25rem 0.45rem 0.45rem;
}
.organization-select svg:last-child {
  margin-left: -1rem;
  pointer-events: none;
}
.profile-link {
  align-items: center;
  color: var(--text);
  display: flex;
  gap: 0.55rem;
  padding: 0.2rem 0.45rem;
  text-decoration: none;
}
.profile-link strong,
.profile-link small {
  display: block;
}
.profile-link strong {
  font-size: 0.875rem;
  max-width: 15rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.profile-link small {
  color: var(--text-muted);
  font-size: 0.875rem;
  margin-top: 0.05rem;
  text-transform: capitalize;
}
.avatar {
  align-items: center;
  background: var(--accent-soft);
  border: 1px solid var(--accent-border);
  border-radius: 0.25rem;
  color: var(--accent);
  display: flex;
  font-size: 0.875rem;
  font-weight: 800;
  height: 2rem;
  justify-content: center;
  width: 2rem;
}
.mobile-menu {
  display: none;
}

.navigation-panel {
  background: var(--header);
  border-bottom: 1px solid var(--border);
  position: sticky;
  top: 3.75rem;
  z-index: 25;
}
.navigation-panel__inner {
  align-items: stretch;
  display: flex;
  margin: 0 auto;
  max-width: 100rem;
  padding: 0 clamp(1rem, 3vw, 2rem);
}
.navigation-panel__header,
.navigation-panel__context,
.drawer-theme,
.drawer-signout {
  display: none;
}
.navigation-panel nav {
  display: flex;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: thin;
}
.nav-link {
  align-items: center;
  border-bottom: 3px solid transparent;
  color: var(--text-muted);
  display: flex;
  font-size: 0.875rem;
  font-weight: 700;
  gap: 0.45rem;
  min-height: 3.2rem;
  padding: 0 0.85rem;
  text-decoration: none;
  transition:
    background 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
  white-space: nowrap;
}
.nav-link:hover {
  background: var(--surface-2);
  color: var(--text-strong);
}
.nav-link.router-link-active {
  border-bottom-color: var(--accent);
  color: var(--accent);
}
.workspace {
  min-width: 0;
}
.content {
  margin: 0 auto;
  max-width: 100rem;
  padding: clamp(1.5rem, 3vw, 2.6rem) clamp(1rem, 3vw, 2rem) 4rem;
}
.backdrop {
  display: none;
}

@media (max-width: 960px) {
  .utility-header {
    height: 4rem;
  }
  .utility-header__inner {
    padding: 0 1rem;
  }
  .utility-context,
  .utility-account {
    display: none;
  }
  .mobile-menu {
    display: inline-flex;
  }
  .navigation-panel {
    border: 0;
    box-shadow: var(--shadow);
    height: 100vh;
    left: 0;
    max-width: 20rem;
    overflow-y: auto;
    pointer-events: none;
    position: fixed;
    top: 0;
    transform: translateX(-105%);
    transition:
      transform 0.2s ease,
      visibility 0s linear 0.2s;
    visibility: hidden;
    width: calc(100vw - 3rem);
    z-index: 50;
  }
  .navigation-panel--open {
    pointer-events: auto;
    transform: translateX(0);
    transition-delay: 0s;
    visibility: visible;
  }
  .navigation-panel__inner {
    display: flex;
    flex-direction: column;
    min-height: 100%;
    padding: 0;
  }
  .navigation-panel__header {
    align-items: center;
    border-bottom: 1px solid var(--border);
    display: flex;
    justify-content: space-between;
    min-height: 4.5rem;
    padding: 0.8rem 1rem;
  }
  .navigation-panel__context {
    border-bottom: 1px solid var(--border);
    display: grid;
    gap: 0.85rem;
    padding: 1rem;
  }
  .organization-select--mobile,
  .organization-select--mobile select {
    width: 100%;
  }
  .navigation-panel nav {
    display: grid;
    overflow: visible;
    padding: 0.7rem;
  }
  .nav-link {
    border: 1px solid transparent;
    border-radius: 0.25rem;
    font-size: 0.9375rem;
    min-height: 2.8rem;
    padding: 0.55rem 0.65rem;
  }
  .nav-link.router-link-active {
    background: var(--accent-soft);
    border-color: var(--accent-border);
    color: var(--accent);
  }
  .drawer-theme,
  .drawer-signout {
    align-items: center;
    background: transparent;
    border: 0;
    border-top: 1px solid var(--border);
    color: var(--text-muted);
    cursor: pointer;
    display: flex;
    font-size: 0.9375rem;
    font-weight: 700;
    gap: 0.6rem;
    min-height: 3.5rem;
    padding: 0.8rem 1.35rem;
    text-align: left;
    width: 100%;
  }
  .drawer-theme {
    margin-top: auto;
  }
  .drawer-theme:hover {
    color: var(--accent);
  }
  .drawer-signout:hover {
    color: var(--danger);
  }
  .backdrop {
    background: rgba(15, 23, 42, 0.62);
    display: block;
    inset: 0;
    position: fixed;
    z-index: 40;
  }
  .content {
    padding-top: 1.5rem;
  }
}
@media (max-width: 520px) {
  .utility-actions .icon-button:first-child {
    display: none;
  }
}
@media (prefers-reduced-motion: reduce) {
  .navigation-panel,
  .nav-link {
    transition: none;
  }
}
</style>
