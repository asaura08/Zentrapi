<script setup lang="ts">
import { MapPinOff } from "lucide-vue-next";
</script>
<template>
  <main id="main-content" class="center">
    <MapPinOff aria-hidden="true" />
    <p class="eyebrow">404</p>
    <h1>This page does not exist.</h1>
    <p>The address may be outdated, or the resource has moved.</p>
    <router-link class="button button--primary" to="/app/overview">Open Zentrapi</router-link>
  </main>
</template>
<style scoped>
.center {
  align-items: center;
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-height: 100vh;
  padding: 2rem;
  text-align: center;
}
.center svg {
  color: var(--accent);
  height: 3rem;
  width: 3rem;
}
.eyebrow {
  color: var(--accent);
  font-size: 0.9375rem;
  font-weight: 700;
  margin: 1rem 0 0.35rem;
}
h1 {
  color: var(--text-strong);
  font-family: var(--font-display);
  font-size: clamp(1.7rem, 4vw, 2.7rem);
  font-weight: 600;
  margin: 0;
}
p:not(.eyebrow) {
  color: var(--text-muted);
}
</style>
