<script setup lang="ts">
import { computed } from "vue";
import { useQuery } from "@tanstack/vue-query";
import { Building2, KeyRound, Laptop, Users } from "lucide-vue-next";
import AsyncPanel from "@/components/AsyncPanel.vue";
import PageHeader from "@/components/PageHeader.vue";
import StatCard from "@/components/StatCard.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { apiRequest } from "@/api/client";
import { useSessionStore } from "@/stores/session";
import type { OverviewSummary } from "@/types/api";
import { errorMessage, formatDate, percent } from "@/utils/format";

const session = useSessionStore();
const query = useQuery({
  queryKey: computed(() => ["overview", session.activeOrganizationId]),
  queryFn: () => apiRequest<OverviewSummary>("/overview"),
  enabled: computed(() => Boolean(session.activeOrganizationId)),
});
const utilization = computed(() =>
  query.data.value
    ? percent(query.data.value.device_slots_used, query.data.value.device_slots_total)
    : 0,
);

function activityLabel(action: string): string {
  const label = action.replaceAll(".", " ").replaceAll("_", " ");
  return label.charAt(0).toUpperCase() + label.slice(1);
}
</script>

<template>
  <PageHeader
    :eyebrow="`Workspace / ${session.activeOrganization?.name || 'Organization'}`"
    title="Overview"
    description="License allocation, device usage and the latest changes to this workspace."
  >
    <template #actions>
      <router-link class="button button--primary" to="/app/licenses"
        >Open license register</router-link
      >
    </template>
  </PageHeader>

  <AsyncPanel
    :loading="query.isPending.value"
    :error="query.error.value ? errorMessage(query.error.value) : null"
    :empty="!session.activeOrganizationId"
    empty-title="No active organization"
    empty-text="Select an organization to see its operational data."
    @retry="query.refetch()"
  >
    <template v-if="query.data.value">
      <section class="metrics-strip" aria-label="Workspace totals">
        <StatCard
          label="Organizations"
          :value="query.data.value.organizations"
          detail="Available workspaces"
          :icon="Building2"
        />
        <StatCard
          label="Members"
          :value="query.data.value.members"
          detail="With workspace access"
          :icon="Users"
        />
        <StatCard
          label="Active licenses"
          :value="query.data.value.active_licenses"
          detail="Currently enforceable"
          :icon="KeyRound"
        />
        <StatCard
          label="Device allocation"
          :value="`${utilization}%`"
          :detail="`${query.data.value.device_slots_used} of ${query.data.value.device_slots_total} slots`"
          :icon="Laptop"
        />
      </section>

      <section class="workbench-grid">
        <article class="workbench-panel capacity-panel">
          <header class="panel-header">
            <div>
              <p class="panel-kicker">Allocation</p>
              <h2>Device capacity</h2>
            </div>
            <StatusBadge :status="query.data.value.subscription_status || 'none'" />
          </header>
          <div class="capacity-body">
            <div class="capacity-reading">
              <strong>{{ query.data.value.device_slots_used }}</strong>
              <span>of {{ query.data.value.device_slots_total }} slots assigned</span>
            </div>
            <div
              class="metric-bar"
              role="progressbar"
              aria-label="Device slot utilization"
              :aria-valuenow="utilization"
              aria-valuemin="0"
              aria-valuemax="100"
            >
              <span :style="{ width: `${utilization}%` }" />
            </div>
            <dl class="capacity-facts">
              <div>
                <dt>Available</dt>
                <dd>
                  {{ query.data.value.device_slots_total - query.data.value.device_slots_used }}
                </dd>
              </div>
              <div>
                <dt>Utilization</dt>
                <dd>{{ utilization }}%</dd>
              </div>
              <div>
                <dt>Licenses</dt>
                <dd>{{ query.data.value.active_licenses }}</dd>
              </div>
            </dl>
            <p class="panel-note">
              Capacity is calculated from active licenses assigned to this organization.
            </p>
          </div>
        </article>

        <article class="workbench-panel activity-panel">
          <header class="panel-header">
            <div>
              <p class="panel-kicker">History</p>
              <h2>Recent changes</h2>
            </div>
            <router-link to="/app/audit">Full audit log</router-link>
          </header>
          <ol v-if="query.data.value.recent_audit_events.length" class="activity-list">
            <li
              v-for="(event, index) in query.data.value.recent_audit_events"
              :key="event.id"
              class="activity-row"
            >
              <span class="activity-index" aria-hidden="true">{{
                String(index + 1).padStart(2, "0")
              }}</span>
              <div class="activity-copy">
                <strong>{{ activityLabel(event.action) }}</strong>
                <span>{{
                  event.actor_user_id ? `User ${event.actor_user_id.slice(0, 8)}` : "System process"
                }}</span>
              </div>
              <time :datetime="event.created_at">{{ formatDate(event.created_at) }}</time>
              <StatusBadge :status="event.outcome" />
            </li>
          </ol>
          <div v-else class="empty-inline">
            No audit events have been recorded for this organization.
          </div>
        </article>
      </section>
    </template>
  </AsyncPanel>
</template>

<style scoped>
.metrics-strip {
  background: var(--surface-1);
  border: 1px solid var(--border);
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.metrics-strip :deep(.stat-card:not(:last-child)) {
  border-right: 1px solid var(--border);
}
.workbench-grid {
  display: grid;
  gap: 1.25rem;
  grid-template-columns: minmax(19rem, 0.72fr) minmax(31rem, 1.28fr);
  margin-top: 1.25rem;
}
.workbench-panel {
  background: var(--surface-1);
  border: 1px solid var(--border);
  min-width: 0;
}
.panel-header {
  align-items: center;
  border-bottom: 1px solid var(--border);
  display: flex;
  gap: 1rem;
  justify-content: space-between;
  padding: 1.1rem 1.25rem;
}
.panel-header h2 {
  font-size: 1.05rem;
  letter-spacing: -0.015em;
  margin: 0.15rem 0 0;
}
.panel-header a {
  font-size: 0.9375rem;
  font-weight: 650;
}
.panel-kicker {
  color: var(--text-muted);
  font-size: 0.875rem;
  margin: 0;
}
.capacity-body {
  padding: 1.35rem 1.25rem 1.2rem;
}
.capacity-reading {
  align-items: baseline;
  display: flex;
  flex-wrap: wrap;
  gap: 0.55rem;
  margin-bottom: 1.25rem;
}
.capacity-reading strong {
  color: var(--text-strong);
  font-size: clamp(2.8rem, 6vw, 4.25rem);
  font-weight: 650;
  letter-spacing: -0.065em;
  line-height: 0.9;
}
.capacity-reading span {
  color: var(--text-muted);
  font-size: 0.9375rem;
}
.capacity-facts {
  border-bottom: 1px solid var(--border);
  border-top: 1px solid var(--border);
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  margin: 1.35rem 0 1rem;
}
.capacity-facts div {
  padding: 0.8rem 0;
}
.capacity-facts div + div {
  border-left: 1px solid var(--border);
  padding-left: 0.85rem;
}
.capacity-facts dt {
  color: var(--text-muted);
  font-size: 0.875rem;
}
.capacity-facts dd {
  color: var(--text-strong);
  font-size: 1.05rem;
  font-weight: 700;
  margin: 0.15rem 0 0;
}
.panel-note {
  color: var(--text-muted);
  font-size: 0.875rem;
  line-height: 1.55;
  margin: 0;
}
.activity-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.activity-row {
  align-items: center;
  display: grid;
  gap: 0.9rem;
  grid-template-columns: 2rem minmax(0, 1fr) minmax(9rem, auto) auto;
  padding: 1rem 1.25rem;
}
.activity-row + .activity-row {
  border-top: 1px solid var(--border);
}
.activity-index {
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 0.875rem;
}
.activity-copy strong,
.activity-copy span {
  display: block;
}
.activity-copy strong {
  color: var(--text-strong);
  font-size: 1rem;
}
.activity-copy span,
.activity-row time {
  color: var(--text-muted);
  font-size: 0.875rem;
}
.empty-inline {
  color: var(--text-muted);
  padding: 2.5rem 1.25rem;
}
@media (max-width: 1080px) {
  .metrics-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .metrics-strip :deep(.stat-card:nth-child(2)) {
    border-right: 0;
  }
  .metrics-strip :deep(.stat-card:nth-child(n + 3)) {
    border-top: 1px solid var(--border);
  }
  .workbench-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 680px) {
  .metrics-strip {
    grid-template-columns: 1fr;
  }
  .metrics-strip :deep(.stat-card:not(:last-child)) {
    border-bottom: 1px solid var(--border);
    border-right: 0;
  }
  .metrics-strip :deep(.stat-card:nth-child(n + 3)) {
    border-top: 0;
  }
  .activity-row {
    align-items: start;
    grid-template-columns: 1.75rem minmax(0, 1fr) auto;
  }
  .activity-row time {
    grid-column: 2 / -1;
  }
}
</style>
