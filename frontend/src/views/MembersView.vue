<script setup lang="ts">
import { computed, ref } from "vue";
import { useMutation, useQuery, useQueryClient } from "@tanstack/vue-query";
import { Search, UserPlus } from "lucide-vue-next";
import AppDialog from "@/components/AppDialog.vue";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import PaginatorBar from "@/components/PaginatorBar.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import type { Member, Page, Role } from "@/types/api";
import { errorMessage, formatDate, formatRole, userLabel } from "@/utils/format";

const session = useSessionStore();
const queryClient = useQueryClient();
const page = ref(1);
const pageSize = 25;
const searchInput = ref("");
const search = ref("");
const role = ref("");
const inviteOpen = ref(false);
const inviteEmail = ref("");
const inviteRole = ref<Role>("viewer");
const feedback = ref("");
const mutationError = ref("");
const canManage = computed(() => session.can("member:manage"));

const membersQuery = useQuery({
  queryKey: computed(() => [
    "members",
    session.activeOrganizationId,
    page.value,
    search.value,
    role.value,
  ]),
  queryFn: () =>
    apiRequest<Page<Member>>(
      `/members?page=${page.value}&page_size=${pageSize}&search=${encodeURIComponent(search.value)}&role=${encodeURIComponent(role.value)}`,
    ),
});

const inviteMutation = useMutation({
  mutationFn: () =>
    apiRequest("/members/invitations", {
      method: "POST",
      body: { email: inviteEmail.value.trim(), role: inviteRole.value },
    }),
  onSuccess: async () => {
    feedback.value = `Invitation sent to ${inviteEmail.value.trim()}.`;
    inviteEmail.value = "";
    inviteRole.value = "viewer";
    inviteOpen.value = false;
    await queryClient.invalidateQueries({ queryKey: ["members"] });
  },
  onError: (reason) => {
    mutationError.value = errorMessage(reason);
  },
});

const updateMutation = useMutation({
  mutationFn: ({ id, nextRole }: { id: string; nextRole: Role }) =>
    apiRequest(`/members/${id}`, { method: "PATCH", body: { role: nextRole } }),
  onSuccess: () => queryClient.invalidateQueries({ queryKey: ["members"] }),
  onError: (reason) => {
    feedback.value = errorMessage(reason);
  },
});

const removeMutation = useMutation({
  mutationFn: (id: string) => apiRequest(`/members/${id}`, { method: "DELETE" }),
  onSuccess: () => queryClient.invalidateQueries({ queryKey: ["members"] }),
  onError: (reason) => {
    feedback.value = errorMessage(reason);
  },
});

function applyFilters(): void {
  page.value = 1;
  search.value = searchInput.value.trim();
}
function changeRole(member: Member, event: Event): void {
  updateMutation.mutate({
    id: member.id,
    nextRole: (event.target as HTMLSelectElement).value as Role,
  });
}
function removeMember(member: Member): void {
  if (window.confirm(`Remove ${member.email} from this organization?`))
    removeMutation.mutate(member.id);
}
function openInvite(): void {
  mutationError.value = "";
  inviteOpen.value = true;
}
</script>

<template>
  <PageHeader
    eyebrow="Access control"
    title="Members"
    description="Invite people, assign least-privilege roles and review organization access."
  >
    <template #actions
      ><button v-if="canManage" class="button button--primary" type="button" @click="openInvite">
        <UserPlus :size="17" /> Invite member
      </button></template
    >
  </PageHeader>
  <p v-if="feedback" class="feedback" role="status">{{ feedback }}</p>
  <div class="toolbar">
    <form class="toolbar__filters" role="search" @submit.prevent="applyFilters">
      <label class="search-field"
        ><span class="sr-only">Search members</span><Search :size="17" aria-hidden="true" /><input
          v-model="searchInput"
          class="input"
          placeholder="Search by email"
      /></label>
      <select
        v-model="role"
        class="select role-filter"
        aria-label="Filter by role"
        @change="page = 1"
      >
        <option value="">All roles</option>
        <option value="tenant_admin">Tenant admin</option>
        <option value="license_manager">License manager</option>
        <option value="auditor">Auditor</option>
        <option value="viewer">Viewer</option>
      </select>
      <button class="button button--secondary" type="submit">Apply filters</button>
    </form>
  </div>
  <section class="card">
    <AsyncPanel
      :loading="membersQuery.isPending.value"
      :error="membersQuery.error.value ? errorMessage(membersQuery.error.value) : null"
      :empty="membersQuery.data.value?.items.length === 0"
      empty-title="No members found"
      empty-text="Adjust the filters or invite someone to this organization."
      @retry="membersQuery.refetch()"
    >
      <div v-if="membersQuery.data.value" class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>Member</th>
              <th>Role</th>
              <th>Status</th>
              <th>Joined</th>
              <th><span class="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="member in membersQuery.data.value.items" :key="member.id">
              <td>
                <span class="table__primary">{{ userLabel(member.email) }}</span><span
                  class="table__secondary"
                  >{{ member.email }}</span
                >
              </td>
              <td>
                <select
                  v-if="canManage"
                  class="select role-select"
                  :value="member.role"
                  :aria-label="`Role for ${member.email}`"
                  :disabled="updateMutation.isPending.value"
                  @change="changeRole(member, $event)"
                >
                  <option value="tenant_admin">Tenant admin</option>
                  <option value="license_manager">License manager</option>
                  <option value="auditor">Auditor</option>
                  <option value="viewer">Viewer</option></select
                ><span v-else>{{ formatRole(member.role) }}</span>
              </td>
              <td><StatusBadge :status="member.status || 'active'" /></td>
              <td>{{ formatDate(member.created_at) }}</td>
              <td>
                <div v-if="canManage" class="table__actions">
                  <button
                    class="button button--danger button--compact"
                    type="button"
                    :disabled="removeMutation.isPending.value"
                    @click="removeMember(member)"
                  >
                    Remove
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginatorBar
        v-if="membersQuery.data.value"
        :page="page"
        :page-size="pageSize"
        :total="membersQuery.data.value.total"
        :disabled="membersQuery.isFetching.value"
        @change="page = $event"
      />
    </AsyncPanel>
  </section>

  <AppDialog
    v-if="inviteOpen"
    title="Invite a member"
    description="They will receive a single-use link to join this organization."
    @close="inviteOpen = false"
  >
    <form class="dialog__body stack" @submit.prevent="inviteMutation.mutate()">
      <div class="field">
        <label for="invite-email">Email</label
        ><input
          id="invite-email"
          v-model="inviteEmail"
          class="input"
          data-autofocus
          type="email"
          autocomplete="email"
          required
        />
      </div>
      <div class="field">
        <label for="invite-role">Role</label
        ><select id="invite-role" v-model="inviteRole" class="select">
          <option value="tenant_admin">Tenant admin</option>
          <option value="license_manager">License manager</option>
          <option value="auditor">Auditor</option>
          <option value="viewer">Viewer</option>
        </select>
        <p class="field__hint">Choose the narrowest role that supports their responsibilities.</p>
      </div>
      <p v-if="mutationError" class="form-error" role="alert">{{ mutationError }}</p>
      <div class="form-actions">
        <button class="button button--secondary" type="button" @click="inviteOpen = false">
          Cancel</button
        ><button
          class="button button--primary"
          type="submit"
          :disabled="inviteMutation.isPending.value"
        >
          {{ inviteMutation.isPending.value ? "Sending…" : "Send invitation" }}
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
.role-filter {
  max-width: 13rem;
}
.role-select {
  min-height: 2.3rem;
  padding: 0.35rem 0.5rem;
  width: auto;
}
.card {
  overflow: clip;
}
@media (max-width: 720px) {
  .search-field,
  .role-filter {
    max-width: none;
  }
}
</style>
