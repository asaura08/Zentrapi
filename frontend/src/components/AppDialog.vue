<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, useId } from "vue";
import { X } from "lucide-vue-next";

const props = withDefaults(
  defineProps<{
    title: string;
    description?: string;
    dismissible?: boolean;
    size?: "default" | "wide";
  }>(),
  {
    description: undefined,
    dismissible: true,
    size: "default",
  },
);

const emit = defineEmits<{ close: [] }>();
const dialog = ref<HTMLElement | null>(null);
const dialogId = useId();
const titleId = `${dialogId}-title`;
const descriptionId = `${dialogId}-description`;
let previouslyFocused: HTMLElement | null = null;
let previousBodyOverflow = "";

const focusableSelector = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(",");

function focusableElements(): HTMLElement[] {
  if (!dialog.value) return [];
  return Array.from(dialog.value.querySelectorAll<HTMLElement>(focusableSelector)).filter(
    (element) => !element.hidden && element.getAttribute("aria-hidden") !== "true",
  );
}

function focusInitialElement(): void {
  const requested = dialog.value?.querySelector<HTMLElement>("[data-autofocus]");
  const target = requested || focusableElements()[0] || dialog.value;
  target?.focus({ preventScroll: true });
}

function requestClose(): void {
  if (props.dismissible) emit("close");
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === "Escape") {
    if (props.dismissible) {
      event.preventDefault();
      requestClose();
    }
    return;
  }
  if (event.key !== "Tab") return;

  const elements = focusableElements();
  if (!elements.length) {
    event.preventDefault();
    dialog.value?.focus();
    return;
  }

  const first = elements[0]!;
  const last = elements[elements.length - 1]!;
  if (
    event.shiftKey &&
    (document.activeElement === first || document.activeElement === dialog.value)
  ) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

function containFocus(event: FocusEvent): void {
  if (dialog.value && event.target instanceof Node && !dialog.value.contains(event.target)) {
    focusInitialElement();
  }
}

onMounted(async () => {
  previouslyFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  previousBodyOverflow = document.body.style.overflow;
  document.body.style.overflow = "hidden";
  document.addEventListener("focusin", containFocus);
  await nextTick();
  focusInitialElement();
});

onBeforeUnmount(() => {
  document.removeEventListener("focusin", containFocus);
  document.body.style.overflow = previousBodyOverflow;
  if (previouslyFocused?.isConnected) previouslyFocused.focus({ preventScroll: true });
});
</script>

<template>
  <Teleport to="body">
    <div class="dialog-backdrop" role="presentation" @mousedown.self="requestClose">
      <section
        ref="dialog"
        class="dialog"
        :class="{ 'dialog--wide': size === 'wide' }"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="titleId"
        :aria-describedby="description ? descriptionId : undefined"
        tabindex="-1"
        @keydown="handleKeydown"
      >
        <header class="dialog__header">
          <div>
            <h2 :id="titleId">{{ title }}</h2>
            <p v-if="description" :id="descriptionId">{{ description }}</p>
          </div>
          <button
            v-if="dismissible"
            class="icon-button"
            type="button"
            aria-label="Close dialog"
            @click="requestClose"
          >
            <X :size="18" aria-hidden="true" />
          </button>
        </header>
        <slot />
      </section>
    </div>
  </Teleport>
</template>
