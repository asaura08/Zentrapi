<script setup lang="ts">
import { reactive, ref } from "vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { Building2, Search } from "lucide-vue-next";
import AppDialog from "@/components/AppDialog.vue";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import PaginatorBar from "@/components/PaginatorBar.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { apiRequest } from "@/api/client";
import type { OrganizationDetail, Page } from "@/types/api";
import { errorMessage } from "@/utils/format";

const queryClient = useQueryClient();
const page = ref(1);
const pageSize = 25;
const searchInput = ref("");
const search = ref("");
const dialogOpen = ref(false);
const feedback = ref("");
const mutationError = ref("");
const form = reactive({ name: "", slug: "" });
const organizationsQuery = useQuery({
  queryKey: () => ["platform-organizations", page.value, search.value],
  queryFn: () =>
    apiRequest<Page<OrganizationDetail>>(
      `/platform/organizations?page=${page.value}&page_size=${pageSize}&search=${encodeURIComponent(search.value)}`,
    ),
});
const createMutation = useMutation({
  mutationFn: () =>
    apiRequest<OrganizationDetail>("/organizations", { method: "POST", body: { ...form } }),
  onSuccess: async () => {
    feedback.value = "Organization created and assigned to your account.";
    dialogOpen.value = false;
    await queryClient.invalidateQueries({ queryKey: ["platform-organizations"] });
  },
  onError: (reason) => {
    mutationError.value = errorMessage(reason);
  },
});
function applySearch(): void {
  page.value = 1;
  search.value = searchInput.value.trim();
}
function openCreate(): void {
  Object.assign(form, { name: "", slug: "" });
  mutationError.value = "";
  dialogOpen.value = true;
}
</script>

<template>
  <PageHeader
    eyebrow="Platform administration"
    title="Organizations"
    description="Review tenant boundaries and provision new organization workspaces."
  >
    <template #actions
      ><button class="button button--primary" type="button" @click="openCreate">
        <Building2 :size="17" /> New organization
      </button></template
    >
  </PageHeader>
  <p v-if="feedback" class="feedback" role="status">{{ feedback }}</p>
  <form class="toolbar" role="search" @submit.prevent="applySearch">
    <div class="toolbar__filters">
      <label class="search-field"
        ><span class="sr-only">Search organizations</span><Search :size="17" /><input
          v-model="searchInput"
          class="input"
          placeholder="Search name or slug" /></label
      ><button class="button button--secondary" type="submit">Search</button>
    </div>
  </form>
  <section class="card">
    <AsyncPanel
      :loading="organizationsQuery.isPending.value"
      :error="organizationsQuery.error.value ? errorMessage(organizationsQuery.error.value) : null"
      :empty="organizationsQuery.data.value?.items.length === 0"
      empty-title="No organizations found"
      empty-text="Create the first tenant or adjust your search."
      @retry="organizationsQuery.refetch()"
      ><div v-if="organizationsQuery.data.value" class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>Organization</th>
              <th>ID</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="organization in organizationsQuery.data.value.items" :key="organization.id">
              <td>
                <span class="table__primary">{{ organization.name }}</span><span
                  class="table__secondary mono"
                  >{{ organization.slug }}</span
                >
              </td>
              <td class="mono">{{ organization.id }}</td>
              <td><StatusBadge :status="organization.status" /></td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginatorBar
        v-if="organizationsQuery.data.value"
        :page="page"
        :page-size="pageSize"
        :total="organizationsQuery.data.value.total"
        :disabled="organizationsQuery.isFetching.value"
        @change="page = $event"
    /></AsyncPanel>
  </section>
  <AppDialog
    v-if="dialogOpen"
    title="Create organization"
    description="This creates a new tenant boundary and assigns you as tenant admin."
    @close="dialogOpen = false"
  >
    <form class="dialog__body stack" @submit.prevent="createMutation.mutate()">
      <div class="field">
        <label for="organization-name">Name</label
        ><input
          id="organization-name"
          v-model="form.name"
          class="input"
          data-autofocus
          required
          minlength="2"
          maxlength="160"
        />
      </div>
      <div class="field">
        <label for="organization-slug">Slug</label
        ><input
          id="organization-slug"
          v-model="form.slug"
          class="input mono"
          required
          minlength="2"
          maxlength="80"
          pattern="[a-z0-9]+(?:-[a-z0-9]+)*"
        />
        <p class="field__hint">Lowercase letters, numbers and single hyphens.</p>
      </div>
      <p v-if="mutationError" class="form-error" role="alert">{{ mutationError }}</p>
      <div class="form-actions">
        <button class="button button--secondary" type="button" @click="dialogOpen = false">
          Cancel</button
        ><button
          class="button button--primary"
          type="submit"
          :disabled="createMutation.isPending.value"
        >
          {{ createMutation.isPending.value ? "Creating…" : "Create organization" }}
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
.card {
  overflow: clip;
}
@media (max-width: 720px) {
  .search-field {
    max-width: none;
  }
}
</style>
