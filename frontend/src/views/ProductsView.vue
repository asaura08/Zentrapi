<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { PackagePlus, Search } from "lucide-vue-next";
import AppDialog from "@/components/AppDialog.vue";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import PaginatorBar from "@/components/PaginatorBar.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import type { Page, Product } from "@/types/api";
import { errorMessage } from "@/utils/format";

const session = useSessionStore();
const queryClient = useQueryClient();
const page = ref(1);
const pageSize = 25;
const searchInput = ref("");
const search = ref("");
const active = ref("");
const dialogOpen = ref(false);
const editingId = ref<string | null>(null);
const feedback = ref("");
const mutationError = ref("");
const form = reactive({ name: "", slug: "", audience: "desktop", is_active: true });
const canManage = computed(() => Boolean(session.user?.is_platform_admin));

const productsQuery = useQuery({
  queryKey: computed(() => ["products", page.value, search.value, active.value]),
  queryFn: () =>
    apiRequest<Page<Product>>(
      `/products?page=${page.value}&page_size=${pageSize}&search=${encodeURIComponent(search.value)}&active=${active.value}`,
    ),
});

const saveMutation = useMutation({
  mutationFn: () =>
    apiRequest<Product>(editingId.value ? `/products/${editingId.value}` : "/products", {
      method: editingId.value ? "PATCH" : "POST",
      body: { ...form },
    }),
  onSuccess: async () => {
    feedback.value = editingId.value ? "Product updated." : "Product created.";
    dialogOpen.value = false;
    await queryClient.invalidateQueries({ queryKey: ["products"] });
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
  Object.assign(form, { name: "", slug: "", audience: "desktop", is_active: true });
  mutationError.value = "";
  dialogOpen.value = true;
}
function openEdit(product: Product): void {
  editingId.value = product.id;
  Object.assign(form, {
    name: product.name,
    slug: product.slug,
    audience: product.audience,
    is_active: product.is_active,
  });
  mutationError.value = "";
  dialogOpen.value = true;
}
</script>

<template>
  <PageHeader
    eyebrow="Catalog"
    title="Products"
    description="Define the software products that receive signed licenses and entitlements."
  >
    <template #actions
      ><button v-if="canManage" class="button button--primary" type="button" @click="openCreate">
        <PackagePlus :size="17" /> New product
      </button></template
    >
  </PageHeader>
  <p v-if="feedback" class="feedback" role="status">{{ feedback }}</p>
  <form class="toolbar" role="search" @submit.prevent="applyFilters">
    <div class="toolbar__filters">
      <label class="search-field"
        ><span class="sr-only">Search products</span><Search :size="17" /><input
          v-model="searchInput"
          class="input"
          placeholder="Search name or slug" /></label
      ><select
        v-model="active"
        class="select active-filter"
        aria-label="Filter by product status"
        @change="page = 1"
      >
        <option value="">All states</option>
        <option value="true">Active</option>
        <option value="false">Inactive</option></select
      ><button class="button button--secondary" type="submit">Apply filters</button>
    </div>
  </form>
  <section class="card">
    <AsyncPanel
      :loading="productsQuery.isPending.value"
      :error="productsQuery.error.value ? errorMessage(productsQuery.error.value) : null"
      :empty="productsQuery.data.value?.items.length === 0"
      empty-title="No products found"
      empty-text="Products created for this platform will appear here."
      @retry="productsQuery.refetch()"
    >
      <div v-if="productsQuery.data.value" class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>Product</th>
              <th>Audience</th>
              <th>Status</th>
              <th><span class="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="product in productsQuery.data.value.items" :key="product.id">
              <td>
                <span class="table__primary">{{ product.name }}</span><span
                  class="table__secondary mono"
                  >{{ product.slug }}</span
                >
              </td>
              <td>{{ product.audience }}</td>
              <td><StatusBadge :status="product.is_active ? 'active' : 'inactive'" /></td>
              <td>
                <div v-if="canManage" class="table__actions">
                  <button
                    class="button button--secondary button--compact"
                    type="button"
                    @click="openEdit(product)"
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
        v-if="productsQuery.data.value"
        :page="page"
        :page-size="pageSize"
        :total="productsQuery.data.value.total"
        :disabled="productsQuery.isFetching.value"
        @change="page = $event"
      />
    </AsyncPanel>
  </section>

  <AppDialog
    v-if="dialogOpen"
    :title="editingId ? 'Edit product' : 'Create product'"
    description="Slugs are stable identifiers used by integrations."
    @close="dialogOpen = false"
  >
    <form class="dialog__body stack" @submit.prevent="saveMutation.mutate()">
      <div class="field">
        <label for="product-name">Name</label
        ><input
          id="product-name"
          v-model="form.name"
          class="input"
          data-autofocus
          required
          maxlength="160"
        />
      </div>
      <div class="field">
        <label for="product-slug">Slug</label
        ><input
          id="product-slug"
          v-model="form.slug"
          class="input mono"
          required
          maxlength="80"
          pattern="[a-z0-9]+(?:-[a-z0-9]+)*"
          placeholder="desktop-suite"
        />
      </div>
      <div class="field">
        <label for="product-audience">Audience</label
        ><input
          id="product-audience"
          v-model="form.audience"
          class="input"
          maxlength="120"
          required
          placeholder="desktop"
        />
      </div>
      <label class="check"
        ><input v-model="form.is_active" type="checkbox" /> Active and available for
        licensing</label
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
          {{ saveMutation.isPending.value ? "Saving…" : "Save product" }}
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
.active-filter {
  max-width: 11rem;
}
.check {
  align-items: center;
  color: var(--text);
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
  .active-filter {
    max-width: none;
  }
}
</style>
