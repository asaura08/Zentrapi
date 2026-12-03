<script setup lang="ts">
import { reactive, ref } from "vue";
import { useMutation, useQuery } from "@tanstack/vue-query";
import { LockKeyhole, Mail, ShieldCheck } from "lucide-vue-next";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import { apiRequest } from "@/api/client";
import type { SessionUser } from "@/types/api";
import { errorMessage } from "@/utils/format";

const form = reactive({ email: "", current_password: "", new_password: "", confirmation: "" });
const feedback = ref("");
const profileQuery = useQuery({
  queryKey: ["profile"],
  queryFn: async () => {
    const user = await apiRequest<SessionUser>("/profile");
    form.email = user.email;
    return user;
  },
});
const saveMutation = useMutation({
  mutationFn: () => {
    if (form.new_password && form.new_password !== form.confirmation)
      throw new Error("New passwords do not match.");
    return apiRequest<SessionUser>("/profile", {
      method: "PATCH",
      body: {
        email: form.email.trim(),
        current_password: form.current_password,
        new_password: form.new_password || null,
      },
    });
  },
  onSuccess: (user) => {
    feedback.value = "Profile updated. Sign in again if your email or password changed.";
    form.email = user.email;
    form.current_password = "";
    form.new_password = "";
    form.confirmation = "";
  },
  onError: (reason) => {
    feedback.value = errorMessage(reason);
  },
});
</script>

<template>
  <PageHeader
    eyebrow="Account"
    title="Profile and security"
    description="Update your sign-in identity without storing credentials in the browser."
  />
  <AsyncPanel
    :loading="profileQuery.isPending.value"
    :error="profileQuery.error.value ? errorMessage(profileQuery.error.value) : null"
    @retry="profileQuery.refetch()"
  >
    <div v-if="profileQuery.data.value" class="profile-grid">
      <form class="card" @submit.prevent="saveMutation.mutate()">
        <div class="card__header">
          <h2>Sign-in details</h2>
          <ShieldCheck :size="19" aria-hidden="true" />
        </div>
        <div class="card__body stack">
          <div class="field">
            <label for="profile-email"><Mail :size="15" /> Email</label
            ><input
              id="profile-email"
              v-model="form.email"
              class="input"
              type="email"
              autocomplete="email"
              required
            />
          </div>
          <div class="field">
            <label for="current-password"><LockKeyhole :size="15" /> Current password</label
            ><input
              id="current-password"
              v-model="form.current_password"
              class="input"
              type="password"
              autocomplete="current-password"
              required
            />
            <p class="field__hint">Required to authorize account changes.</p>
          </div>
          <div class="field">
            <label for="new-password">New password</label
            ><input
              id="new-password"
              v-model="form.new_password"
              class="input"
              type="password"
              autocomplete="new-password"
              minlength="12"
              placeholder="Leave blank to keep current password"
            />
          </div>
          <div class="field">
            <label for="confirmation">Confirm new password</label
            ><input
              id="confirmation"
              v-model="form.confirmation"
              class="input"
              type="password"
              autocomplete="new-password"
              minlength="12"
            />
          </div>
          <p
            v-if="feedback"
            :class="feedback.startsWith('Profile') ? 'form-success' : 'form-error'"
            role="status"
          >
            {{ feedback }}
          </p>
        </div>
        <div class="card__footer form-actions">
          <button
            class="button button--primary"
            type="submit"
            :disabled="saveMutation.isPending.value"
          >
            {{ saveMutation.isPending.value ? "Saving…" : "Save changes" }}
          </button>
        </div>
      </form>
      <aside class="card">
        <div class="card__header"><h2>Session security</h2></div>
        <div class="card__body security-note">
          <ShieldCheck aria-hidden="true" />
          <h3>Browser-safe authentication</h3>
          <p>
            Access tokens remain in memory. The refresh credential is held in an HttpOnly cookie and
            is unavailable to application scripts.
          </p>
          <dl>
            <div>
              <dt>Account ID</dt>
              <dd class="mono">{{ profileQuery.data.value.id }}</dd>
            </div>
            <div>
              <dt>Platform administrator</dt>
              <dd>{{ profileQuery.data.value.is_platform_admin ? "Yes" : "No" }}</dd>
            </div>
          </dl>
        </div>
      </aside>
    </div>
  </AsyncPanel>
</template>

<style scoped>
.profile-grid {
  display: grid;
  gap: 1rem;
  grid-template-columns: minmax(24rem, 1fr) minmax(18rem, 0.65fr);
  max-width: 70rem;
}
.profile-grid > .card {
  overflow: clip;
}
.field label {
  align-items: center;
  display: flex;
  gap: 0.4rem;
}
.security-note > svg {
  color: var(--accent);
  height: 2.5rem;
  width: 2.5rem;
}
.security-note h3 {
  font-family: var(--font-display);
  font-size: 1.35rem;
  font-weight: 600;
  margin: 1rem 0 0.35rem;
}
.security-note p {
  color: var(--text-muted);
  font-size: 0.9375rem;
  line-height: 1.65;
}
.security-note dl {
  border-top: 1px solid var(--border);
  margin-top: 1.25rem;
  padding-top: 1rem;
}
.security-note dl div {
  display: grid;
  gap: 0.2rem;
  grid-template-columns: minmax(9rem, 0.55fr) minmax(0, 1fr);
}
.security-note dl div + div {
  border-top: 1px solid var(--border);
  margin-top: 0.8rem;
  padding-top: 0.8rem;
}
.security-note dt {
  color: var(--text-muted);
  font-size: 0.875rem;
  font-weight: 700;
}
.security-note dd {
  margin: 0;
  overflow-wrap: anywhere;
}
@media (max-width: 900px) {
  .profile-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 520px) {
  .security-note dl div {
    grid-template-columns: 1fr;
  }
}
</style>
