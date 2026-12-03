<script setup lang="ts">
import { ShieldX } from "lucide-vue-next";
</script>
<template>
  <main id="main-content" class="center">
    <ShieldX aria-hidden="true" />
    <p class="eyebrow">Access restricted</p>
    <h1>You do not have permission to view this page.</h1>
    <p>
      Your role does not include the required capability. Choose another area or ask an organization
      administrator.
    </p>
    <router-link class="button button--primary" to="/app/overview">Return to overview</router-link>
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
  color: var(--warning);
  height: 3rem;
  width: 3rem;
}
.eyebrow {
  color: var(--warning);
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
  max-width: 20ch;
}
p:not(.eyebrow) {
  color: var(--text-muted);
  max-width: 38rem;
}
</style>
