<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute } from "vue-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { ArrowLeft, Ban, Laptop, RefreshCw } from "lucide-vue-next";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import PaginatorBar from "@/components/PaginatorBar.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import type { DeviceActivation, LicenseSummary, Page } from "@/types/api";
import { errorMessage, formatDate, percent } from "@/utils/format";

const route = useRoute();
const session = useSessionStore();
const queryClient = useQueryClient();
const licenseId = computed(() => String(route.params.id));
const activationPage = ref(1);
const feedback = ref("");
const licenseQuery = useQuery({
  queryKey: computed(() => ["license", licenseId.value]),
  queryFn: () => apiRequest<LicenseSummary>(`/licenses/${licenseId.value}`),
});
const activationsQuery = useQuery({
  queryKey: computed(() => ["license-activations", licenseId.value, activationPage.value]),
  queryFn: () =>
    apiRequest<Page<DeviceActivation>>(
      `/licenses/${licenseId.value}/activations?page=${activationPage.value}&page_size=25`,
    ),
  enabled: computed(() => session.can("activation:read")),
});

const revokeLicense = useMutation({
  mutationFn: () => apiRequest(`/licenses/${licenseId.value}/revoke`, { method: "POST" }),
  onSuccess: async () => {
    feedback.value = "License and its active devices were revoked.";
    await queryClient.invalidateQueries({ queryKey: ["license", licenseId.value] });
    await queryClient.invalidateQueries({ queryKey: ["license-activations", licenseId.value] });
  },
  onError: (reason) => {
    feedback.value = errorMessage(reason);
  },
});
const revokeActivation = useMutation({
  mutationFn: (activationId: string) =>
    apiRequest(`/licenses/${licenseId.value}/activations/${activationId}/revoke`, {
      method: "POST",
    }),
  onSuccess: async () => {
    feedback.value = "Device activation revoked.";
    await queryClient.invalidateQueries({ queryKey: ["license", licenseId.value] });
    await queryClient.invalidateQueries({ queryKey: ["license-activations", licenseId.value] });
  },
  onError: (reason) => {
    feedback.value = errorMessage(reason);
  },
});
function confirmLicenseRevoke(): void {
  if (window.confirm("Revoke this license and every active device? This cannot be undone."))
    revokeLicense.mutate();
}
function confirmActivationRevoke(activation: DeviceActivation): void {
  if (window.confirm(`Revoke device ${activation.label || activation.id}?`))
    revokeActivation.mutate(activation.id);
}
</script>

<template>
  <router-link class="back-link" to="/app/licenses"
    ><ArrowLeft :size="16" /> Back to licenses</router-link
  >
  <PageHeader
    eyebrow="License record"
    :title="licenseQuery.data.value?.label || 'License details'"
    description="Inspect enforcement state, device allocation and the current entitlement revision."
  >
    <template #actions
      ><button
        v-if="session.can('license:manage') && licenseQuery.data.value?.status !== 'revoked'"
        class="button button--danger"
        type="button"
        :disabled="revokeLicense.isPending.value"
        @click="confirmLicenseRevoke"
      >
        <Ban :size="17" /> {{ revokeLicense.isPending.value ? "Revoking…" : "Revoke license" }}
      </button></template
    >
  </PageHeader>
  <p v-if="feedback" class="feedback" role="status">{{ feedback }}</p>
  <AsyncPanel
    :loading="licenseQuery.isPending.value"
    :error="licenseQuery.error.value ? errorMessage(licenseQuery.error.value) : null"
    @retry="licenseQuery.refetch()"
  >
    <template v-if="licenseQuery.data.value">
      <section class="detail-grid">
        <article class="card">
          <div class="card__header">
            <h2>Enforcement state</h2>
            <StatusBadge :status="licenseQuery.data.value.status" />
          </div>
          <div class="card__body">
            <dl class="key-value">
              <div>
                <dt>Product</dt>
                <dd>{{ licenseQuery.data.value.product_name }}</dd>
              </div>
              <div>
                <dt>Plan</dt>
                <dd>{{ licenseQuery.data.value.plan_name || "Custom limits" }}</dd>
              </div>
              <div>
                <dt>Revision</dt>
                <dd>{{ licenseQuery.data.value.revision }}</dd>
              </div>
              <div>
                <dt>Expires</dt>
                <dd>{{ formatDate(licenseQuery.data.value.expires_at) }}</dd>
              </div>
              <div>
                <dt>Issued</dt>
                <dd>{{ formatDate(licenseQuery.data.value.created_at) }}</dd>
              </div>
              <div>
                <dt>License ID</dt>
                <dd class="mono">{{ licenseQuery.data.value.id }}</dd>
              </div>
            </dl>
          </div>
        </article>
        <article class="card">
          <div class="card__header">
            <h2>Device allocation</h2>
            <Laptop :size="19" aria-hidden="true" />
          </div>
          <div class="card__body allocation">
            <strong
              >{{ licenseQuery.data.value.devices_used }} /
              {{ licenseQuery.data.value.max_devices }}</strong
            ><span>active device slots</span>
            <div class="metric-bar">
              <span
                :style="{
                  width: `${percent(licenseQuery.data.value.devices_used, licenseQuery.data.value.max_devices)}%`,
                }"
              />
            </div>
          </div>
        </article>
      </section>
      <section v-if="session.can('activation:read')" class="card activations">
        <div class="card__header">
          <h2>Device activations</h2>
          <button
            class="button button--secondary button--compact"
            type="button"
            :disabled="activationsQuery.isFetching.value"
            @click="activationsQuery.refetch()"
          >
            <RefreshCw :size="15" /> Refresh
          </button>
        </div>
        <AsyncPanel
          :loading="activationsQuery.isPending.value"
          :error="activationsQuery.error.value ? errorMessage(activationsQuery.error.value) : null"
          :empty="activationsQuery.data.value?.items.length === 0"
          empty-title="No device activations"
          empty-text="Devices will appear here after completing the signed activation challenge."
          @retry="activationsQuery.refetch()"
          ><div v-if="activationsQuery.data.value" class="table-wrap">
            <table class="table">
              <thead>
                <tr>
                  <th>Device</th>
                  <th>Fingerprint</th>
                  <th>First seen</th>
                  <th>Last seen</th>
                  <th>Status</th>
                  <th><span class="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="activation in activationsQuery.data.value.items" :key="activation.id">
                  <td>
                    <span class="table__primary">{{
                      activation.label || "Unlabelled device"
                    }}</span><span class="table__secondary mono"
                      >{{ activation.id.slice(0, 12) }}…</span
                    >
                  </td>
                  <td class="mono">{{ activation.device_key_hash.slice(0, 16) }}…</td>
                  <td>{{ formatDate(activation.first_seen_at) }}</td>
                  <td>{{ formatDate(activation.last_seen_at) }}</td>
                  <td><StatusBadge :status="activation.status" /></td>
                  <td>
                    <div
                      v-if="session.can('activation:manage') && activation.status === 'active'"
                      class="table__actions"
                    >
                      <button
                        class="button button--danger button--compact"
                        type="button"
                        :disabled="revokeActivation.isPending.value"
                        @click="confirmActivationRevoke(activation)"
                      >
                        Revoke
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <PaginatorBar
            v-if="activationsQuery.data.value"
            :page="activationPage"
            :page-size="25"
            :total="activationsQuery.data.value.total"
            :disabled="activationsQuery.isFetching.value"
            @change="activationPage = $event"
        /></AsyncPanel>
      </section>
    </template>
  </AsyncPanel>
</template>

<style scoped>
.back-link {
  align-items: center;
  display: inline-flex;
  font-size: 0.875rem;
  gap: 0.35rem;
  margin-bottom: 1rem;
  text-decoration: none;
}
.feedback {
  background: var(--surface-1);
  border: 1px solid var(--border);
  border-left: 3px solid var(--accent);
  border-radius: 0.25rem;
  color: var(--text);
  margin: 0 0 1rem;
  padding: 0.75rem 0.9rem;
}
.detail-grid {
  display: grid;
  gap: 1rem;
  grid-template-columns: minmax(0, 1.5fr) minmax(15rem, 0.5fr);
}
.detail-grid > .card,
.activations {
  overflow: clip;
}
.allocation {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}
.allocation strong {
  color: var(--text-strong);
  font-size: 2.15rem;
  font-variant-numeric: tabular-nums;
}
.allocation span {
  color: var(--text-muted);
  font-size: 0.875rem;
}
.allocation .metric-bar {
  margin-top: 0.75rem;
}
.activations {
  margin-top: 1rem;
}
@media (max-width: 900px) {
  .detail-grid {
    grid-template-columns: 1fr;
  }
}
</style>
