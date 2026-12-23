import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { fetchCollectionPage, fetchCollections } from "@/lib/api";
import type { CollectionPath } from "@/lib/mapPath";
import { I18nProvider } from "@/lib/i18n";
import type { CollectionItem, CollectionSummary } from "@/types/highliner";
import { DiscoverControl, DiscoverTrigger } from "./DiscoverControl";

vi.mock("@/lib/api", () => ({ fetchCollections: vi.fn(), fetchCollectionPage: vi.fn() }));

const originalMatchMedia = window.matchMedia;
const originalInnerWidth = window.innerWidth;
const originalInnerHeight = window.innerHeight;

function mockViewport(width: number, height: number) {
  Object.defineProperty(window, "innerWidth", { configurable: true, value: width });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: height });
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    value: (query: string) => ({
      matches: query.includes("max-width: 767px") ? width < 768 : width >= 768,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }),
  });
}

beforeEach(() => vi.clearAllMocks());

afterEach(() => {
  Object.defineProperty(window, "matchMedia", { configurable: true, value: originalMatchMedia });
  Object.defineProperty(window, "innerWidth", { configurable: true, value: originalInnerWidth });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: originalInnerHeight });
});

function swipe(element: Element, fromY: number, toY: number, durationMs = 80) {
  fireEvent.pointerDown(element, {
    pointerId: 1, button: 0, clientY: fromY, timeStamp: 1,
  });
  fireEvent.pointerMove(element, {
    pointerId: 1, clientY: toY, timeStamp: 1 + durationMs / 2,
  });
  fireEvent.pointerUp(element, {
    pointerId: 1, clientY: toY, timeStamp: 1 + durationMs,
  });
}

function DiscoverSidebar({ onSelect, excludedLayers }: {
  onSelect: (item: CollectionItem | undefined) => void;
  excludedLayers?: string[];
}) {
  const [open, setOpen] = useState(false);
  const [path, setPath] = useState<CollectionPath>();
  return (
    <>
      <DiscoverTrigger open={open} onToggle={() => setOpen(!open)} />
      {open && <DiscoverControl country="spain" path={excludedLayers && path ? { ...path, itemId: undefined } : path} onNavigate={setPath} onClose={() => setOpen(false)} onSelect={onSelect} excludedLayers={excludedLayers} />}
    </>
  );
}

it("filters localized collection titles and restores the list when search is cleared", async () => {
  const user = userEvent.setup();
  vi.mocked(fetchCollections).mockResolvedValue([
    {
      kind: "rivers", region: "catalonia", center: [1.5, 42],
      name: "Spots near rivers in Catalonia",
      names: { es: "Spots cerca de ríos en Cataluña" },
    },
    {
      kind: "exposure", region: "aragon", center: [-1, 42],
      name: "The most exposed spots in Aragon",
    },
  ]);
  render(
    <I18nProvider initialLang="es">
      <DiscoverSidebar onSelect={vi.fn()} />
    </I18nProvider>,
  );
  await user.click(screen.getByRole("button", { name: "Descubre" }));
  const search = await screen.findByRole("searchbox", { name: "Buscar colecciones" });
  const otherTitle = "The most exposed spots in Aragon";
  expect(screen.getByRole("link", { name: otherTitle })).toBeVisible();
  expect(screen.getByRole("link", { name: otherTitle })).toHaveAttribute(
    "href",
    "/es/mapa/espana/colecciones/mas-expuestos/aragon",
  );

  await user.type(search, "CATALUNA rios");
  expect(screen.getByRole("link", { name: "Spots cerca de ríos en Cataluña" })).toBeVisible();
  expect(screen.queryByRole("link", { name: otherTitle })).not.toBeInTheDocument();

  await user.type(search, "xyz");
  expect(screen.getByRole("status")).toHaveTextContent("No se han encontrado colecciones.");
  await user.clear(search);
  expect(screen.getByRole("link", { name: otherTitle })).toBeVisible();
});

it("keeps the localized collection and its loaded pages open after selecting a zone", async () => {
  const user = userEvent.setup();
  const onSelect = vi.fn();
  const center = [1.5, 42] as [number, number];
  const collection: CollectionSummary = {
      kind: "rivers",
      region: "catalonia",
      name: "Spots near rivers in Catalonia",
      names: { es: "Spots cerca de ríos en Cataluña" },
      image: {
        image_url: "/mont-rebei.jpg",
        image_source: "https://commons.wikimedia.org/wiki/File:Congost_de_Mont-Rebei.jpg",
        image_creator: "Dandradem1977",
        image_license: "CC BY-SA 4.0",
        image_license_url: "https://creativecommons.org/licenses/by-sa/4.0/",
      },
      center,
  };
  vi.mocked(fetchCollections).mockResolvedValue([collection]);
  const item: CollectionItem = {
    id: "zone-1",
    position: 1,
    zone: {
      type: "Feature",
      geometry: { type: "Polygon", coordinates: [] },
      properties: {
        center, height_min: 80, height_max: 100,
        length_min: 70, length_max: 120, n_anchors: 2, n_pairs: 1,
        restriction_layers: ["enp"],
        river_name: "BARRANCO DE GUADAJANA", river_distance_m: 0, intersects_river: true,
        river_source: "Fuente: MITECO",
        bathing_site_name: "Camarasa",
        bathing_distance_m: 70.5,
        related_features: {
          type: "FeatureCollection",
          features: [{
            type: "Feature",
            geometry: { type: "Point", coordinates: [1.5, 42] },
            properties: { kind: "bathing_site", source: "https://example.com/bathing" },
          }],
        },
      },
    },
    enrichment: {
      name: "Montserrat",
      image_url: "https://upload.wikimedia.org/montserrat.jpg",
      image_source: "https://commons.wikimedia.org/wiki/File:Montserrat.jpg",
    },
  };
  vi.mocked(fetchCollectionPage).mockResolvedValueOnce({
    ...collection,
    zones: [item],
    next_cursor: "next-page",
  }).mockResolvedValueOnce({
    ...collection,
    zones: [{
      ...item,
      id: "zone-2",
      position: 2,
      enrichment: null,
      zone: {
        ...item.zone,
        properties: {
          ...item.zone.properties, restriction_layers: [],
          river_name: null, intersects_river: false, river_distance_m: 80,
          bathing_distance_m: undefined,
          water_occurrence: 92, water_months_2024: 11, surface_water_distance_m: 140,
          water_span_exposure_m: 17, water_anchor_height_difference_m: 2,
          related_features: {
            type: "FeatureCollection",
            features: [{
              type: "Feature",
              geometry: { type: "Point", coordinates: [1.5, 42] },
              properties: { kind: "surface_water", source: "https://example.com/surface-water" },
            }],
          },
        },
      },
    }],
    next_cursor: null,
  });

  const { rerender } = render(
    <I18nProvider initialLang="es">
      <DiscoverSidebar onSelect={onSelect} />
    </I18nProvider>,
  );

  expect(fetchCollections).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Descubre" }));

  expect(fetchCollections).toHaveBeenCalledWith("spain", expect.any(AbortSignal));
  const card = await screen.findByRole("link", { name: "Spots cerca de ríos en Cataluña" });
  const cover = card.querySelector("img");
  expect(cover).toHaveAttribute("src", "/mont-rebei.jpg");
  expect(cover).toHaveAttribute(
    "alt",
    "Foto · Dandradem1977 · https://commons.wikimedia.org/wiki/File:Congost_de_Mont-Rebei.jpg · CC BY-SA 4.0",
  );
  expect(screen.queryByText(/Dandradem1977|CC BY-SA 4.0/)).not.toBeInTheDocument();

  await user.click(card);
  expect(screen.getByRole("heading", { name: "Spots cerca de ríos en Cataluña" })).toBeVisible();
  const firstZone = await screen.findByRole("button", { name: "Montserrat sobre Barranco de Guadajana, Mostrar en el mapa" });
  expect(firstZone).toBeVisible();
  expect(firstZone).toHaveAccessibleDescription(/Coincide con zonas protegidas/);
  expect(firstZone.querySelector("img")).toBeNull();
  expect(screen.queryByRole("link", { name: "Foto" })).not.toBeInTheDocument();
  expect(screen.getByText("Zonas cerca de cursos de agua.")).toBeVisible();
  expect(firstZone).toHaveAccessibleDescription(/Camarasa · 71 m en línea recta/);
  expect(screen.getByRole("link", { name: /Agencia Europea de Medio Ambiente/ })).toHaveAttribute(
    "href", "https://example.com/bathing",
  );
  expect(screen.getByText("Cruza el curso de agua Barranco de Guadajana")).toBeVisible();
  expect(screen.getByText("Fuente: MITECO")).toBeVisible();
  expect(onSelect).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Mostrar más zonas" }));
  const secondZone = await screen.findByRole("button", { name: "Zona, Mostrar en el mapa" });
  expect(fetchCollectionPage).toHaveBeenLastCalledWith("spain", { kind: collection.kind, region: collection.region }, "next-page", "", expect.any(AbortSignal));
  expect(screen.getByRole("button", { name: "Montserrat sobre Barranco de Guadajana, Mostrar en el mapa" })).toBeVisible();
  expect(secondZone).toHaveAccessibleDescription(/A 80 m de un curso de agua sin nombre/);
  expect(secondZone).toHaveAccessibleDescription(/92% de las observaciones · 11 meses en 2024/);
  expect(secondZone).toHaveAccessibleDescription(/17 m de relieve modelizado bajo la línea/);
  expect(screen.getByRole("link", { name: /JRC de la CE y Google/ })).toHaveAttribute(
    "href", "https://example.com/surface-water",
  );
  expect(secondZone.querySelector("img")).toBeNull();
  await user.click(secondZone);

  expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({
    id: "zone-2",
    zone: expect.objectContaining({ geometry: item.zone.geometry }),
  }));
  expect(screen.getByRole("complementary", { name: "Spots cerca de ríos en Cataluña" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Montserrat sobre Barranco de Guadajana, Mostrar en el mapa" })).toBeVisible();
  expect(secondZone).toHaveAttribute("aria-current", "location");
  expect(secondZone).toHaveFocus();

  vi.mocked(fetchCollectionPage).mockResolvedValueOnce({
    ...collection,
    zones: [],
    next_cursor: null,
  });
  rerender(
    <I18nProvider initialLang="es">
      <DiscoverSidebar onSelect={onSelect} excludedLayers={["zec", "enp"]} />
    </I18nProvider>,
  );
  expect(await screen.findByText("No hay zonas fuera de las áreas protegidas seleccionadas.")).toBeVisible();
  expect(onSelect).toHaveBeenLastCalledWith(undefined);
  expect(fetchCollectionPage).toHaveBeenLastCalledWith("spain", { kind: collection.kind, region: collection.region }, null, "enp,zec", expect.any(AbortSignal));
  expect(screen.queryByRole("button", { name: "Montserrat sobre Barranco de Guadajana, Mostrar en el mapa" })).not.toBeInTheDocument();
});

it("numbers filtered exposure zones consecutively across pages", async () => {
  const user = userEvent.setup();
  const collection: CollectionSummary = {
    kind: "exposure", region: "catalonia", name: "Exposure in Catalonia", center: [1.5, 42],
  };
  const zone: CollectionItem["zone"] = {
    type: "Feature",
    geometry: { type: "Polygon", coordinates: [] },
    properties: {
      center: collection.center, height_min: 80, height_max: 100,
      length_min: 70, length_max: 120, n_anchors: 2, n_pairs: 1,
    },
  };
  vi.mocked(fetchCollections).mockResolvedValue([collection]);
  vi.mocked(fetchCollectionPage).mockResolvedValueOnce({
    ...collection,
    zones: [{ id: "zone-4", position: 4, zone, enrichment: null }],
    next_cursor: "next-page",
  }).mockResolvedValueOnce({
    ...collection,
    zones: [{ id: "zone-9", position: 9, zone, enrichment: null }],
    next_cursor: null,
  });

  render(
    <I18nProvider initialLang="es">
      <DiscoverSidebar onSelect={vi.fn()} excludedLayers={["zec"]} />
    </I18nProvider>,
  );
  await user.click(screen.getByRole("button", { name: "Descubre" }));
  await user.click(await screen.findByRole("link", { name: "Exposure in Catalonia" }));
  const firstZone = await screen.findByRole("button", { name: "Zona 1, Mostrar en el mapa" });
  expect(firstZone).toHaveTextContent(/^1Zona 1/);

  await user.click(screen.getByRole("button", { name: "Mostrar más zonas" }));
  const secondZone = await screen.findByRole("button", { name: "Zona 2, Mostrar en el mapa" });
  expect(secondZone).toHaveTextContent(/^2Zona 2/);
  expect(firstZone).toHaveTextContent(/^1Zona 1/);
  expect(fetchCollectionPage).toHaveBeenLastCalledWith(
    "spain", { kind: "exposure", region: "catalonia" }, "next-page", "zec", expect.any(AbortSignal),
  );
});

it("gives the collections panel a tall mobile sheet and a scrollable list", async () => {
  const user = userEvent.setup();
  vi.mocked(fetchCollections).mockResolvedValue([
    { kind: "exposure", region: "catalonia", name: "Exposure in Catalonia", center: [1.5, 42] },
  ]);
  render(
    <I18nProvider initialLang="es">
      <DiscoverSidebar onSelect={vi.fn()} />
    </I18nProvider>,
  );

  await user.click(screen.getByRole("button", { name: "Descubre" }));
  const sidebar = await screen.findByRole("complementary", { name: "Descubre" });
  expect(sidebar).toHaveClass(
    "h-[min(88dvh,calc(100dvh-4.75rem))]",
    "overflow-hidden",
    "rounded-t-2xl",
    "md:h-full",
    "md:rounded-none",
  );
  expect(sidebar).not.toHaveClass("h-[48dvh]");
  const list = sidebar.querySelector("ul");
  expect(list).toHaveClass("min-h-0", "flex-1", "overflow-y-auto", "overscroll-contain");
  expect(list?.parentElement).toHaveClass("h-full", "min-h-0", "overflow-hidden");
});

it("collapses the mobile zones card from the header and restores it from the peek bar", async () => {
  mockViewport(390, 844);
  const user = userEvent.setup();
  const collection: CollectionSummary = {
    kind: "exposure", region: "catalonia", name: "Exposure in Catalonia", center: [1.5, 42],
  };
  vi.mocked(fetchCollections).mockResolvedValue([collection]);
  vi.mocked(fetchCollectionPage).mockResolvedValue({
    ...collection,
    zones: [{
      id: "zone-1",
      position: 1,
      zone: {
        type: "Feature",
        geometry: { type: "Polygon", coordinates: [] },
        properties: {
          center: collection.center, height_min: 80, height_max: 120,
          length_min: 70, length_max: 120, n_anchors: 2, n_pairs: 1,
        },
      },
      enrichment: { name: "Montserrat" },
    }],
    next_cursor: null,
  });

  render(
    <I18nProvider initialLang="es">
      <DiscoverSidebar onSelect={vi.fn()} />
    </I18nProvider>,
  );
  await user.click(screen.getByRole("button", { name: "Descubre" }));
  await user.click(await screen.findByRole("link", { name: "Exposure in Catalonia" }));
  const sidebar = await screen.findByRole("complementary", { name: "Exposure in Catalonia" });
  const zone = await screen.findByRole("button", { name: "Montserrat, Mostrar en el mapa" });
  expect(sidebar).toHaveAttribute("data-peek", "expanded");
  expect(screen.getByRole("button", { name: "Minimizar panel" })).toHaveAttribute("aria-expanded", "true");

  swipe(sidebar.querySelector("header")!, 180, 320);
  expect(sidebar).toHaveAttribute("data-peek", "collapsed");
  expect(sidebar).toHaveClass("h-auto", "min-h-[calc(8.5rem+env(safe-area-inset-bottom))]");
  expect(screen.getByRole("button", { name: "Expandir panel" })).toHaveAttribute("aria-expanded", "false");
  expect(screen.getByText("Zonas ordenadas por exposición máxima. · 1 zona")).toBeVisible();
  expect(sidebar).toHaveClass("grid-cols-[minmax(0,1fr)]", "min-w-0", "overflow-hidden");
  expect(sidebar.querySelector("header")).toHaveClass("min-w-0");
  const title = screen.getByRole("heading", { name: "Exposure in Catalonia" });
  expect(title).not.toHaveClass("truncate");
  expect(title).toHaveClass("break-words");
  const close = screen.getByRole("button", { name: "Cerrar" });
  expect(close).toBeVisible();
  expect(close).toHaveClass("absolute", "right-2");
  expect(zone).toBeInTheDocument();

  swipe(sidebar.querySelector("header")!, 780, 640);
  expect(sidebar).toHaveAttribute("data-peek", "expanded");
  expect(screen.getByText("Zonas ordenadas por exposición máxima.")).toBeVisible();

  swipe(sidebar.querySelector("header")!, 180, 320);
  await user.click(screen.getByRole("button", { name: "Expandir panel" }));
  expect(sidebar).toHaveAttribute("data-peek", "expanded");
});

it("keeps list scrolling independent from collapsing the mobile card", async () => {
  mockViewport(390, 844);
  const user = userEvent.setup();
  vi.mocked(fetchCollections).mockResolvedValue([
    { kind: "exposure", region: "catalonia", name: "Exposure in Catalonia", center: [1.5, 42] },
  ]);
  render(
    <I18nProvider initialLang="es">
      <DiscoverSidebar onSelect={vi.fn()} />
    </I18nProvider>,
  );
  await user.click(screen.getByRole("button", { name: "Descubre" }));
  const sidebar = await screen.findByRole("complementary", { name: "Descubre" });
  const list = await screen.findByRole("list");
  swipe(list, 240, 420);
  expect(sidebar).toHaveAttribute("data-peek", "expanded");
  swipe(sidebar.querySelector("header")!, 180, 320);
  expect(sidebar).toHaveAttribute("data-peek", "collapsed");
  expect(screen.getByText("Explora las colecciones de zonas del país seleccionado. · 1 colección")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Expandir panel" }));
  expect(sidebar).toHaveAttribute("data-peek", "expanded");
});

it("preserves the peek state when selecting a zone and expands for a new collection view", async () => {
  mockViewport(390, 844);
  const user = userEvent.setup();
  const collection: CollectionSummary = {
    kind: "exposure", region: "catalonia", name: "Exposure in Catalonia", center: [1.5, 42],
  };
  vi.mocked(fetchCollections).mockResolvedValue([collection]);
  vi.mocked(fetchCollectionPage).mockResolvedValue({
    ...collection,
    zones: [{
      id: "zone-1",
      position: 1,
      zone: {
        type: "Feature",
        geometry: { type: "Polygon", coordinates: [] },
        properties: {
          center: collection.center, height_min: 80, height_max: 120,
          length_min: 70, length_max: 120, n_anchors: 2, n_pairs: 1,
        },
      },
      enrichment: { name: "Montserrat" },
    }],
    next_cursor: null,
  });
  render(
    <I18nProvider initialLang="es">
      <DiscoverSidebar onSelect={vi.fn()} />
    </I18nProvider>,
  );
  await user.click(screen.getByRole("button", { name: "Descubre" }));
  await user.click(await screen.findByRole("link", { name: "Exposure in Catalonia" }));
  const sidebar = await screen.findByRole("complementary", { name: "Exposure in Catalonia" });
  await screen.findByRole("button", { name: "Montserrat, Mostrar en el mapa" });
  swipe(sidebar.querySelector("header")!, 180, 320);
  expect(sidebar).toHaveAttribute("data-peek", "collapsed");

  await user.click(screen.getByRole("button", { name: "Expandir panel" }));
  await user.click(screen.getByRole("button", { name: "Montserrat, Mostrar en el mapa" }));
  swipe(sidebar.querySelector("header")!, 180, 320);
  expect(sidebar).toHaveAttribute("data-peek", "collapsed");
  expect(screen.getByText("Montserrat · Hasta 120 m de exposición")).toBeVisible();

  await user.click(screen.getByRole("button", { name: "Expandir panel" }));
  await user.click(screen.getByRole("link", { name: "Todas las colecciones" }));
  expect(await screen.findByRole("complementary", { name: "Descubre" })).toHaveAttribute("data-peek", "expanded");
});

it("wraps a long collapsed title without truncating it and keeps the close button visible", async () => {
  mockViewport(390, 844);
  const user = userEvent.setup();
  const collection: CollectionSummary = {
    kind: "exposure",
    region: "catalonia",
    name: "The most exposed spots in Catalonia and the surrounding valleys",
    center: [1.5, 42],
  };
  vi.mocked(fetchCollections).mockResolvedValue([collection]);
  vi.mocked(fetchCollectionPage).mockResolvedValue({
    ...collection,
    zones: [{
      id: "zone-1",
      position: 1,
      zone: {
        type: "Feature",
        geometry: { type: "Polygon", coordinates: [] },
        properties: {
          center: collection.center, height_min: 80, height_max: 120,
          length_min: 70, length_max: 120, n_anchors: 2, n_pairs: 1,
        },
      },
      enrichment: { name: "Montserrat" },
    }],
    next_cursor: null,
  });
  render(
    <I18nProvider initialLang="en">
      <DiscoverSidebar onSelect={vi.fn()} />
    </I18nProvider>,
  );
  await user.click(screen.getByRole("button", { name: "Discover" }));
  await user.click(await screen.findByRole("link", { name: collection.name }));
  const sidebar = await screen.findByRole("complementary", { name: collection.name });
  await screen.findByRole("button", { name: "Montserrat, Show on map" });
  swipe(sidebar.querySelector("header")!, 180, 320);
  expect(sidebar).toHaveAttribute("data-peek", "collapsed");
  const title = screen.getByRole("heading", { name: collection.name });
  expect(title).toBeVisible();
  expect(title).not.toHaveClass("truncate");
  expect(title.className).not.toMatch(/whitespace-nowrap/);
  expect(screen.getByText("Zones ranked by peak exposure. · 1 zone")).toBeVisible();
  expect(screen.getByRole("button", { name: "Close" })).toBeVisible();
});

it("does not collapse the collections card on a desktop viewport", async () => {
  mockViewport(1280, 800);
  const user = userEvent.setup();
  vi.mocked(fetchCollections).mockResolvedValue([
    { kind: "exposure", region: "catalonia", name: "Exposure in Catalonia", center: [1.5, 42] },
  ]);
  render(
    <I18nProvider initialLang="es">
      <DiscoverSidebar onSelect={vi.fn()} />
    </I18nProvider>,
  );
  await user.click(screen.getByRole("button", { name: "Descubre" }));
  const sidebar = await screen.findByRole("complementary", { name: "Descubre" });
  swipe(sidebar.querySelector("header")!, 80, 260);
  expect(sidebar).toHaveAttribute("data-peek", "expanded");
  expect(sidebar).toHaveClass("md:h-full", "md:rounded-none");
  expect(screen.getByRole("button", { name: "Minimizar panel" })).toHaveClass("md:hidden");
});
