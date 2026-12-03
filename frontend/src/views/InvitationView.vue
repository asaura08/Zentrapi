<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { UserPlus } from "lucide-vue-next";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import { consumeFragmentParameter } from "@/utils/urlSecrets";
import { errorMessage } from "@/utils/format";

const router = useRouter();
const session = useSessionStore();
const token = ref(consumeFragmentParameter("token"));
const password = ref("");
const confirmation = ref("");
const busy = ref(false);
const error = ref("");

async function submit(): Promise<void> {
  error.value = "";
  if (!token.value) {
    error.value = "This invitation link is incomplete.";
    return;
  }
  if (password.value !== confirmation.value) {
    error.value = "Passwords do not match.";
    return;
  }
  busy.value = true;
  try {
    await apiRequest("/auth/invitations/accept", {
      method: "POST",
      authenticated: false,
      body: { token: token.value, password: password.value },
    });
    if (session.authenticated) await session.logout();
    await router.replace({ name: "login", query: { invited: "1" } });
  } catch (reason) {
    error.value = errorMessage(reason);
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="auth-card">
    <UserPlus class="auth-icon" aria-hidden="true" />
    <h2>Accept your invitation</h2>
    <p class="intro">
      Already have a Zentrapi account? Enter your current password. If this is your first
      invitation, choose a secure password with at least 12 characters.
    </p>
    <form class="stack" @submit.prevent="submit">
      <div class="field">
        <label for="password">Account password</label
        ><input
          id="password"
          v-model="password"
          class="input"
          type="password"
          autocomplete="current-password"
          minlength="12"
          required
        />
      </div>
      <div class="field">
        <label for="confirmation">Confirm password</label
        ><input
          id="confirmation"
          v-model="confirmation"
          class="input"
          type="password"
          autocomplete="new-password"
          minlength="12"
          required
        />
      </div>
      <p v-if="error" class="form-error" role="alert">{{ error }}</p>
      <button class="button button--primary" type="submit" :disabled="busy">
        {{ busy ? "Accepting…" : "Accept invitation" }}
      </button>
    </form>
  </div>
</template>

<style scoped>
.auth-card {
  max-width: 27rem;
  width: 100%;
}
.auth-icon {
  background: var(--accent-soft);
  border: 1px solid var(--accent-border);
  border-radius: 0.35rem;
  color: var(--accent);
  height: 3rem;
  padding: 0.7rem;
  width: 3rem;
}
h2 {
  font-family: var(--font-display);
  font-size: 2rem;
  font-weight: 600;
  letter-spacing: -0.04em;
  margin: 1rem 0 0.4rem;
}
.intro {
  color: var(--text-muted);
  line-height: 1.6;
  margin: 0 0 1.5rem;
}
</style>
