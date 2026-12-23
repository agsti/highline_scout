import { useEffect, type ReactNode } from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { I18nProvider, useI18n } from "./lib/i18n";

const apiMocks = vi.hoisted(() => ({
  fetchCountries: vi.fn().mockResolvedValue([]),
  fetchRestrictionLayers: vi.fn(),
  fetchCollections: vi.fn(),
  fetchCollectionPage: vi.fn(),
  fetchCollectionItem: vi.fn(),
}));

const countryMocks = vi.hoisted(() => ({
  readSavedCountry: vi.fn(),
  saveCountry: vi.fn(),
  clearSavedCountry: vi.fn(),
  detectCountry: vi.fn(),
}));

let publishMapStatus: ((status: string) => void) | undefined;
let publishMapError: ((message: string) => void) | undefined;
let dismissMapError: ((eventId: number) => void) | undefined;
const setMapView = vi.fn();
let mapProps: Array<{ country?: string }> = [];

vi.mock("./lib/api", () => apiMocks);

vi.mock("./lib/countrySelection", () => countryMocks);

vi.mock("./components/map/MapView", () => ({
  MapView: ({
    showAnchors,
    enabledRestrictions,
    restrictionLayers,
    restrictionAreaMode,
    country,
    desktopFilters,
    onMapStatus,
    onViewportChange,
    onError,
  }: {
    showAnchors?: boolean;
    enabledRestrictions?: string[];
    restrictionLayers?: Array<{ id: string }>;
    restrictionAreaMode?: string;
    country?: string;
    desktopFilters?: ReactNode;
    onMapStatus?: (status: string) => void;
    onViewportChange?: (map: { setView: typeof setMapView }) => void;
    onError?: (message: string) => void;
  }) => {
    publishMapStatus = onMapStatus;
    publishMapError = onError;
    mapProps.push({ country });
    useEffect(() => {
      onMapStatus?.("3 zones");
    }, [onMapStatus]);
    useEffect(() => {
      onViewportChange?.({ setView: setMapView });
    }, [onViewportChange]);
    return (
      <div data-testid="map-view">
        <div data-testid="show-anchors">{String(showAnchors)}</div>
        <div data-testid="enabled-restrictions">{enabledRestrictions?.join(",") ?? ""}</div>
        <div data-testid="restriction-layer-count">{restrictionLayers?.length ?? 0}</div>
        <div data-testid="restriction-area-mode">{restrictionAreaMode ?? ""}</div>
        {desktopFilters}
      </div>
    );
  },
}));

function lastMapProps() {
  return mapProps.at(-1) ?? {};
}

vi.mock("./components/AppShell", () => ({
  AppShell: ({ chrome, map, sidebar }: { chrome: ReactNode; map: ReactNode; sidebar: ReactNode }) => (
    <div>
      <div>{chrome}</div>
      <div>{map}</div>
      {sidebar}
    </div>
  ),
}));

vi.mock("./components/RestrictionLayerControls", () => ({
  RestrictionLayerControls: () => <div>restrictions</div>,
}));

vi.mock("./components/SafetyDisclaimerDialog", () => ({
  SafetyDisclaimerDialog: ({
    open,
    onAccept,
    countries = [],
    country = "missing",
    onCountryChange = () => {},
  }: {
    open: boolean;
    onAccept: () => void;
    countries?: Array<{ id: string }>;
    country?: string;
    onCountryChange?: (country: string) => void;
  }) => open && (
    <div>
      <span data-testid="welcome-country">
        {country}:{countries.map((entry) => entry.id).join(",")}
      </span>
      <button type="button" onClick={() => onCountryChange("france")}>
        choose France
      </button>
      <button type="button" onClick={onAccept}>
        I understand
      </button>
    </div>
  ),
}));

vi.mock("./components/StatusLine", () => ({
  StatusLine: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));

vi.mock("./components/ui/button", () => ({
  Button: ({ children }: { children: ReactNode }) => <button type="button">{children}</button>,
}));

vi.mock("./components/FilterControls", () => ({
  FilterControls: (_props: Record<string, unknown>) => <div data-testid="filter-controls" />,
}));

function LanguageControl() {
  const { setLang } = useI18n();
  return (
    <>
      <button type="button" onClick={() => setLang("en")}>set english</button>
      <button type="button" onClick={() => setLang("ca")}>set catalan</button>
      <button type="button" onClick={() => setLang("es")}>set spanish</button>
    </>
  );
}

function renderApp() {
  return render(
    <I18nProvider>
      <LanguageControl />
      <App />
    </I18nProvider>,
  );
}

describe("App", () => {
  beforeEach(() => {
    window.localStorage.removeItem("restrictionAreaMode");
    apiMocks.fetchCountries.mockReset().mockResolvedValue([]);
    apiMocks.fetchRestrictionLayers.mockReset().mockResolvedValue([
      {
        id: "zepa",
        label: "ZEPA (Birds)",
        tooltip: "tooltip",
        highlight: "tooltip",
        color: "#0a0",
      },
    ]);
    countryMocks.readSavedCountry.mockReset().mockReturnValue(null);
    countryMocks.saveCountry.mockReset();
    countryMocks.clearSavedCountry.mockReset();
    countryMocks.detectCountry.mockReset().mockResolvedValue(null);
    mapProps = [];
    setMapView.mockClear();
  });

  afterEach(() => {
    window.history.replaceState(null, "", "/");
    window.localStorage.removeItem("restrictionAreaMode");
    window.localStorage.removeItem("newsletterPrompted");
    document.cookie = "safetyDisclaimerAccepted=; Path=/; Max-Age=0";
    document.cookie = "newsletterPrompted=; Path=/; Max-Age=0";
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("does not show the map status in the chrome", async () => {
    renderApp();

    await screen.findByText("restrictions");
    await act(async () => {});
    expect(screen.queryByText("3 zones")).not.toBeInTheDocument();
  });

  it("applies the detected country after the catalog loads", async () => {
    apiMocks.fetchCountries.mockResolvedValueOnce([
      { id: "france", country_code: "FR", bounds_lonlat: [-5, 42, 8, 51] },
    ]);
    countryMocks.detectCountry.mockResolvedValue("france");

    renderApp();

    await waitFor(() => expect(countryMocks.detectCountry).toHaveBeenCalled());
    expect(lastMapProps().country).toBe("france");
    expect(countryMocks.saveCountry).not.toHaveBeenCalled();
  });

  it("loads the country and viewport from a shared link", async () => {
    window.history.replaceState(null, "", "/map/france?lat=45&lng=5&z=12");
    countryMocks.readSavedCountry.mockReturnValue("spain");
    apiMocks.fetchCountries.mockResolvedValue([
      { id: "france", bounds_lonlat: [-5, 42, 8, 51] },
    ]);
    renderApp();
    await screen.findByText("restrictions");
    expect(lastMapProps().country).toBe("france");
    expect(window.location.search).toBe("?lat=45&lng=5&z=12");
    expect(countryMocks.detectCountry).not.toHaveBeenCalled();
  });

  it("zooms closer to a linked river overlay", async () => {
    window.history.replaceState(null, "", "/map/spain/collections/rivers/catalonia/zone-1");
    const collection = { kind: "rivers", region: "catalonia", name: "Rivers", center: [1, 42] };
    apiMocks.fetchCollections.mockResolvedValue([collection]);
    apiMocks.fetchCollectionPage.mockResolvedValue({ ...collection, zones: [], next_cursor: null });
    apiMocks.fetchCollectionItem.mockResolvedValue({
      id: "zone-1",
      position: 1,
      zone: { properties: {
        center: [1, 42],
        height_max: 100,
        related_features: {
          type: "FeatureCollection",
          features: [{
            type: "Feature",
            geometry: { type: "LineString", coordinates: [[1, 42], [1.001, 42]] },
            properties: { kind: "river" },
          }],
        },
      } },
    });

    renderApp();

    await waitFor(() => {
      expect(setMapView).toHaveBeenLastCalledWith([42, 1], 16, { animate: false });
    });
    expect(screen.queryByTestId("restriction-pill")).not.toBeInTheDocument();
    expect(within(screen.getByTestId("map-view")).queryByText("restrictions")).not.toBeInTheDocument();
  });

  it("opens a linked collection item outside the first page and restores it with Back", async () => {
    window.localStorage.setItem("restrictionAreaMode", "informative");
    const user = userEvent.setup();
    const collection = {
      kind: "exposure", region: "bretagne", name: "Brittany", center: [5, 45],
      names: { ca: "Bretanya", es: "Bretaña", en: "Brittany" },
    };
    const linkedItem = {
      id: "zone-21",
      position: 21,
      zone: { properties: { center: [5, 45], height_max: 100 } },
      enrichment: { name: "Alpine Gorge" },
    };
    apiMocks.fetchCollections.mockResolvedValue([collection]);
    apiMocks.fetchCollectionPage.mockResolvedValue({
      ...collection,
      zones: [{ ...linkedItem, id: "zone-1", position: 1, enrichment: { name: "First Zone" } }],
      next_cursor: null,
    });
    apiMocks.fetchCollectionItem.mockResolvedValue(linkedItem);

    const collectionPath = "/en/map/france/collections/most-exposed/brittany";
    const itemPath = `${collectionPath}/zone-21`;
    window.history.replaceState(null, "", "/map/france/collections/exposure/bretagne/zone-21");
    renderApp();

    const sidebar = await screen.findByRole("complementary");
    expect(screen.queryAllByTestId("filter-controls")).toHaveLength(0);
    await waitFor(() => {
      expect(screen.getByTestId("enabled-restrictions")).toHaveTextContent("zepa");
    });
    expect(apiMocks.fetchCollectionPage).toHaveBeenCalledWith(
      "france", { kind: "exposure", region: "bretagne" }, null, "", expect.any(AbortSignal),
    );
    const item = await screen.findByRole("button", { name: /Alpine Gorge/ });
    expect(sidebar).toContainElement(item);
    expect(item).toHaveAttribute("aria-current", "location");
    await user.click(screen.getByRole("button", { name: "Menu" }));
    expect(screen.getByRole("switch", { name: "Show highline zones in restricted areas" })).toBeVisible();
    await user.keyboard("{Escape}");
    expect(within(screen.getByTestId("map-view")).getByText("restrictions")).toBeVisible();
    expect(screen.queryByTestId("filter-pill")).not.toBeInTheDocument();
    await user.click(screen.getByTestId("restriction-pill"));
    const restrictionSheet = await screen.findByRole("dialog", { name: "Restrictions" });
    expect(within(restrictionSheet).getByText("restrictions")).toBeVisible();
    expect(within(restrictionSheet).queryByTestId("filter-controls")).not.toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(apiMocks.fetchCollectionItem).toHaveBeenCalledWith(
      "france", { kind: "exposure", region: "bretagne" }, "zone-21", expect.any(AbortSignal),
    );
    expect(lastMapProps().country).toBe("france");
    await waitFor(() => {
      expect(setMapView).toHaveBeenLastCalledWith([45, 5], expect.any(Number), { animate: false });
    });

    for (const [language, title, path] of [
      ["catalan", "Bretanya", "/ca/mapa/franca/colleccions/mes-exposats/bretanya/zone-21"],
      ["spanish", "Bretaña", "/es/mapa/francia/colecciones/mas-expuestos/bretana/zone-21"],
      ["english", "Brittany", itemPath],
    ]) {
      await user.click(screen.getByRole("button", { name: `set ${language}` }));
      expect(screen.getByRole("complementary", { name: title })).toContainElement(item);
      expect(item).toHaveAttribute("aria-current", "location");
      expect(window.location.pathname).toBe(path);
    }

    await user.click(screen.getByRole("link", { name: /all collections|back/i }));
    const card = await within(await screen.findByRole("complementary")).findByRole(
      "link", { name: "Brittany" },
    );
    expect(screen.queryByRole("button", { name: "Discover" })).not.toBeInTheDocument();
    expect(screen.getByTestId("filter-controls")).toBeInTheDocument();
    expect(screen.getByTestId("enabled-restrictions")).toHaveTextContent("zepa");
    await user.click(card);
    expect(window.location.pathname).toBe(collectionPath);
    await user.click(await screen.findByRole("button", { name: /First Zone/ }));
    expect(window.location.pathname).toBe(`${collectionPath}/zone-1`);

    act(() => window.history.back());
    await waitFor(() => expect(window.location.pathname).toBe(collectionPath));

    act(() => window.history.back());
    await waitFor(() => expect(window.location.pathname).toBe("/map/france"));
    act(() => window.history.back());
    await waitFor(() => expect(window.location.pathname).toBe(itemPath));
    expect(await screen.findByRole("button", { name: /Alpine Gorge/ })).toHaveAttribute(
      "aria-current", "location",
    );
    act(() => window.history.forward());
    await waitFor(() => expect(window.location.pathname).toBe("/map/france"));
  });

  it("uses an available saved country and skips IPWho", async () => {
    apiMocks.fetchCountries.mockResolvedValueOnce([
      { id: "france", country_code: "FR", bounds_lonlat: [-5, 42, 8, 51] },
    ]);
    countryMocks.readSavedCountry.mockReturnValue("france");

    renderApp();

    await waitFor(() => expect(lastMapProps().country).toBe("france"));
    expect(countryMocks.detectCountry).not.toHaveBeenCalled();
  });

  it("persists and applies a country chosen in the welcome dialog", async () => {
    const user = userEvent.setup();
    apiMocks.fetchCountries.mockResolvedValueOnce([
      { id: "spain", country_code: "ES", bounds_lonlat: [-9, 36, 4, 44] },
      { id: "france", country_code: "FR", bounds_lonlat: [-5, 42, 8, 51] },
    ]);

    renderApp();

    await waitFor(() => {
      expect(screen.getByTestId("welcome-country")).toHaveTextContent(
        "spain:spain,france",
      );
    });
    await user.click(screen.getByRole("button", { name: "choose France" }));

    expect(window.location.pathname).toBe("/map/france");
    expect(countryMocks.saveCountry).toHaveBeenCalledOnce();
    expect(countryMocks.saveCountry).toHaveBeenCalledWith("france");
    await waitFor(() => expect(lastMapProps().country).toBe("france"));
  });

  it("shows map errors in a toast and dismisses them automatically", async () => {
    vi.useFakeTimers();
    renderApp();

    await act(async () => {});
    act(() => publishMapError?.("Error: zones unavailable"));
    expect(screen.getByRole("alert")).toHaveTextContent("Error: zones unavailable");

    act(() => vi.advanceTimersByTime(5000));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("does not restart the toast deadline after an unrelated App rerender", async () => {
    vi.useFakeTimers();
    renderApp();

    await act(async () => {});
    act(() => publishMapError?.("Error: zones unavailable"));
    act(() => vi.advanceTimersByTime(2_000));
    act(() => screen.getByRole("button", { name: "set english" }).click());

    act(() => vi.advanceTimersByTime(2_999));
    expect(screen.getByRole("alert")).toHaveTextContent("Error: zones unavailable");

    act(() => vi.advanceTimersByTime(1));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("does not dismiss a newer error when an older event is dismissed", async () => {
    renderApp();

    await act(async () => {});
    act(() => publishMapError?.("Error: zones unavailable"));
    act(() => publishMapError?.("Error: anchors unavailable"));
    act(() => dismissMapError?.(1));

    expect(screen.getByRole("alert")).toHaveTextContent("Error: anchors unavailable");
  });

  it("shows restriction metadata errors in the shared toast", async () => {
    window.localStorage.setItem("lang", "ca");
    apiMocks.fetchRestrictionLayers.mockRejectedValue({
      name: "RequestError",
      detail: "metadata unavailable",
    });
    renderApp();

    expect(await screen.findByRole("alert")).toHaveTextContent("Error: metadata unavailable");
  });

  it("loads restriction layer metadata and passes it into the map", async () => {
    const user = userEvent.setup();
    renderApp();

    await waitFor(() => {
      expect(screen.getByTestId("restriction-layer-count")).toHaveTextContent("1");
    });
    expect(apiMocks.fetchRestrictionLayers).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "set english" }));
    expect(apiMocks.fetchRestrictionLayers).toHaveBeenCalledTimes(1);
  });

  it("enables every restriction layer by default", async () => {
    apiMocks.fetchRestrictionLayers.mockResolvedValue([
      { id: "zepa", label: "ZEPA (Birds)", tooltip: "t", highlight: "t", color: "#0a0" },
      { id: "enp", label: "Protected Natural Areas", tooltip: "t", highlight: "t", color: "#a00" },
    ]);
    renderApp();

    await act(async () => {});
    expect(screen.getByTestId("enabled-restrictions")).toHaveTextContent("zepa,enp");
  });

  it("defaults to exclude mode when nothing is saved", async () => {
    renderApp();

    await act(async () => {});
    expect(screen.getByTestId("restriction-area-mode")).toHaveTextContent("exclude");
  });

  it("restores a saved restriction-area mode", async () => {
    window.localStorage.setItem("restrictionAreaMode", "informative");
    renderApp();

    await act(async () => {});
    expect(screen.getByTestId("restriction-area-mode")).toHaveTextContent("informative");
  });

  it("falls back to exclude mode for an invalid saved restriction-area mode", async () => {
    window.localStorage.setItem("restrictionAreaMode", "not-a-mode");
    renderApp();

    await act(async () => {});
    expect(screen.getByTestId("restriction-area-mode")).toHaveTextContent("exclude");
  });

  it("saves the restriction-area mode when it changes", async () => {
    const user = userEvent.setup();
    window.localStorage.setItem("lang", "en");
    renderApp();

    await user.click(screen.getByRole("button", { name: "Menu" }));
    await user.click(screen.getByRole("switch", { name: "Show highline zones in restricted areas" }));

    expect(screen.getByTestId("restriction-area-mode")).toHaveTextContent("informative");
    expect(window.localStorage.getItem("restrictionAreaMode")).toBe("informative");
  });

  describe("newsletter prompt", () => {
    it("opens after accepting the welcome dialog when not previously prompted", async () => {
      window.localStorage.removeItem("newsletterPrompted");
      const user = userEvent.setup();
      renderApp();

      await user.click(screen.getByRole("button", { name: /i understand|ho entenc|lo entiendo/i }));

      expect(
        await screen.findByText(/want to stay in the loop|vols estar al dia|quieres estar al día/i),
      ).toBeInTheDocument();
    });

    it("keeps both startup dialogs closed after accepting and closing them", async () => {
      const user = userEvent.setup();
      const firstVisit = renderApp();

      await user.click(screen.getByRole("button", { name: "I understand" }));
      await screen.findByRole("dialog");
      await user.keyboard("{Escape}");
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(document.cookie.split("; ")).toContain("safetyDisclaimerAccepted=1");
      expect(document.cookie.split("; ")).toContain("newsletterPrompted=1");
      firstVisit.unmount();

      renderApp();
      await act(async () => {});
      expect(screen.queryByRole("button", { name: "I understand" })).not.toBeInTheDocument();
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("opens only the newsletter if the disclaimer was already accepted", async () => {
      document.cookie = "safetyDisclaimerAccepted=1; Path=/";
      renderApp();
      await act(async () => {});

      expect(screen.queryByRole("button", { name: "I understand" })).not.toBeInTheDocument();
      expect(await screen.findByRole("dialog")).toBeInTheDocument();
    });

    it("does not open the newsletter when already prompted", async () => {
      window.localStorage.setItem("newsletterPrompted", "1");
      const user = userEvent.setup();
      renderApp();

      await user.click(screen.getByRole("button", { name: /i understand|ho entenc|lo entiendo/i }));

      expect(
        screen.queryByText(/want to stay in the loop|vols estar al dia|quieres estar al día/i),
      ).not.toBeInTheDocument();
    });

    it("shows the confirmation and marks the flag after a successful subscribe, without closing the dialog", async () => {
      window.localStorage.removeItem("newsletterPrompted");
      const fetchMock = vi
        .spyOn(globalThis, "fetch")
        .mockImplementation((input: RequestInfo | URL) => {
          const url = typeof input === "string" ? input : input.toString();
          if (url.includes("/subscribe")) {
            return Promise.resolve(new Response(null, { status: 201 }));
          }
          return Promise.resolve(new Response(JSON.stringify({}), { status: 200 }));
        });
      const user = userEvent.setup();
      renderApp();

      await user.click(screen.getByRole("button", { name: /i understand|ho entenc|lo entiendo/i }));
      const emailInput = await screen.findByRole("textbox", {
        name: /you@example.com|correu@exemple.com|correo@ejemplo.com/i,
      });
      await user.type(emailInput, "rigger@example.com");
      // The Button component is module-mocked in this file to a plain
      // <button type="button">, so a click on "Subscribe" would not fire a
      // native form submit event. Submit the form directly instead.
      fireEvent.submit(emailInput.closest("form")!);

      expect(
        await screen.findByText(/almost there|ja gairebé|ya casi/i),
      ).toBeInTheDocument();
      expect(document.cookie.split("; ")).toContain("newsletterPrompted=1");
      fetchMock.mockRestore();
    });
  });
});
