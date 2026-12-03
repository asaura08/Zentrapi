<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ status: string }>();
const normalized = computed(() => props.status.toLowerCase().replaceAll("_", "-"));
</script>

<template>
  <span class="status" :class="`status--${normalized}`">{{ status.replaceAll("_", " ") }}</span>
</template>

<style scoped>
.status {
  background: var(--surface-3);
  border: 1px solid var(--border);
  border-radius: 0.2rem;
  color: var(--text-muted);
  display: inline-flex;
  font-size: 0.875rem;
  font-weight: 700;
  line-height: 1.1;
  padding: 0.36rem 0.5rem;
  text-transform: capitalize;
  white-space: nowrap;
}
.status--active,
.status--processed,
.status--success,
.status--trialing {
  background: var(--success-bg);
  border-color: var(--success-border);
  color: var(--success);
}
.status--revoked,
.status--failed,
.status--failure,
.status--expired,
.status--suspended,
.status--unpaid,
.status--canceled,
.status--incomplete-expired {
  background: var(--danger-bg);
  border-color: var(--danger-border);
  color: var(--danger);
}
.status--past-due,
.status--pending,
.status--denied {
  background: var(--warning-bg);
  border-color: var(--warning-border);
  color: var(--warning);
}
</style>
