<script setup lang="ts">
import { ref } from "vue";
import { KeyRound } from "lucide-vue-next";
import { apiRequest } from "@/api/client";
import { errorMessage } from "@/utils/format";
import { consumeFragmentParameter } from "@/utils/urlSecrets";

const token = ref(consumeFragmentParameter("token"));
const password = ref("");
const confirmation = ref("");
const busy = ref(false);
const complete = ref(false);
const error = ref("");

async function submit(): Promise<void> {
  error.value = "";
  if (!token.value) {
    error.value = "This reset link is incomplete.";
    return;
  }
  if (password.value !== confirmation.value) {
    error.value = "Passwords do not match.";
    return;
  }
  busy.value = true;
  try {
    await apiRequest("/auth/password/reset", {
      method: "POST",
      authenticated: false,
      body: { token: token.value, password: password.value },
    });
    complete.value = true;
  } catch (reason) {
    error.value = errorMessage(reason);
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="auth-card">
    <KeyRound class="auth-icon" aria-hidden="true" />
    <h2>Choose a new password</h2>
    <p class="intro">Use a unique password with at least 12 characters.</p>
    <div v-if="complete" class="notice" role="status">
      <strong>Password updated</strong>
      <p>You can now sign in with your new password.</p>
      <router-link class="button button--primary" to="/login">Continue to sign in</router-link>
    </div>
    <form v-else class="stack" @submit.prevent="submit">
      <div class="field">
        <label for="password">New password</label
        ><input
          id="password"
          v-model="password"
          class="input"
          type="password"
          autocomplete="new-password"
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
        {{ busy ? "Updating…" : "Update password" }}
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
  margin: 0 0 1.5rem;
}
.notice {
  background: var(--success-bg);
  border: 1px solid var(--success-border);
  border-radius: 0.35rem;
  padding: 1rem;
}
.notice p {
  color: var(--text-muted);
  margin: 0.35rem 0 1rem;
}
</style>
