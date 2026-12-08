import { Search, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { capture } from "@/lib/analytics";
import { useI18n, type StringKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface Place {
  formatted: string;
  lat: number;
  lon: number;
  name?: string;
  city?: string;
  result_type?: string;
  category?: string;
  country_code?: string;
  street?: string;
  housenumber?: string;
  rank?: { match_type?: string };
}

const LOCALITY_TYPES = new Set(["city", "suburb", "district", "county", "state", "country"]);
const GEOGRAPHIC_CATEGORY = /^(?:natural|waterway|leisure\.nature_reserve)(?:\.|$)/;

function isGeographicFeature(place: Place) {
  return place.category?.split(";").some((category) => GEOGRAPHIC_CATEGORY.test(category))
    || (!place.category && place.result_type === "amenity" && Boolean(place.name)
      && !place.street && !place.housenumber && place.rank?.match_type === "full_match");
}

async function fetchPlaces(endpoint: string, params: URLSearchParams, signal: AbortSignal) {
  const response = await fetch(
    `https://api.geoapify.com/v1/geocode/${endpoint}?${params}`,
    { signal, credentials: "omit" },
  );
  if (!response.ok) throw new Error("Geoapify search failed");
  const { results }: { results: Place[] } = await response.json();
  return results;
}

function normalizeName(name?: string) {
  return name?.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

function rankPlaces(results: Place[], text: string) {
  const query = normalizeName(text);
  const valid = results.filter(({ formatted, lat, lon }) =>
    formatted && Number.isFinite(lat) && Number.isFinite(lon),
  );
  const geographic = valid.filter(isGeographicFeature);
  const localities = valid.filter((place) => LOCALITY_TYPES.has(place.result_type ?? ""));
  const exactCities = localities.filter((place) =>
    place.result_type === "city" && normalizeName(place.name ?? place.city) === query,
  );
  const others = localities.filter((place) =>
    !exactCities.includes(place) && !(
      (place.category === "administrative" || place.result_type === "county") &&
      place.result_type !== "city" &&
      normalizeName(place.name) === query &&
      exactCities.some((city) => city.country_code && city.country_code === place.country_code)
    ),
  );
  const seen = new Set<string>();
  return [...geographic, ...exactCities, ...others].filter((place) => {
    const key = JSON.stringify([place.name ?? place.city ?? place.formatted, place.lat, place.lon]);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  }).slice(0, 5);
}

interface PlaceSearchProps {
  apiKey: string;
  getCenter: () => { lat: number; lng: number } | undefined;
  onSelect: (point: [number, number]) => void;
}

export function PlaceSearch({ apiKey, getCenter, onSelect }: PlaceSearchProps) {
  const { lang, t } = useI18n();
  const fieldId = useId();
  const toggleRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const searchAttempted = useRef(false);
  const [expanded, setExpanded] = useState(false);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [places, setPlaces] = useState<Place[]>([]);
  const [status, setStatus] = useState<StringKey | null>(null);
  const text = query.trim();

  useEffect(() => {
    if (!open || text.length < 3) return;
    const controller = new AbortController();
    const { signal } = controller;

    async function search() {
      searchAttempted.current = true;
      const params = new URLSearchParams({ text, apiKey, lang, limit: "15", format: "json" });
      const center = getCenter();
      if (center) params.set("bias", `proximity:${center.lng},${center.lat}`);

      // Forward geocoding finds named peaks and rivers that autocomplete can omit.
      const featureParams = new URLSearchParams(params);
      featureParams.set("type", "amenity");
      const responses = await Promise.allSettled([
        fetchPlaces("search", featureParams, signal),
        fetchPlaces("autocomplete", params, signal),
      ]);
      if (signal.aborted) return;

      const results = responses.flatMap((response) =>
        response.status === "fulfilled" ? response.value : [],
      );
      const ranked = rankPlaces(results, text);
      const incomplete = responses.some((response) => response.status === "rejected");
      setPlaces(ranked);
      setStatus(ranked.length ? null : incomplete ? "placeSearchError" : "placeSearchEmpty");
    }

    const timer = window.setTimeout(search, 500);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [apiKey, getCenter, lang, open, text]);

  function finishSearch(selected?: Place) {
    if (!selected && !searchAttempted.current) return;
    searchAttempted.current = false;

    if (selected) {
      capture("place_search_completed", {
        outcome: "selected",
        result_count: places.length,
        result_position: places.indexOf(selected) + 1,
        result_kind: isGeographicFeature(selected) ? "feature" : "locality",
      });
      return;
    }

    const outcome = status === "placeSearchEmpty" ? "no_results"
      : status === "placeSearchError" ? "error" : "dismissed";
    capture("place_search_completed", { outcome, result_count: places.length });
  }

  function closeSearch(selected?: Place) {
    finishSearch(selected);
    const toggle = toggleRef.current;
    if (expanded && toggle?.getClientRects().length) {
      toggle.focus();
    } else {
      inputRef.current?.focus();
    }
    if (expanded) {
      setExpanded(false);
    }
    setOpen(false);
  }

  function toggleSearch() {
    if (expanded) {
      closeSearch();
      return;
    }
    // Reveal the input before focusing it within the tap's user gesture.
    flushSync(() => setExpanded(true));
    inputRef.current?.focus();
  }

  function select(place: Place) {
    closeSearch(place);
    setQuery(place.formatted);
    onSelect([place.lat, place.lon]);
  }

  return (
    <div
      role="search"
      aria-label={t("placeSearch")}
      className="ph-no-capture relative z-10"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) {
          finishSearch();
          setOpen(false);
        }
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape" && (open || expanded)) {
          event.preventDefault();
          closeSearch();
        }
      }}
    >
      <button
        ref={toggleRef}
        type="button"
        aria-label={t(expanded ? "placeSearchClose" : "placeSearch")}
        aria-expanded={expanded}
        aria-controls={fieldId}
        className="pointer-events-auto flex h-[38px] w-[38px] items-center justify-center rounded-[10px] bg-card text-foreground shadow-zoom transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring md:hidden"
        onClick={toggleSearch}
      >
        {expanded ? <X className="h-4 w-4" aria-hidden /> : <Search className="h-4 w-4" aria-hidden />}
      </button>
      <div
        id={fieldId}
        className={cn(
          "pointer-events-auto absolute left-12 right-0 top-0 rounded-[14px] bg-card/[0.97] shadow-panel backdrop-blur-[10px] focus-within:ring-1 focus-within:ring-ring md:relative md:left-auto md:block",
          !expanded && "hidden",
        )}
      >
        <div className="flex items-center gap-2 px-3.5">
          <Search className="h-[15px] w-[15px] shrink-0 text-primary-deep" aria-hidden="true" />
          <input
            ref={inputRef}
            type="search"
            autoComplete="off"
            aria-label={t("placeSearch")}
            placeholder={t("placeSearch")}
            className="h-10 min-w-0 flex-1 bg-transparent text-base font-semibold placeholder:text-muted-foreground focus:outline-none md:text-[13px]"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setPlaces([]);
              setStatus(event.target.value.trim().length >= 3 ? "searching" : null);
              setOpen(true);
            }}
            onClick={() => setOpen(true)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && open && places[0]) select(places[0]);
            }}
          />
        </div>
        {open && (places.length > 0 || status) && (
          <div className="absolute inset-x-0 top-full mt-1.5 overflow-hidden rounded-[14px] bg-card/[0.97] shadow-panel backdrop-blur-[10px]">
            {places.length > 0 && (
              <ul className="max-h-52 divide-y divide-hairline-soft overflow-auto">
                {places.map((place, index) => (
                  <li key={index}>
                    <button
                      type="button"
                      className="w-full px-3.5 py-2.5 text-start text-[13px] transition-colors hover:bg-accent focus-visible:bg-accent focus-visible:outline-none"
                      onClick={() => select(place)}
                    >
                      {place.formatted}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {status && <p role="status" className="px-3.5 py-2.5 text-[13px] text-muted-foreground">{t(status)}</p>}
          </div>
        )}
        <div className="px-3.5 pb-2 text-[10px] text-muted-foreground">
          <a className="hover:underline" href="https://www.geoapify.com/">{t("placeSearchCredit")}</a>
          {" · "}
          <a className="hover:underline" href="https://www.openstreetmap.org/copyright">© OpenStreetMap</a>
        </div>
      </div>
    </div>
  );
}
