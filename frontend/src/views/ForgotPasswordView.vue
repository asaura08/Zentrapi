<script setup lang="ts">
import { ref } from "vue";
import { ArrowLeft, Mail } from "lucide-vue-next";
import { apiRequest } from "@/api/client";
import { errorMessage } from "@/utils/format";

const email = ref("");
const busy = ref(false);
const sent = ref(false);
const error = ref("");

async function submit(): Promise<void> {
  busy.value = true;
  error.value = "";
  try {
    await apiRequest("/auth/password/forgot", {
      method: "POST",
      authenticated: false,
      body: { email: email.value.trim() },
    });
    sent.value = true;
  } catch (reason) {
    error.value = errorMessage(reason);
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="auth-card">
    <router-link class="back-link" to="/login"
      ><ArrowLeft :size="16" /> Back to sign in</router-link
    >
    <Mail class="auth-icon" aria-hidden="true" />
    <h2>Reset your password</h2>
    <p class="intro">
      Enter your account email. If it matches an account, we will send password reset instructions.
    </p>
    <div v-if="sent" class="notice" role="status">
      <strong>Check your inbox</strong>
      <p>Password reset instructions have been requested for {{ email }}.</p>
    </div>
    <form v-else class="stack" @submit.prevent="submit">
      <div class="field">
        <label for="email">Work email</label
        ><input
          id="email"
          v-model="email"
          class="input"
          type="email"
          autocomplete="email"
          required
        />
      </div>
      <p v-if="error" class="form-error" role="alert">{{ error }}</p>
      <button class="button button--primary" type="submit" :disabled="busy">
        {{ busy ? "Sending…" : "Send reset instructions" }}
      </button>
    </form>
  </div>
</template>

<style scoped>
.auth-card {
  max-width: 27rem;
  width: 100%;
}
.back-link {
  align-items: center;
  display: inline-flex;
  font-size: 0.875rem;
  gap: 0.35rem;
  margin-bottom: 2rem;
  text-decoration: none;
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
.notice {
  background: var(--success-bg);
  border: 1px solid var(--success-border);
  border-radius: 0.35rem;
  color: var(--success);
  padding: 1rem;
}
.notice p {
  color: var(--text);
  margin: 0.35rem 0 0;
}
</style>
