import { afterEach, describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import AppDialog from "@/components/AppDialog.vue";

describe("AppDialog", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    document.body.style.overflow = "";
  });

  it("labels the modal, focuses requested content, closes with Escape and restores focus", async () => {
    const opener = document.createElement("button");
    opener.textContent = "Open";
    document.body.append(opener);
    opener.focus();

    const wrapper = mount(AppDialog, {
      attachTo: document.body,
      props: { title: "Create product", description: "Product details" },
      slots: { default: '<input data-autofocus aria-label="Product name"><button>Save</button>' },
    });
    await wrapper.vm.$nextTick();

    const modal = document.body.querySelector<HTMLElement>("[role='dialog']");
    const title = document.body.querySelector<HTMLElement>(".dialog__header h2");
    const description = document.body.querySelector<HTMLElement>(".dialog__header p");
    const initial = document.body.querySelector<HTMLElement>("[data-autofocus]");
    expect(modal?.getAttribute("aria-labelledby")).toBe(title?.id);
    expect(modal?.getAttribute("aria-describedby")).toBe(description?.id);
    expect(document.activeElement).toBe(initial);

    modal?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(wrapper.emitted("close")).toHaveLength(1);
    wrapper.unmount();
    expect(document.activeElement).toBe(opener);
  });

  it("wraps keyboard focus within a non-dismissible dialog", async () => {
    const wrapper = mount(AppDialog, {
      attachTo: document.body,
      props: { title: "Store credential", dismissible: false },
      slots: { default: "<button data-autofocus>Copy</button><button>Stored</button>" },
    });
    await wrapper.vm.$nextTick();
    const modal = document.body.querySelector<HTMLElement>("[role='dialog']");
    const buttons = Array.from(document.body.querySelectorAll<HTMLButtonElement>(".dialog button"));
    const first = buttons[0]!;
    const last = buttons[buttons.length - 1]!;
    last.focus();
    modal?.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab", bubbles: true }));
    expect(document.activeElement).toBe(first);

    modal?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(wrapper.emitted("close")).toBeUndefined();
    wrapper.unmount();
  });
});
