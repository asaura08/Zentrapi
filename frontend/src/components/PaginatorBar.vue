<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ page: number; pageSize: number; total: number; disabled?: boolean }>();
const emit = defineEmits<{ change: [page: number] }>();
const pages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)));
</script>

<template>
  <div class="pagination">
    <span>{{
      total
        ? `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)} of ${total}`
        : "0 results"
    }}</span>
    <div>
      <button
        class="button button--secondary button--compact"
        type="button"
        :disabled="disabled || page <= 1"
        @click="emit('change', page - 1)"
      >
        Previous
      </button>
      <span>Page {{ page }} of {{ pages }}</span>
      <button
        class="button button--secondary button--compact"
        type="button"
        :disabled="disabled || page >= pages"
        @click="emit('change', page + 1)"
      >
        Next
      </button>
    </div>
  </div>
</template>

<style scoped>
.pagination > div {
  align-items: center;
  display: flex;
  gap: 0.65rem;
}
@media (max-width: 520px) {
  .pagination {
    align-items: stretch;
    flex-direction: column;
  }
  .pagination > div {
    justify-content: space-between;
  }
}
</style>
