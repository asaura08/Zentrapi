<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { Copy, KeyRound, Search } from "lucide-vue-next";
import AppDialog from "@/components/AppDialog.vue";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import PaginatorBar from "@/components/PaginatorBar.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import type { CreatedLicense, LicenseSummary, Page, Plan, Product } from "@/types/api";
import { errorMessage, formatDate, percent } from "@/utils/format";

const session = useSessionStore();
const queryClient = useQueryClient();
const page = ref(1);
const pageSize = 25;
const searchInput = ref("");
const search = ref("");
const status = ref("");
const productFilter = ref("");
const createOpen = ref(false);
const credentialOpen = ref(false);
const credential = ref("");
const mutationError = ref("");
const copyStatus = ref("");
const form = reactive<{
  label: string;
  product_id: string;
  plan_id: string;
  max_devices: number | "";
  expires_at: string;
}>({ label: "", product_id: "", plan_id: "", max_devices: "", expires_at: "" });
const canManage = computed(() => session.can("license:manage"));

const productsQuery = useQuery({
  queryKey: ["products", "license-options"],
  queryFn: () => apiRequest<Page<Product>>("/products?page=1&page_size=100&active=true"),
});
const plansQuery = useQuery({
  queryKey: ["plans", "license-options"],
  queryFn: () => apiRequest<Page<Plan>>("/plans?page=1&page_size=100&active=true"),
});
const availablePlans = computed(() =>
  (plansQuery.data.value?.items || []).filter(
    (plan) => !form.product_id || plan.product_id === form.product_id,
  ),
);
const licensesQuery = useQuery({
  queryKey: computed(() => [
    "licenses",
    session.activeOrganizationId,
    page.value,
    search.value,
    status.value,
    productFilter.value,
  ]),
  queryFn: () => {
    const params = new URLSearchParams({
      page: String(page.value),
      page_size: String(pageSize),
      search: search.value,
      status: status.value,
      product_id: productFilter.value,
    });
    return apiRequest<Page<LicenseSummary>>(`/licenses?${params}`);
  },
});

const createMutation = useMutation({
  mutationFn: () =>
    apiRequest<CreatedLicense>("/licenses", {
      method: "POST",
      body: {
        label: form.label.trim(),
        product_id: form.product_id,
        plan_id: form.plan_id || null,
        max_devices: form.max_devices === "" ? null : form.max_devices,
        expires_at: form.expires_at ? new Date(`${form.expires_at}T23:59:59Z`).toISOString() : null,
      },
    }),
  onSuccess: async (created) => {
    credential.value = created.activation_credential;
    createOpen.value = false;
    credentialOpen.value = true;
    await queryClient.invalidateQueries({ queryKey: ["licenses"] });
    await queryClient.invalidateQueries({ queryKey: ["overview"] });
  },
  onError: (reason) => {
    mutationError.value = errorMessage(reason);
  },
});

function applyFilters(): void {
  page.value = 1;
  search.value = searchInput.value.trim();
}
function openCreate(): void {
  Object.assign(form, {
    label: "",
    product_id: productsQuery.data.value?.items[0]?.id || "",
    plan_id: "",
    max_devices: "",
    expires_at: "",
  });
  mutationError.value = "";
  createOpen.value = true;
}
function productChanged(): void {
  if (!availablePlans.value.some((plan) => plan.id === form.plan_id)) form.plan_id = "";
}
function closeCredential(): void {
  credential.value = "";
  copyStatus.value = "";
  credentialOpen.value = false;
}
async function copyCredential(): Promise<void> {
  try {
    await navigator.clipboard.writeText(credential.value);
    copyStatus.value = "Copied to clipboard.";
  } catch {
    copyStatus.value = "Copy failed. Select the credential and copy it manually.";
  }
}
</script>

<template>
  <PageHeader
    eyebrow="Entitlements"
    title="Licenses"
    description="Issue, inspect and revoke signed access grants for this organization."
  >
    <template #actions
      ><button v-if="canManage" class="button button--primary" type="button" @click="openCreate">
        <KeyRound :size="17" /> Issue license
      </button></template
    >
  </PageHeader>
  <form class="toolbar" role="search" @submit.prevent="applyFilters">
    <div class="toolbar__filters">
      <label class="search-field"
        ><span class="sr-only">Search licenses</span><Search :size="17" /><input
          v-model="searchInput"
          class="input"
          placeholder="Search license label" /></label
      ><select
        v-model="productFilter"
        class="select filter"
        aria-label="Filter by product"
        @change="page = 1"
      >
        <option value="">All products</option>
        <option
          v-for="product in productsQuery.data.value?.items"
          :key="product.id"
          :value="product.id"
        >
          {{ product.name }}
        </option></select
      ><select
        v-model="status"
        class="select filter"
        aria-label="Filter by license status"
        @change="page = 1"
      >
        <option value="">All states</option>
        <option value="active">Active</option>
        <option value="suspended">Suspended</option>
        <option value="expired">Expired</option>
        <option value="revoked">Revoked</option></select
      ><button class="button button--secondary" type="submit">Apply filters</button>
    </div>
  </form>
  <section class="card">
    <AsyncPanel
      :loading="licensesQuery.isPending.value"
      :error="licensesQuery.error.value ? errorMessage(licensesQuery.error.value) : null"
      :empty="licensesQuery.data.value?.items.length === 0"
      empty-title="No licenses found"
      empty-text="Issue a license or adjust the current filters."
      @retry="licensesQuery.refetch()"
    >
      <div v-if="licensesQuery.data.value" class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>License</th>
              <th>Product / plan</th>
              <th>Devices</th>
              <th>Status</th>
              <th>Expires</th>
              <th><span class="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="license in licensesQuery.data.value.items" :key="license.id">
              <td>
                <span class="table__primary">{{ license.label }}</span><span
                  class="table__secondary mono"
                  >{{ license.id.slice(0, 12) }}… · rev {{ license.revision }}</span
                >
              </td>
              <td>
                <span class="table__primary">{{ license.product_name }}</span><span
                  class="table__secondary"
                  >{{ license.plan_name || "Custom limits" }}</span
                >
              </td>
              <td>
                <span>{{ license.devices_used }} / {{ license.max_devices }}</span>
                <div class="metric-bar device-bar">
                  <span
                    :style="{ width: `${percent(license.devices_used, license.max_devices)}%` }"
                  />
                </div>
              </td>
              <td><StatusBadge :status="license.status" /></td>
              <td>{{ formatDate(license.expires_at) }}</td>
              <td>
                <div class="table__actions">
                  <router-link
                    class="button button--secondary button--compact"
                    :to="`/app/licenses/${license.id}`"
                    >Inspect</router-link
                  >
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginatorBar
        v-if="licensesQuery.data.value"
        :page="page"
        :page-size="pageSize"
        :total="licensesQuery.data.value.total"
        :disabled="licensesQuery.isFetching.value"
        @change="page = $event"
      />
    </AsyncPanel>
  </section>

  <AppDialog
    v-if="createOpen"
    title="Issue a license"
    description="The activation credential will be shown only once."
    size="wide"
    @close="createOpen = false"
  >
    <form class="dialog__body stack" @submit.prevent="createMutation.mutate()">
      <div class="field">
        <label for="license-label">Label</label
        ><input
          id="license-label"
          v-model="form.label"
          class="input"
          data-autofocus
          required
          maxlength="160"
          placeholder="Finance workstation pool"
        />
      </div>
      <div class="field">
        <label for="license-product">Product</label
        ><select
          id="license-product"
          v-model="form.product_id"
          class="select"
          required
          @change="productChanged"
        >
          <option disabled value="">Select a product</option>
          <option
            v-for="product in productsQuery.data.value?.items"
            :key="product.id"
            :value="product.id"
          >
            {{ product.name }}
          </option>
        </select>
      </div>
      <div class="field">
        <label for="license-plan">Plan</label
        ><select id="license-plan" v-model="form.plan_id" class="select">
          <option value="">No plan (custom limits)</option>
          <option v-for="plan in availablePlans" :key="plan.id" :value="plan.id">
            {{ plan.name }} · {{ plan.max_devices }} devices
          </option>
        </select>
      </div>
      <div class="grid grid--2">
        <div class="field">
          <label for="license-devices">Device limit</label
          ><input
            id="license-devices"
            v-model.number="form.max_devices"
            class="input"
            type="number"
            min="1"
            max="10000"
            placeholder="Use plan default"
          />
        </div>
        <div class="field">
          <label for="license-expiry">Expiry date</label
          ><input id="license-expiry" v-model="form.expires_at" class="input" type="date" />
        </div>
      </div>
      <p v-if="mutationError" class="form-error" role="alert">{{ mutationError }}</p>
      <div class="form-actions">
        <button class="button button--secondary" type="button" @click="createOpen = false">
          Cancel</button
        ><button
          class="button button--primary"
          type="submit"
          :disabled="createMutation.isPending.value"
        >
          {{ createMutation.isPending.value ? "Issuing…" : "Issue license" }}
        </button>
      </div>
    </form>
  </AppDialog>
  <AppDialog
    v-if="credentialOpen"
    title="Store this activation credential"
    description="It cannot be recovered after this dialog is closed."
    :dismissible="false"
    size="wide"
  >
    <div class="dialog__body stack">
      <div class="credential">
        <code>{{ credential }}</code><button
          class="button button--secondary"
          type="button"
          data-autofocus
          @click="copyCredential"
        >
          <Copy :size="16" /> Copy
        </button>
      </div>
      <p v-if="copyStatus" class="form-success" role="status">{{ copyStatus }}</p>
      <p class="warning">
        Treat this credential like a password. Deliver it through a secure channel and never place
        it in source control.
      </p>
      <div class="form-actions">
        <button class="button button--primary" type="button" @click="closeCredential">
          I have stored it securely
        </button>
      </div>
    </div>
  </AppDialog>
</template>

<style scoped>
.search-field {
  align-items: center;
  display: flex;
  max-width: 22rem;
  position: relative;
  width: 100%;
}
.search-field svg {
  color: var(--text-muted);
  left: 0.75rem;
  position: absolute;
}
.search-field .input {
  max-width: none;
  padding-left: 2.25rem;
}
.filter {
  max-width: 13rem;
}
.device-bar {
  margin-top: 0.45rem;
  max-width: 8.5rem;
}
.credential {
  align-items: center;
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-left: 3px solid var(--accent);
  border-radius: 0.25rem;
  display: flex;
  gap: 0.75rem;
  padding: 0.85rem;
}
.credential code {
  color: var(--text-strong);
  flex: 1;
  font-size: 0.9rem;
  overflow-wrap: anywhere;
  user-select: all;
}
.warning {
  background: var(--warning-bg);
  border: 1px solid var(--warning-border);
  border-radius: 0.25rem;
  color: var(--warning);
  font-size: 0.875rem;
  margin: 0;
  padding: 0.8rem;
}
.card {
  overflow: clip;
}
@media (max-width: 720px) {
  .search-field,
  .filter {
    max-width: none;
  }
  .credential {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
