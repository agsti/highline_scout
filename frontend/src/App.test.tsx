import { useEffect, type ReactNode } from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { I18nProvider, useI18n } from "./lib/i18n";

const apiMocks = vi.hoisted(() => ({
  fetchCountries: vi.fn().mockResolvedValue([]),
  fetchRestrictionLayers: vi.fn(),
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
let mapProps: Array<{ country?: string }> = [];

vi.mock("./lib/api", () => ({
  fetchCountries: apiMocks.fetchCountries,
  fetchRestrictionLayers: apiMocks.fetchRestrictionLayers,
}));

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
    onError,
  }: {
    showAnchors?: boolean;
    enabledRestrictions?: string[];
    restrictionLayers?: Array<{ id: string }>;
    restrictionAreaMode?: string;
    country?: string;
    desktopFilters?: ReactNode;
    onMapStatus?: (status: string) => void;
    onError?: (message: string) => void;
  }) => {
    publishMapStatus = onMapStatus;
    publishMapError = onError;
    mapProps.push({ country });
    useEffect(() => {
      onMapStatus?.("3 zones");
    }, [onMapStatus]);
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
  AppShell: ({ chrome, map }: { chrome: ReactNode; map: ReactNode }) => (
    <div>
      <div>{chrome}</div>
      <div>{map}</div>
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
    <button type="button" onClick={() => setLang("en")}>
      set english
    </button>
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

    await screen.findByTestId("restriction-layer-count");
    expect(apiMocks.fetchRestrictionLayers).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("restriction-layer-count")).toHaveTextContent("1");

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
    await user.click(screen.getByRole("combobox", { name: "Restriction areas" }));
    await user.click(screen.getByRole("option", { name: "Informative" }));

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
