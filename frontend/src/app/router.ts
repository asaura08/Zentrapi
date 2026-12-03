import { nextTick } from "vue";
import { createRouter, createWebHistory } from "vue-router";
import { useSessionStore } from "@/stores/session";
import type { Capability } from "@/types/api";

declare module "vue-router" {
  interface RouteMeta {
    public?: boolean;
    guestOnly?: boolean;
    capability?: Capability;
    platformAdmin?: boolean;
    title?: string;
  }
}

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: () => ({ top: 0 }),
  routes: [
    {
      path: "/",
      redirect: "/app/overview",
    },
    {
      path: "/",
      component: () => import("@/layouts/AuthShell.vue"),
      meta: { public: true },
      children: [
        {
          path: "login",
          name: "login",
          component: () => import("@/views/LoginView.vue"),
          meta: { public: true, guestOnly: true, title: "Sign in" },
        },
        {
          path: "forgot-password",
          name: "forgot-password",
          component: () => import("@/views/ForgotPasswordView.vue"),
          meta: { public: true, guestOnly: true, title: "Reset password" },
        },
        {
          path: "reset-password",
          name: "reset-password",
          component: () => import("@/views/ResetPasswordView.vue"),
          meta: { public: true, guestOnly: true, title: "Choose a new password" },
        },
        {
          path: "invite",
          name: "invite",
          component: () => import("@/views/InvitationView.vue"),
          meta: { public: true, title: "Accept invitation" },
        },
      ],
    },
    {
      path: "/app",
      component: () => import("@/layouts/AppShell.vue"),
      children: [
        { path: "", redirect: "/app/overview" },
        {
          path: "overview",
          name: "overview",
          component: () => import("@/views/OverviewView.vue"),
          meta: { capability: "organization:read", title: "Overview" },
        },
        {
          path: "members",
          name: "members",
          component: () => import("@/views/MembersView.vue"),
          meta: { capability: "member:read", title: "Members" },
        },
        {
          path: "products",
          name: "products",
          component: () => import("@/views/ProductsView.vue"),
          meta: { capability: "catalog:read", title: "Products" },
        },
        {
          path: "plans",
          name: "plans",
          component: () => import("@/views/PlansView.vue"),
          meta: { capability: "catalog:read", title: "Plans" },
        },
        {
          path: "licenses",
          name: "licenses",
          component: () => import("@/views/LicensesView.vue"),
          meta: { capability: "license:read", title: "Licenses" },
        },
        {
          path: "licenses/:id",
          name: "license-detail",
          component: () => import("@/views/LicenseDetailView.vue"),
          meta: { capability: "license:read", title: "License details" },
        },
        {
          path: "billing",
          name: "billing",
          component: () => import("@/views/BillingView.vue"),
          meta: { capability: "billing:read", title: "Billing" },
        },
        {
          path: "audit",
          name: "audit",
          component: () => import("@/views/AuditView.vue"),
          meta: { capability: "audit:read", title: "Audit log" },
        },
        {
          path: "profile",
          name: "profile",
          component: () => import("@/views/ProfileView.vue"),
          meta: { title: "Profile and security" },
        },
      ],
    },
    {
      path: "/platform",
      component: () => import("@/layouts/AppShell.vue"),
      children: [
        {
          path: "organizations",
          name: "organizations",
          component: () => import("@/views/OrganizationsView.vue"),
          meta: { platformAdmin: true, title: "Organizations" },
        },
      ],
    },
    {
      path: "/forbidden",
      name: "forbidden",
      component: () => import("@/views/ForbiddenView.vue"),
      meta: { title: "Access restricted" },
    },
    {
      path: "/:pathMatch(.*)*",
      name: "not-found",
      component: () => import("@/views/NotFoundView.vue"),
      meta: { public: true, title: "Page not found" },
    },
  ],
});

router.beforeEach(async (to) => {
  const session = useSessionStore();
  if (!session.ready) await session.bootstrap();
  if (!to.meta.public && !session.authenticated)
    return { name: "login", query: { next: to.fullPath } };
  if (to.meta.guestOnly && session.authenticated) return { name: "overview" };
  if (to.meta.platformAdmin && !session.user?.is_platform_admin) return { name: "forbidden" };
  if (to.meta.capability && !session.can(to.meta.capability)) return { name: "forbidden" };
  return true;
});

router.afterEach(async (to) => {
  document.title = to.meta.title ? `${to.meta.title} · Zentrapi` : "Zentrapi";
  await nextTick();
  const heading = document.querySelector<HTMLElement>(
    "#main-content .page-header h1, #main-content .auth-shell__form h2, #main-content h1, #main-content h2",
  );
  if (!heading) return;
  heading.setAttribute("tabindex", "-1");
  heading.focus({ preventScroll: true });
});
