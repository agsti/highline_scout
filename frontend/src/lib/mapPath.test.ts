import { afterEach, expect, it } from "vitest";
import { readMapPath, writeMapPath } from "./mapPath";
import type { Lang } from "./i18n/strings";

afterEach(() => window.history.replaceState(null, "", "/"));

it.each<[Lang, string]>([
  ["ca", "/ca/mapa/espanya/colleccions/mes-exposats/catalunya"],
  ["es", "/es/mapa/espana/colecciones/mas-expuestos/cataluna"],
  ["en", "/en/map/spain/collections/most-exposed/catalonia"],
])("round-trips localized country, collection, and region slugs in %s", (lang, path) => {
  const collection = { kind: "exposure", region: "catalonia", itemId: "zone-1" };
  writeMapPath("spain", collection, lang, true);
  expect(window.location.pathname).toBe(`${path}/zone-1`);
  expect(readMapPath(window.location.pathname)).toEqual({ country: "spain", lang, collection });
});

it("accepts existing links that use country, collection, and region IDs", () => {
  expect(readMapPath("/ca/mapa/spain/colleccions/exposure/catalonia")).toMatchObject({
    country: "spain",
    lang: "ca",
    collection: { kind: "exposure", region: "catalonia" },
  });
});

it("keeps unfamiliar country and region IDs usable", () => {
  const collection = { kind: "rivers", region: "new_region" };
  writeMapPath("new_country", collection, "es", true);
  expect(readMapPath(window.location.pathname)).toMatchObject({
    country: "new_country", lang: "es", collection,
  });
});

it.each<[Lang, string]>([
  ["ca", "/ca/mapa/espanya/colleccions/prop-de-rius/catalunya"],
  ["es", "/es/mapa/espana/colecciones/cerca-de-rios/cataluna"],
  ["en", "/en/map/spain/collections/near-rivers/catalonia"],
])("round-trips the river collection in %s", (lang, path) => {
  const collection = { kind: "rivers", region: "catalonia" };
  writeMapPath("spain", collection, lang, true);
  expect(window.location.pathname).toBe(path);
  expect(readMapPath(path)).toMatchObject({ country: "spain", lang, collection });
});
