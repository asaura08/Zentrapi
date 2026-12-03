<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { Layers3, Search } from "lucide-vue-next";
import AppDialog from "@/components/AppDialog.vue";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import PaginatorBar from "@/components/PaginatorBar.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import type { Page, Plan, Product } from "@/types/api";
import { errorMessage } from "@/utils/format";

const session = useSessionStore();
const queryClient = useQueryClient();
const page = ref(1);
const pageSize = 25;
const searchInput = ref("");
const search = ref("");
const productFilter = ref("");
const dialogOpen = ref(false);
const editingId = ref<string | null>(null);
const feedback = ref("");
const mutationError = ref("");
const form = reactive({
  product_id: "",
  name: "",
  slug: "",
  stripe_price_id: "",
  max_devices: 1,
  entitlements: "{}",
  is_active: true,
});
const canManage = computed(() => Boolean(session.user?.is_platform_admin));

const productsQuery = useQuery({
  queryKey: ["products", "options"],
  queryFn: () => apiRequest<Page<Product>>("/products?page=1&page_size=100&active=true"),
});
const productNames = computed(
  () =>
    new Map((productsQuery.data.value?.items || []).map((product) => [product.id, product.name])),
);
const plansQuery = useQuery({
  queryKey: computed(() => ["plans", page.value, search.value, productFilter.value]),
  queryFn: () => {
    const params = new URLSearchParams({
      page: String(page.value),
      page_size: String(pageSize),
      search: search.value,
      product_id: productFilter.value,
      active: "",
    });
    return apiRequest<Page<Plan>>(`/plans?${params}`);
  },
});

const saveMutation = useMutation({
  mutationFn: async () => {
    let entitlements: Record<string, boolean | number | string>;
    try {
      entitlements = JSON.parse(form.entitlements) as Record<string, boolean | number | string>;
    } catch {
      throw new Error("Entitlements must be valid JSON.");
    }
    return apiRequest<Plan>(editingId.value ? `/plans/${editingId.value}` : "/plans", {
      method: editingId.value ? "PATCH" : "POST",
      body: {
        product_id: form.product_id,
        name: form.name,
        slug: form.slug,
        stripe_price_id: form.stripe_price_id.trim() || null,
        max_devices: form.max_devices,
        entitlements,
        is_active: form.is_active,
      },
    });
  },
  onSuccess: async () => {
    feedback.value = editingId.value ? "Plan updated." : "Plan created.";
    dialogOpen.value = false;
    await queryClient.invalidateQueries({ queryKey: ["plans"] });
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
  editingId.value = null;
  Object.assign(form, {
    product_id: productsQuery.data.value?.items[0]?.id || "",
    name: "",
    slug: "",
    stripe_price_id: "",
    max_devices: 1,
    entitlements: "{}",
    is_active: true,
  });
  mutationError.value = "";
  dialogOpen.value = true;
}
function openEdit(plan: Plan): void {
  editingId.value = plan.id;
  Object.assign(form, {
    product_id: plan.product_id,
    name: plan.name,
    slug: plan.slug,
    stripe_price_id: plan.stripe_price_id || "",
    max_devices: plan.max_devices,
    entitlements: JSON.stringify(plan.entitlements, null, 2),
    is_active: plan.is_active,
  });
  mutationError.value = "";
  dialogOpen.value = true;
}
</script>

<template>
  <PageHeader
    eyebrow="Catalog"
    title="Plans"
    description="Bundle enforceable device limits and product entitlements into reusable plans."
  >
    <template #actions
      ><button v-if="canManage" class="button button--primary" type="button" @click="openCreate">
        <Layers3 :size="17" /> New plan
      </button></template
    >
  </PageHeader>
  <p v-if="feedback" class="feedback" role="status">{{ feedback }}</p>
  <form class="toolbar" role="search" @submit.prevent="applyFilters">
    <div class="toolbar__filters">
      <label class="search-field"
        ><span class="sr-only">Search plans</span><Search :size="17" /><input
          v-model="searchInput"
          class="input"
          placeholder="Search name or slug" /></label
      ><select
        v-model="productFilter"
        class="select product-filter"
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
      ><button class="button button--secondary" type="submit">Apply filters</button>
    </div>
  </form>
  <section class="card">
    <AsyncPanel
      :loading="plansQuery.isPending.value"
      :error="plansQuery.error.value ? errorMessage(plansQuery.error.value) : null"
      :empty="plansQuery.data.value?.items.length === 0"
      empty-title="No plans found"
      empty-text="Plans created for your products will appear here."
      @retry="plansQuery.refetch()"
    >
      <div v-if="plansQuery.data.value" class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>Plan</th>
              <th>Product</th>
              <th>Device limit</th>
              <th>Entitlements</th>
              <th>Status</th>
              <th><span class="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="plan in plansQuery.data.value.items" :key="plan.id">
              <td>
                <span class="table__primary">{{ plan.name }}</span><span
                  class="table__secondary mono"
                  >{{ plan.slug }}</span
                >
              </td>
              <td>{{ productNames.get(plan.product_id) || plan.product_id }}</td>
              <td>{{ plan.max_devices }}</td>
              <td>
                <span class="entitlement-count"
                  >{{ Object.keys(plan.entitlements).length }} keys</span
                >
              </td>
              <td><StatusBadge :status="plan.is_active ? 'active' : 'inactive'" /></td>
              <td>
                <div v-if="canManage" class="table__actions">
                  <button
                    class="button button--secondary button--compact"
                    type="button"
                    @click="openEdit(plan)"
                  >
                    Edit
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginatorBar
        v-if="plansQuery.data.value"
        :page="page"
        :page-size="pageSize"
        :total="plansQuery.data.value.total"
        :disabled="plansQuery.isFetching.value"
        @change="page = $event"
      />
    </AsyncPanel>
  </section>

  <AppDialog
    v-if="dialogOpen"
    :title="editingId ? 'Edit plan' : 'Create plan'"
    description="Changes apply to licenses when the backend advances their revision."
    size="wide"
    @close="dialogOpen = false"
  >
    <form class="dialog__body stack" @submit.prevent="saveMutation.mutate()">
      <div class="field">
        <label for="plan-product">Product</label
        ><select
          id="plan-product"
          v-model="form.product_id"
          class="select"
          data-autofocus
          required
          :disabled="Boolean(editingId)"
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
      <div class="grid grid--2">
        <div class="field">
          <label for="plan-name">Name</label
          ><input id="plan-name" v-model="form.name" class="input" required maxlength="160" />
        </div>
        <div class="field">
          <label for="plan-slug">Slug</label
          ><input
            id="plan-slug"
            v-model="form.slug"
            class="input mono"
            required
            maxlength="80"
            pattern="[a-z0-9]+(?:-[a-z0-9]+)*"
          />
        </div>
      </div>
      <div class="grid grid--2">
        <div class="field">
          <label for="max-devices">Maximum devices</label
          ><input
            id="max-devices"
            v-model.number="form.max_devices"
            class="input"
            type="number"
            min="1"
            max="10000"
            required
          />
        </div>
        <div class="field">
          <label for="stripe-price">Stripe price ID</label
          ><input
            id="stripe-price"
            v-model="form.stripe_price_id"
            class="input mono"
            placeholder="Optional"
          />
        </div>
      </div>
      <div class="field">
        <label for="entitlements">Entitlements (JSON)</label
        ><textarea
          id="entitlements"
          v-model="form.entitlements"
          class="textarea mono"
          spellcheck="false"
          required
        />
        <p class="field__hint">Use a flat JSON object of boolean, number or string values.</p>
      </div>
      <label class="check"
        ><input v-model="form.is_active" type="checkbox" /> Active and available for new
        licenses</label
      >
      <p v-if="mutationError" class="form-error" role="alert">{{ mutationError }}</p>
      <div class="form-actions">
        <button class="button button--secondary" type="button" @click="dialogOpen = false">
          Cancel</button
        ><button
          class="button button--primary"
          type="submit"
          :disabled="saveMutation.isPending.value"
        >
          {{ saveMutation.isPending.value ? "Saving…" : "Save plan" }}
        </button>
      </div>
    </form>
  </AppDialog>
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
.search-field {
  align-items: center;
  display: flex;
  max-width: 24rem;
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
.product-filter {
  max-width: 14rem;
}
.entitlement-count {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: 0.2rem;
  color: var(--text);
  display: inline-flex;
  font-family: var(--font-mono);
  font-size: 0.875rem;
  padding: 0.2rem 0.45rem;
}
.check {
  align-items: center;
  display: flex;
  font-size: 0.875rem;
  gap: 0.55rem;
}
.check input {
  accent-color: var(--accent);
  height: 1rem;
  width: 1rem;
}
.card {
  overflow: clip;
}
@media (max-width: 720px) {
  .search-field,
  .product-filter {
    max-width: none;
  }
}
</style>
