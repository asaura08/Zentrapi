<script setup lang="ts">
import BrandMark from "@/components/BrandMark.vue";
</script>

<template>
  <main id="main-content" class="auth-shell">
    <section class="auth-shell__story" aria-label="Product introduction">
      <BrandMark />
      <div class="auth-shell__message">
        <p class="eyebrow">License administration</p>
        <h1>Manage software access after deployment.</h1>
        <p>
          Issue signed licenses, set device limits and keep a complete change history for every
          organization.
        </p>
      </div>
      <p class="auth-shell__footnote">
        Short-lived sessions · signed entitlements · auditable changes
      </p>
    </section>
    <section class="auth-shell__form">
      <div class="auth-shell__mobile-brand"><BrandMark /></div>
      <router-view />
    </section>
  </main>
</template>

<style scoped>
.auth-shell {
  display: grid;
  min-height: 100vh;
  grid-template-columns: minmax(22rem, 0.9fr) minmax(25rem, 1.1fr);
}
.auth-shell__story {
  background: var(--surface-2);
  border-right: 1px solid var(--border);
  border-top: 0.4rem solid var(--accent);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: clamp(2rem, 5vw, 4.5rem);
}
.auth-shell__message {
  border-left: 3px solid var(--accent);
  padding-left: clamp(1.25rem, 3vw, 2rem);
}
.auth-shell__story h1 {
  color: var(--text-strong);
  font-family: var(--font-display);
  font-size: clamp(2.35rem, 5vw, 4.15rem);
  font-weight: 600;
  letter-spacing: -0.055em;
  line-height: 1.02;
  margin: 0.75rem 0 1.15rem;
  max-width: 12ch;
}
.auth-shell__story p {
  color: var(--text-muted);
  font-size: 1rem;
  line-height: 1.7;
  max-width: 37rem;
}
.eyebrow {
  color: var(--accent);
  font-size: 0.9375rem;
  font-weight: 700;
  letter-spacing: 0.015em;
}
.auth-shell__footnote {
  border-top: 1px solid var(--border);
  font-size: 0.875rem !important;
  margin: 0;
  padding-top: 1rem;
}
.auth-shell__form {
  align-items: center;
  background: var(--background);
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 2rem;
}
.auth-shell__mobile-brand {
  display: none;
}
@media (max-width: 850px) {
  .auth-shell {
    grid-template-columns: 1fr;
  }
  .auth-shell__story {
    display: none;
  }
  .auth-shell__form {
    align-items: stretch;
    justify-content: flex-start;
    min-height: 100vh;
    padding: 1.25rem;
  }
  .auth-shell__mobile-brand {
    border-bottom: 1px solid var(--border);
    display: block;
    margin-bottom: 3rem;
    padding-bottom: 1rem;
  }
}
</style>
