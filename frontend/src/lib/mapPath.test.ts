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
  expect(window.location.pathname).toBe(
    "/es/mapa/new-country/colecciones/cerca-de-rios/new-region",
  );
  expect(readMapPath(window.location.pathname)).toMatchObject({
    country: "new_country", lang: "es", collection,
  });
  expect(readMapPath("/es/mapa/new_country/colecciones/cerca-de-rios/new_region"))
    .toMatchObject({ country: "new_country", lang: "es", collection });
  expect(readMapPath("/es/mapa/new-country/colecciones/cerca-de-rios/new-region"))
    .toMatchObject({ country: "new_country", lang: "es", collection });
});

it("round-trips hyphenated bora-bora collection slugs and accepts legacy underscores", () => {
  const collection = { kind: "exposure", region: "bora_bora" };
  writeMapPath("french_polynesia", collection, "en", true);
  expect(window.location.pathname).toBe(
    "/en/map/french-polynesia/collections/most-exposed/bora-bora",
  );
  expect(readMapPath(window.location.pathname)).toMatchObject({
    country: "french_polynesia", lang: "en", collection,
  });
  expect(readMapPath("/en/map/french-polynesia/collections/most-exposed/bora_bora"))
    .toMatchObject({ country: "french_polynesia", collection });
});

it.each([
  ["united_kingdom", "united-kingdom"],
  ["united_states", "united-states"],
  ["french_polynesia", "french-polynesia"],
  ["new_country", "new-country"],
] as const)("round-trips public map slugs for %s", (country, slug) => {
  writeMapPath(country, undefined, "en", true);
  expect(window.location.pathname).toBe(`/map/${slug}`);
  expect(readMapPath(`/map/${slug}`)).toEqual({ country });
  expect(readMapPath(`/map/${country}`)).toEqual({ country });
});

it("round-trips hyphenated collection country slugs for listed and unlisted IDs", () => {
  writeMapPath("united_kingdom", { kind: "exposure", region: "england" }, "en", true);
  expect(window.location.pathname).toBe(
    "/en/map/united-kingdom/collections/most-exposed/england",
  );
  expect(readMapPath(window.location.pathname)).toMatchObject({
    country: "united_kingdom",
    collection: { kind: "exposure", region: "england" },
  });
  expect(readMapPath("/en/map/united_kingdom/collections/exposure/england"))
    .toMatchObject({ country: "united_kingdom" });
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
