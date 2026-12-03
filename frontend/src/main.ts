import { createApp, watch } from "vue";
import { createPinia } from "pinia";
import { QueryClient, VueQueryPlugin } from "@tanstack/vue-query";
import App from "./App.vue";
import { router } from "./app/router";
import { useSessionStore } from "./stores/session";
import "./styles.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 30_000, refetchOnWindowFocus: false },
    mutations: { retry: false },
  },
});

const app = createApp(App);
const pinia = createPinia();

app.use(pinia).use(VueQueryPlugin, { queryClient }).use(router);

const session = useSessionStore(pinia);
watch(
  () => session.sessionExpired,
  (expired) => {
    if (!expired) return;
    const current = router.currentRoute.value;
    const next = current.fullPath.startsWith("/") ? current.fullPath : "/app/overview";
    session.acknowledgeSessionExpiry();
    if (current.name !== "login")
      void router.replace({ name: "login", query: { reason: "expired", next } });
  },
);

app.mount("#app");
