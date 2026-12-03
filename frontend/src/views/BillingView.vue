<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { useMutation, useQuery } from "@tanstack/vue-query";
import { CalendarClock, CreditCard, ExternalLink, Settings2 } from "lucide-vue-next";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import type { Page, Plan, Product, ResourceStatus, SubscriptionSummary } from "@/types/api";
import { errorMessage, formatDate } from "@/utils/format";

interface CheckoutResponse {
  provider: string;
  checkout_url: string | null;
  checkout_session_id: string;
}
interface PortalResponse {
  provider: string;
  portal_url: string | null;
  portal_session_id: string;
}
const session = useSessionStore();
const route = useRoute();
const selectedPlan = ref("");
const returnedFromCheckout = route.query.checkout === "success";
const feedback = ref(
  returnedFromCheckout
    ? "Returned from checkout. Confirming the subscription from verified billing events…"
    : route.query.checkout === "canceled"
      ? "Checkout was canceled. No subscription changes were made."
      : "",
);
const subscriptionQuery = useQuery({
  queryKey: computed(() => ["subscription", session.activeOrganizationId]),
  queryFn: () => apiRequest<SubscriptionSummary | null>("/billing/subscription"),
});
const plansQuery = useQuery({
  queryKey: ["plans", "billing-options"],
  queryFn: () => apiRequest<Page<Plan>>("/plans?page=1&page_size=100&active=true"),
});
const productsQuery = useQuery({
  queryKey: ["products", "billing-options"],
  queryFn: () => apiRequest<Page<Product>>("/products?page=1&page_size=100&active=true"),
});
const planNames = computed(
  () => new Map((plansQuery.data.value?.items || []).map((plan) => [plan.id, plan.name])),
);
const productNames = computed(
  () =>
    new Map((productsQuery.data.value?.items || []).map((product) => [product.id, product.name])),
);
const portalManagedStatuses = new Set<ResourceStatus>(["active", "trialing", "past_due", "unpaid"]);
const portalManaged = computed(() => {
  const status = subscriptionQuery.data.value?.status;
  return Boolean(status && status !== "none" && portalManagedStatuses.has(status));
});
const checkoutMutation = useMutation({
  mutationFn: () =>
    apiRequest<CheckoutResponse>("/billing/checkout", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: {
        plan_id: selectedPlan.value,
        success_url: `${window.location.origin}/app/billing?checkout=success`,
        cancel_url: `${window.location.origin}/app/billing?checkout=canceled`,
      },
    }),
  onSuccess: (checkout) => {
    if (checkout.checkout_url) window.location.assign(checkout.checkout_url);
    else
      feedback.value = `Checkout session ${checkout.checkout_session_id} created by ${checkout.provider}.`;
  },
  onError: (reason) => {
    feedback.value = errorMessage(reason);
  },
});
const portalMutation = useMutation({
  mutationFn: () =>
    apiRequest<PortalResponse>("/billing/portal", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: { return_url: `${window.location.origin}/app/billing` },
    }),
  onSuccess: (portal) => {
    if (portal.portal_url) window.location.assign(portal.portal_url);
    else
      feedback.value = `Billing portal session ${portal.portal_session_id} created by ${portal.provider}.`;
  },
  onError: (reason) => {
    feedback.value = errorMessage(reason);
  },
});

onMounted(async () => {
  if (!returnedFromCheckout) return;
  const result = await subscriptionQuery.refetch();
  const status = result.data?.status;
  feedback.value =
    status && status !== "none"
      ? `Subscription status confirmed: ${status.replaceAll("_", " ")}.`
      : "Returned from checkout. The verified billing event is still being processed; refresh this page in a moment.";
});
</script>

<template>
  <PageHeader
    eyebrow="Commerce"
    title="Billing"
    description="Inspect the subscription state that drives licensed access."
  />
  <p v-if="feedback" class="feedback" role="status">{{ feedback }}</p>
  <AsyncPanel
    :loading="subscriptionQuery.isPending.value"
    :error="subscriptionQuery.error.value ? errorMessage(subscriptionQuery.error.value) : null"
    @retry="subscriptionQuery.refetch()"
  >
    <div class="billing-grid" :class="{ 'billing-grid--single': portalManaged }">
      <article class="card">
        <div class="card__header">
          <h2>Current subscription</h2>
          <StatusBadge :status="subscriptionQuery.data.value?.status || 'none'" />
        </div>
        <div class="card__body">
          <template v-if="subscriptionQuery.data.value"
            ><p class="plan-name">
              {{ planNames.get(subscriptionQuery.data.value.plan_id || "") || "Subscribed plan" }}
            </p>
            <dl class="key-value">
              <div>
                <dt>Subscription ID</dt>
                <dd class="mono">{{ subscriptionQuery.data.value.id }}</dd>
              </div>
              <div>
                <dt>Period starts</dt>
                <dd>{{ formatDate(subscriptionQuery.data.value.current_period_start) }}</dd>
              </div>
              <div>
                <dt>Period ends</dt>
                <dd>{{ formatDate(subscriptionQuery.data.value.current_period_end) }}</dd>
              </div>
              <div>
                <dt>Plan ID</dt>
                <dd class="mono">{{ subscriptionQuery.data.value.plan_id }}</dd>
              </div>
            </dl>
            <p v-if="portalManaged" class="provider-note">
              Plan changes, payment methods and cancellations are managed in the provider-hosted
              billing portal.
            </p>
            <button
              v-if="session.can('billing:manage')"
              class="button"
              :class="portalManaged ? 'button--primary' : 'button--secondary'"
              type="button"
              :disabled="portalMutation.isPending.value"
              @click="portalMutation.mutate()"
            >
              <Settings2 :size="16" />
              {{ portalMutation.isPending.value ? "Opening portal…" : "Manage billing" }}
            </button></template
          >
          <div v-else class="no-subscription">
            <CreditCard aria-hidden="true" />
            <h3>No active subscription</h3>
            <p>Choose an available plan to start a provider-hosted checkout.</p>
          </div>
        </div>
      </article>
      <article v-if="!portalManaged" class="card">
        <div class="card__header">
          <h2>Start a plan</h2>
          <CalendarClock :size="19" aria-hidden="true" />
        </div>
        <form class="card__body stack" @submit.prevent="checkoutMutation.mutate()">
          <div class="field">
            <label for="checkout-plan">Plan</label
            ><select id="checkout-plan" v-model="selectedPlan" class="select" required>
              <option disabled value="">Select a plan</option>
              <option v-for="plan in plansQuery.data.value?.items" :key="plan.id" :value="plan.id">
                {{ productNames.get(plan.product_id) || "Product" }} · {{ plan.name }} ·
                {{ plan.max_devices }} devices
              </option>
            </select>
          </div>
          <p class="provider-note">
            Checkout is created by the configured billing provider. Card data never passes through
            Zentrapi.
          </p>
          <button
            v-if="session.can('billing:manage')"
            class="button button--primary"
            type="submit"
            :disabled="checkoutMutation.isPending.value"
          >
            <ExternalLink :size="16" />
            {{ checkoutMutation.isPending.value ? "Creating checkout…" : "Continue to checkout" }}
          </button>
          <p v-else class="muted">
            Your role can view billing but cannot create checkout sessions.
          </p>
        </form>
      </article>
    </div>
  </AsyncPanel>
</template>

<style scoped>
.feedback {
  background: var(--surface-1);
  border: 1px solid var(--border);
  border-left: 3px solid var(--accent);
  border-radius: 0.25rem;
  color: var(--text);
  margin: 0 0 1rem;
  padding: 0.75rem 0.9rem;
}
.billing-grid {
  display: grid;
  gap: 1rem;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.billing-grid--single {
  grid-template-columns: minmax(0, 48rem);
}
.billing-grid > .card {
  overflow: clip;
}
.plan-name {
  color: var(--text-strong);
  font-family: var(--font-display);
  font-size: 1.75rem;
  font-weight: 600;
  letter-spacing: -0.025em;
  margin: 0 0 1.5rem;
}
.no-subscription {
  color: var(--text-muted);
  padding: 1.5rem 0;
  text-align: center;
}
.no-subscription svg {
  color: var(--accent);
  height: 2.5rem;
  width: 2.5rem;
}
.no-subscription h3 {
  margin: 0.75rem 0 0.25rem;
}
.no-subscription p {
  margin: 0;
}
.provider-note {
  border-top: 1px solid var(--border);
  color: var(--text-muted);
  font-size: 0.875rem;
  line-height: 1.6;
  margin: 1rem 0 0;
  padding-top: 0.85rem;
}
@media (max-width: 900px) {
  .billing-grid,
  .billing-grid--single {
    grid-template-columns: 1fr;
  }
}
</style>
