<script setup lang="ts">
defineProps<{ eyebrow?: string; title: string; description?: string }>();
</script>

<template>
  <header class="page-header">
    <div>
      <p v-if="eyebrow" class="eyebrow">{{ eyebrow }}</p>
      <h1>{{ title }}</h1>
      <p v-if="description" class="page-header__description">{{ description }}</p>
    </div>
    <div v-if="$slots.actions" class="page-header__actions"><slot name="actions" /></div>
  </header>
</template>

<style scoped>
.page-header {
  align-items: flex-end;
  border-bottom: 1px solid var(--border);
  display: flex;
  gap: 2rem;
  justify-content: space-between;
  margin-bottom: 1.5rem;
  padding-bottom: 1.4rem;
}
.eyebrow {
  color: var(--text-muted);
  font-size: 0.9375rem;
  margin: 0 0 0.45rem;
}
h1 {
  color: var(--text-strong);
  font-family: var(--font-display);
  font-size: clamp(2rem, 4vw, 3.15rem);
  font-weight: 600;
  letter-spacing: -0.055em;
  line-height: 1;
  margin: 0;
}
.page-header__description {
  color: var(--text-muted);
  line-height: 1.55;
  margin: 0.65rem 0 0;
  max-width: 48rem;
}
.page-header__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.65rem;
}
@media (max-width: 700px) {
  .page-header {
    align-items: flex-start;
    flex-direction: column;
    gap: 1rem;
  }
}
</style>
