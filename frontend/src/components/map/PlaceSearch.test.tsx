import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { I18nProvider } from "@/lib/i18n";
import { PlaceSearch } from "./PlaceSearch";

const { capture } = vi.hoisted(() => ({ capture: vi.fn() }));
vi.mock("@/lib/analytics", () => ({ capture }));

afterEach(() => {
  cleanup();
  capture.mockClear();
  vi.unstubAllGlobals();
});

it("biases autocomplete toward the map and passes the selected point in Leaflet order", async () => {
  const request = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      results: [{ formatted: "Montserrat, Catalunya", result_type: "city", lat: 41.59, lon: 1.83 }],
    }),
  });
  vi.stubGlobal("fetch", request);
  const onSelect = vi.fn();
  const user = userEvent.setup();
  render(
    <I18nProvider>
      <PlaceSearch apiKey="test" getCenter={() => ({ lat: 41, lng: 2 })} onSelect={onSelect} />
    </I18nProvider>,
  );

  await user.type(screen.getByRole("searchbox"), "Montserrat");
  const result = await screen.findByRole("button", { name: "Montserrat, Catalunya" });
  expect(request).toHaveBeenCalledTimes(2);
  const [featureUrl, url] = request.mock.calls.map(([value]) => new URL(value));
  expect(featureUrl.searchParams.get("type")).toBe("amenity");
  expect(url.searchParams.get("text")).toBe("Montserrat");
  expect(url.searchParams.get("bias")).toBe("proximity:2,41");
  expect(capture).not.toHaveBeenCalled();
  await user.click(result);
  expect(onSelect).toHaveBeenCalledWith([41.59, 1.83]);
  expect(capture.mock.calls).toEqual([["place_search_completed", {
    outcome: "selected",
    result_count: 1,
    result_position: 1,
    result_kind: "locality",
  }]]);
  expect(screen.queryByRole("button", { name: "Montserrat, Catalunya" })).toBeNull();
  await waitFor(() => expect(screen.getByRole("searchbox")).toHaveValue("Montserrat, Catalunya"));
});

it.each([
  { ok: true, outcome: "no_results" },
  { ok: false, outcome: "error" },
])("reports $outcome once when leaving search", async ({ ok, outcome }) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
    ok,
    json: async () => ({ results: [] }),
  }));
  const user = userEvent.setup();
  render(
    <I18nProvider>
      <PlaceSearch apiKey="test" getCenter={() => undefined} onSelect={vi.fn()} />
      <button type="button">Outside search</button>
    </I18nProvider>,
  );
  await user.type(screen.getByRole("searchbox"), "Some peak");
  await waitFor(() => {
    expect(screen.getByRole("status")).toHaveTextContent(
      ok ? "No places found." : "Search is unavailable.",
    );
  });
  expect(capture).not.toHaveBeenCalled();
  await user.keyboard("{Escape}");
  await user.click(screen.getByRole("button", { name: "Outside search" }));
  expect(capture.mock.calls).toEqual([["place_search_completed", {
    outcome,
    result_count: 0,
  }]]);
});

it.each([
  {
    query: "Pedraforca",
    feature: {
      name: "Pollegó Superior",
      formatted: "Pollegó Superior, Saldes",
      category: "natural.mountain.peak",
      lat: 42.24,
      lon: 1.7,
    },
  },
  {
    query: "Riu Ter",
    feature: {
      name: "Riu Ter",
      formatted: "Riu Ter, Catalunya",
      rank: { match_type: "full_match" },
      lat: 41.99,
      lon: 2.56,
    },
  },
])("puts the feature first for $query and filters out addresses", async ({ query, feature }) => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => ({
    ok: true,
    json: async () => ({
      results: new URL(url).pathname.endsWith("/search")
        ? [{ ...feature, result_type: "amenity" }]
        : [
          { formatted: `Carrer de ${query}`, result_type: "street", lat: 41.7, lon: 2 },
          { formatted: `${query} bus stop`, result_type: "amenity", category: "public_transport.bus", lat: 41.4, lon: 2.2 },
          { formatted: "Saldes", result_type: "city", lat: 42.23, lon: 1.73 },
        ],
    }),
  })));
  const onSelect = vi.fn();
  const user = userEvent.setup();
  render(
    <I18nProvider>
      <PlaceSearch apiKey="test" getCenter={() => undefined} onSelect={onSelect} />
    </I18nProvider>,
  );
  await user.type(screen.getByRole("searchbox"), query);
  await screen.findByRole("button", { name: feature.formatted });
  expect(within(screen.getByRole("list")).getAllByRole("button").map((button) => button.textContent)).toEqual([
    feature.formatted,
    "Saldes",
  ]);
  await user.keyboard("{Enter}");
  expect(onSelect).toHaveBeenCalledWith([feature.lat, feature.lon]);
});

it.each(["Barcelona", "Girona"])("selects the city over a namesake province for %s", async (name) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      results: [
        { formatted: `${name} province`, name, country_code: "es", result_type: "amenity", category: "administrative", lat: 41.7, lon: 2 },
        { formatted: `Can ${name}`, name: `Can ${name}`, result_type: "city", lat: 41.2, lon: 2 },
        { formatted: `${name}, Catalunya`, name, country_code: "es", result_type: "city", lat: 41.4, lon: 2.2 },
        { formatted: `${name}, Espanya`, name, country_code: "es", result_type: "city", lat: 41.4, lon: 2.2 },
      ],
    }),
  }));
  const onSelect = vi.fn();
  const user = userEvent.setup();
  render(
    <I18nProvider>
      <PlaceSearch apiKey="test" getCenter={() => undefined} onSelect={onSelect} />
    </I18nProvider>,
  );

  await user.type(screen.getByRole("searchbox"), name);
  const results = await screen.findAllByRole("button", { name: new RegExp(name) });
  expect(results.map((result) => result.textContent)).toEqual([
    `${name}, Catalunya`,
    `Can ${name}`,
  ]);
  await user.keyboard("{Enter}");
  expect(onSelect).toHaveBeenCalledWith([41.4, 2.2]);
});
