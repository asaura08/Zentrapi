<script setup lang="ts">
import { computed, ref } from "vue";
import { useQuery } from "@tanstack/vue-query";
import { Filter, RefreshCw } from "lucide-vue-next";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import PaginatorBar from "@/components/PaginatorBar.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import type { AuditEvent, Page } from "@/types/api";
import { errorMessage, formatDate } from "@/utils/format";

const session = useSessionStore();
const page = ref(1);
const pageSize = 25;
const actionInput = ref("");
const action = ref("");
const auditQuery = useQuery({
  queryKey: computed(() => ["audit", session.activeOrganizationId, page.value, action.value]),
  queryFn: () =>
    apiRequest<Page<AuditEvent>>(
      `/audit?page=${page.value}&page_size=${pageSize}&action=${encodeURIComponent(action.value)}`,
    ),
});
function applyFilter(): void {
  page.value = 1;
  action.value = actionInput.value.trim();
}
</script>

<template>
  <PageHeader
    eyebrow="Evidence"
    title="Audit log"
    description="Review security-sensitive activity within the current organization."
  >
    <template #actions
      ><button
        class="button button--secondary"
        type="button"
        :disabled="auditQuery.isFetching.value"
        @click="auditQuery.refetch()"
      >
        <RefreshCw :size="16" /> Refresh
      </button></template
    >
  </PageHeader>
  <form class="toolbar" @submit.prevent="applyFilter">
    <div class="toolbar__filters">
      <label class="action-field"
        ><span class="sr-only">Filter exact action</span><Filter :size="16" /><input
          v-model="actionInput"
          class="input mono"
          placeholder="Exact action, e.g. license.created" /></label
      ><button class="button button--secondary" type="submit">Apply filter</button
      ><button
        v-if="action"
        class="button button--secondary"
        type="button"
        @click="
          actionInput = '';
          applyFilter();
        "
      >
        Clear
      </button>
    </div>
  </form>
  <section class="card">
    <AsyncPanel
      :loading="auditQuery.isPending.value"
      :error="auditQuery.error.value ? errorMessage(auditQuery.error.value) : null"
      :empty="auditQuery.data.value?.items.length === 0"
      empty-title="No audit events"
      empty-text="Security-sensitive operations will be recorded here."
      @retry="auditQuery.refetch()"
    >
      <div v-if="auditQuery.data.value" class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Action</th>
              <th>Resource</th>
              <th>Actor</th>
              <th>Outcome</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="event in auditQuery.data.value.items" :key="event.id">
              <td>{{ formatDate(event.created_at) }}</td>
              <td>
                <span class="table__primary mono">{{ event.action }}</span>
              </td>
              <td>
                <span class="table__primary">{{ event.resource_type }}</span><span
                  v-if="event.resource_id"
                  class="table__secondary mono"
                  >{{ event.resource_id }}</span
                >
              </td>
              <td class="mono">
                {{ event.actor_user_id ? event.actor_user_id.slice(0, 12) + "…" : "System" }}
              </td>
              <td><StatusBadge :status="event.outcome" /></td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginatorBar
        v-if="auditQuery.data.value"
        :page="page"
        :page-size="pageSize"
        :total="auditQuery.data.value.total"
        :disabled="auditQuery.isFetching.value"
        @change="page = $event"
      />
    </AsyncPanel>
  </section>
</template>

<style scoped>
.action-field {
  align-items: center;
  display: flex;
  max-width: 27rem;
  position: relative;
  width: 100%;
}
.action-field svg {
  color: var(--text-muted);
  left: 0.75rem;
  position: absolute;
}
.action-field .input {
  max-width: none;
  padding-left: 2.2rem;
}
.card {
  overflow: clip;
}
.table td:first-child {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
@media (max-width: 720px) {
  .action-field {
    max-width: none;
  }
}
</style>
