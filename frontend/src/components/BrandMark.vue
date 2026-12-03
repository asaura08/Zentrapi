<script setup lang="ts">
withDefaults(defineProps<{ compact?: boolean }>(), { compact: false });
</script>

<template>
  <div class="brand" aria-label="Zentrapi">
    <svg class="brand__mark" viewBox="0 0 40 40" aria-hidden="true">
      <rect x="1" y="1" width="38" height="38" rx="5" class="brand__tile" />
      <path d="M10 12h20L12 28h18" class="brand__glyph" />
      <path d="M10 28h4" class="brand__detail" />
    </svg>
    <span v-if="!compact" class="brand__copy"
      ><strong>Zentrapi</strong><small>License administration</small></span
    >
  </div>
</template>

<style scoped>
.brand {
  align-items: center;
  display: inline-flex;
  gap: 0.7rem;
  min-width: max-content;
}
.brand__mark {
  height: 2.25rem;
  width: 2.25rem;
}
.brand__tile {
  fill: var(--accent);
}
.brand__glyph,
.brand__detail {
  fill: none;
  stroke: var(--brand-on-accent);
  stroke-linecap: square;
  stroke-linejoin: miter;
}
.brand__glyph {
  stroke-width: 3.2;
}
.brand__detail {
  stroke-width: 2;
}
.brand__copy strong,
.brand__copy small {
  display: block;
}
.brand__copy strong {
  color: var(--text-strong);
  font-size: 1.05rem;
  font-weight: 800;
  letter-spacing: -0.025em;
  line-height: 1.05;
}
.brand__copy small {
  color: var(--text-muted);
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.15;
  margin-top: 0.1rem;
}
</style>
