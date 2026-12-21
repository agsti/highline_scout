import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { fetchCollectionPage, fetchCollections } from "@/lib/api";
import type { CollectionPath } from "@/lib/mapPath";
import { I18nProvider } from "@/lib/i18n";
import type { CollectionItem, CollectionSummary } from "@/types/highliner";
import { DiscoverControl, DiscoverTrigger } from "./DiscoverControl";

vi.mock("@/lib/api", () => ({ fetchCollections: vi.fn(), fetchCollectionPage: vi.fn() }));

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
        image_url: "https://upload.wikimedia.org/example.jpg",
        image_source: "https://commons.wikimedia.org/wiki/File:Example.jpg",
        image_creator: "Example photographer",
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
  const card = await screen.findByRole("button", { name: "Spots cerca de ríos en Cataluña" });
  expect(card.querySelector("img")).toHaveAttribute("src", "https://upload.wikimedia.org/example.jpg");
  expect(screen.getByRole("link", { name: "Foto · Example photographer" })).toHaveAttribute(
    "href",
    "https://commons.wikimedia.org/wiki/File:Example.jpg",
  );
  expect(screen.getByRole("link", { name: "CC BY-SA 4.0" })).toBeVisible();

  await user.click(card);
  expect(screen.getByRole("heading", { name: "Spots cerca de ríos en Cataluña" })).toBeVisible();
  const firstZone = await screen.findByRole("button", { name: "Montserrat sobre Barranco de Guadajana, Mostrar en el mapa" });
  expect(firstZone).toBeVisible();
  expect(firstZone).toHaveAccessibleDescription(/Coincide con zonas protegidas/);
  expect(firstZone.querySelector("img")).toHaveAttribute("src", item.enrichment?.image_url);
  expect(screen.getByRole("link", { name: "Foto" })).toHaveAttribute("href", item.enrichment?.image_source);
  expect(screen.getByText("Zonas cerca de cursos de agua.")).toBeVisible();
  expect(screen.getByText("Cruza el curso de agua Barranco de Guadajana")).toBeVisible();
  expect(screen.getByText("Fuente: MITECO")).toBeVisible();
  expect(onSelect).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Mostrar más zonas" }));
  const secondZone = await screen.findByRole("button", { name: "Zona, Mostrar en el mapa" });
  expect(fetchCollectionPage).toHaveBeenLastCalledWith("spain", { kind: collection.kind, region: collection.region }, "next-page", "", expect.any(AbortSignal));
  expect(screen.getByRole("button", { name: "Montserrat sobre Barranco de Guadajana, Mostrar en el mapa" })).toBeVisible();
  expect(secondZone).toHaveAccessibleDescription(
    "A 80 m de un curso de agua sin nombre",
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
  await user.click(await screen.findByRole("button", { name: "Exposure in Catalonia" }));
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
