<script setup lang="ts">
import { AlertCircle, Inbox, LoaderCircle, RefreshCw } from "lucide-vue-next";

defineProps<{
  loading?: boolean;
  error?: string | null;
  empty?: boolean;
  emptyTitle?: string;
  emptyText?: string;
}>();
defineEmits<{ retry: [] }>();
</script>

<template>
  <div v-if="loading" class="state" role="status" aria-live="polite">
    <LoaderCircle class="state__icon spin" aria-hidden="true" />
    <p>Loading data…</p>
  </div>
  <div v-else-if="error" class="state state--error" role="alert">
    <AlertCircle class="state__icon" aria-hidden="true" />
    <h3>We could not load this view</h3>
    <p>{{ error }}</p>
    <button class="button button--secondary" type="button" @click="$emit('retry')">
      <RefreshCw :size="16" /> Try again
    </button>
  </div>
  <div v-else-if="empty" class="state">
    <Inbox class="state__icon" aria-hidden="true" />
    <h3>{{ emptyTitle || "Nothing here yet" }}</h3>
    <p>{{ emptyText || "New records will appear here." }}</p>
    <slot name="empty-action" />
  </div>
  <slot v-else />
</template>

<style scoped>
.state {
  align-items: center;
  color: var(--text-muted);
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-height: 17rem;
  padding: 2rem;
  text-align: center;
}
.state h3 {
  color: var(--text-strong);
  margin: 0.75rem 0 0.25rem;
}
.state p {
  margin: 0 0 1rem;
  max-width: 32rem;
}
.state__icon {
  color: var(--accent);
  height: 2rem;
  width: 2rem;
}
.state--error .state__icon {
  color: var(--danger);
}
.spin {
  animation: spin 1s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .spin {
    animation: none;
  }
}
</style>
