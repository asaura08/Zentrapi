<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { LoaderCircle } from "lucide-vue-next";
import { useSessionStore } from "@/stores/session";
import { errorMessage } from "@/utils/format";

const email = ref("");
const password = ref("");
const error = ref("");
const session = useSessionStore();
const route = useRoute();
const router = useRouter();
const notice = computed(() =>
  route.query.reason === "expired"
    ? "Your session expired. Sign in again to continue."
    : route.query.invited === "1"
      ? "Invitation accepted. Sign in to open your organization."
      : "",
);

async function submit(): Promise<void> {
  error.value = "";
  try {
    await session.login(email.value.trim(), password.value);
    const destination =
      typeof route.query.next === "string" && route.query.next.startsWith("/")
        ? route.query.next
        : "/app/overview";
    await router.replace(destination);
  } catch (reason) {
    error.value = errorMessage(reason);
  }
}
</script>

<template>
  <div class="auth-card">
    <p class="eyebrow">Account access</p>
    <h2>Sign in</h2>
    <p class="auth-card__intro">
      Use your organization account to manage licenses and registered devices.
    </p>
    <p v-if="notice" class="auth-notice" role="status">{{ notice }}</p>
    <form class="stack" @submit.prevent="submit">
      <div class="field">
        <label for="email">Work email</label>
        <input
          id="email"
          v-model="email"
          class="input"
          type="email"
          autocomplete="email"
          required
          placeholder="you@company.example"
        />
      </div>
      <div class="field">
        <div class="field-row">
          <label for="password">Password</label
          ><router-link to="/forgot-password">Forgot password?</router-link>
        </div>
        <input
          id="password"
          v-model="password"
          class="input"
          type="password"
          autocomplete="current-password"
          minlength="12"
          required
        />
      </div>
      <p v-if="error" class="form-error" role="alert">{{ error }}</p>
      <button class="button button--primary" type="submit" :disabled="session.busy">
        <LoaderCircle v-if="session.busy" class="spin" :size="17" aria-hidden="true" />
        {{ session.busy ? "Signing in…" : "Sign in" }}
      </button>
    </form>
  </div>
</template>

<style scoped>
.auth-card {
  max-width: 27rem;
  width: 100%;
}
.eyebrow {
  color: var(--text-muted);
  font-size: 0.9375rem;
  margin: 0 0 0.55rem;
}
h2 {
  font-family: var(--font-display);
  font-size: clamp(2.1rem, 4vw, 3.15rem);
  font-weight: 600;
  letter-spacing: -0.055em;
  line-height: 1;
  margin: 0;
}
.auth-card__intro {
  color: var(--text-muted);
  line-height: 1.6;
  margin: 0.55rem 0 1.65rem;
}
.auth-notice {
  background: var(--success-bg);
  border: 1px solid var(--success-border);
  border-radius: 0.35rem;
  color: var(--text);
  margin: 0 0 1.2rem;
  padding: 0.75rem 0.85rem;
}
.field-row {
  align-items: center;
  display: flex;
  justify-content: space-between;
}
.field-row a {
  font-size: 0.875rem;
}
.button {
  width: 100%;
}
.spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
