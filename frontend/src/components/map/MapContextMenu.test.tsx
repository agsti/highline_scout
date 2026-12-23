import { fireEvent, render, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useI18n } from "@/lib/i18n";
import {
  copyViewportLink,
  MapContextMenu,
  type ContextMenuPoint,
} from "./MapContextMenu";

const POINT: ContextMenuPoint = {
  lat: 41.5,
  lng: 1.9,
  zoom: 13,
  x: 120,
  y: 80,
};

const t: ReturnType<typeof useI18n>["t"] = (key) => key;
const originalLocation = window.location;
const originalClipboard = Object.getOwnPropertyDescriptor(navigator, "clipboard");

afterEach(() => {
  vi.restoreAllMocks();
  Object.defineProperty(window, "location", {
    configurable: true,
    value: originalLocation,
  });
  if (originalClipboard) {
    Object.defineProperty(navigator, "clipboard", originalClipboard);
  } else {
    Reflect.deleteProperty(navigator, "clipboard");
  }
});

describe("MapContextMenu", () => {
  it.each(["desktop", "mobile"])("reports the selected point from the %s menu", async (layout) => {
    const request = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    const onDismiss = vi.fn();
    const view = render(<MapContextMenu point={POINT} t={t} onDismiss={onDismiss} />);
    const menu = within(view.getByTestId(`${layout}-context-menu`));

    await userEvent.setup().click(menu.getByRole("button", { name: "rigHere" }));

    expect(await menu.findByRole("button", { name: "rigSaved" })).toBeDisabled();
    expect(request).toHaveBeenCalledOnce();
    expect(request).toHaveBeenCalledWith("/rig-reports", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ latitude: 41.5, longitude: 1.9 }),
    });

    view.rerender(<MapContextMenu point={{ ...POINT, lat: 42 }} t={t} onDismiss={onDismiss} />);
    expect(menu.getByRole("button", { name: "rigHere" })).toBeEnabled();
  });

  it("dismisses an open menu when Escape is pressed", async () => {
    const onDismiss = vi.fn();
    render(<MapContextMenu point={POINT} t={t} onDismiss={onDismiss} />);

    await userEvent.setup().keyboard("{Escape}");

    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("dismisses an open menu when a pointer lands outside it", () => {
    const onDismiss = vi.fn();
    render(<MapContextMenu point={POINT} t={t} onDismiss={onDismiss} />);

    fireEvent.pointerDown(document.body);

    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("uses clipboard text for the viewport URL and falls back to prompt", async () => {
    Object.defineProperty(window, "location", {
      configurable: true,
      value: new URL("https://example.com/map/france/collections/exposure/alps/zone-21"),
    });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });

    await copyViewportLink(41.5, 1.9, 13, t);

    expect(writeText).toHaveBeenCalledWith(
      "https://example.com/map/france?lat=41.50000&lng=1.90000&z=13",
    );

    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: undefined,
    });
    const prompt = vi.spyOn(window, "prompt").mockReturnValue(null);

    await copyViewportLink(41.5, 1.9, 13, t);

    expect(prompt).toHaveBeenCalledWith(
      "copyLink",
      "https://example.com/map/france?lat=41.50000&lng=1.90000&z=13",
    );
  });

  it("copies a hyphenated country map URL from a collection page", async () => {
    Object.defineProperty(window, "location", {
      configurable: true,
      value: new URL(
        "https://example.com/en/map/united-kingdom/collections/most-exposed/england/zone-1",
      ),
    });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });

    await copyViewportLink(51.5, -0.1, 8, t);

    expect(writeText).toHaveBeenCalledWith(
      "https://example.com/map/united-kingdom?lat=51.50000&lng=-0.10000&z=8",
    );
  });
});
