import { ref, watch } from "vue";
import { defineStore } from "pinia";

export type Theme = "dark" | "light";

function savedTheme(): Theme {
  return localStorage.getItem("zentrapi-theme") === "dark" ? "dark" : "light";
}

export const useThemeStore = defineStore("theme", () => {
  const theme = ref<Theme>(savedTheme());

  function apply(): void {
    document.documentElement.dataset.theme = theme.value;
  }

  function toggle(): void {
    theme.value = theme.value === "dark" ? "light" : "dark";
  }

  watch(
    theme,
    (value) => {
      localStorage.setItem("zentrapi-theme", value);
      apply();
    },
    { immediate: true },
  );

  return { theme, toggle };
});
