<script setup lang="ts">
import type { Component } from "vue";
defineProps<{ label: string; value: string | number; detail?: string; icon: Component }>();
</script>

<template>
  <article class="stat-card">
    <div class="stat-card__heading">
      <component :is="icon" :size="16" aria-hidden="true" />
      <span>{{ label }}</span>
    </div>
    <p class="stat-card__value">{{ value }}</p>
    <p v-if="detail" class="stat-card__detail">{{ detail }}</p>
  </article>
</template>

<style scoped>
.stat-card {
  min-width: 0;
  padding: 1.2rem 1.25rem 1.15rem;
}
.stat-card__heading {
  align-items: center;
  color: var(--text-muted);
  display: flex;
  font-size: 0.9375rem;
  gap: 0.45rem;
}
.stat-card__heading svg {
  color: var(--accent);
}
.stat-card__value {
  color: var(--text-strong);
  font-size: clamp(1.7rem, 3vw, 2.2rem);
  font-weight: 650;
  letter-spacing: -0.05em;
  line-height: 1;
  margin: 1rem 0 0.35rem;
}
.stat-card__detail {
  color: var(--text-muted);
  font-size: 0.875rem;
  margin: 0;
}
</style>
