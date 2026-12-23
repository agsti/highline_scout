import type {
  AnchorFeatureCollection,
  CollectionItem,
  CollectionMapPoints,
  CollectionPage,
  CollectionSummary,
  CountriesResponse,
  DensityFeatureCollection,
  RestrictionFeatureCollection,
  RestrictionLayerMeta,
  RestrictionLayersResponse,
  ZoneFeatureCollection,
} from "@/types/highliner";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(detail);
    this.name = "ApiError";
  }
}

export interface ViewportQuery {
  bboxLonLat: string;
  country: string;
}

export interface ZoneQuery extends ViewportQuery {
  minLen: number;
  maxLen: number;
  minExposure: number;
}

export interface DensityQuery extends ViewportQuery {
  z: number;
  minLen: number;
  maxLen: number;
  minExposure: number;
  excludeLayers: string[];
}

export interface RestrictionsQuery {
  bboxLonLat: string;
  layers: string[];
  country: string;
}

async function parseError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => ({}));
  const detail = typeof body.detail === "string" ? body.detail : String(response.status);
  return new ApiError(response.status, detail);
}

async function fetchJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal });
  if (!response.ok) throw await parseError(response);
  return response.json() as Promise<T>;
}

function query(params: Record<string, string | number>): string {
  return new URLSearchParams(
    Object.entries(params).map(([key, value]) => [key, String(value)]),
  ).toString();
}

export function fetchZones(params: ZoneQuery, signal?: AbortSignal): Promise<ZoneFeatureCollection> {
  return fetchJson(
    `/zones?${query({
      bbox_lonlat: params.bboxLonLat,
      min_len: params.minLen,
      max_len: params.maxLen,
      min_exposure: params.minExposure,
      country: params.country,
    })}`,
    signal,
  );
}

export function fetchDensity(params: DensityQuery, signal?: AbortSignal): Promise<DensityFeatureCollection> {
  return fetchJson(
    `/density?${query({
      z: params.z,
      bbox_lonlat: params.bboxLonLat,
      min_len: params.minLen,
      max_len: params.maxLen,
      min_exposure: params.minExposure,
      ...(params.excludeLayers.length > 0
        ? { exclude_layers: params.excludeLayers.join(",") }
        : {}),
      country: params.country,
    })}`,
    signal,
  );
}

export function fetchAnchors(params: ViewportQuery, signal?: AbortSignal): Promise<AnchorFeatureCollection> {
  return fetchJson(`/anchors?${query({ bbox_lonlat: params.bboxLonLat, country: params.country })}`, signal);
}

export async function fetchCountries(signal?: AbortSignal) {
  const response = await fetchJson<CountriesResponse>("/countries", signal);
  return response.countries;
}

export async function fetchRegions(country: string, signal?: AbortSignal) {
  const response = await fetchJson<{ regions: { name: string; country: string }[] }>(
    `/regions?${query({ country })}`,
    signal,
  );
  return response.regions;
}

export async function fetchRestrictionLayers(country: string, signal?: AbortSignal): Promise<RestrictionLayerMeta[]> {
  const response = await fetchJson<RestrictionLayersResponse>(`/restrictions/layers?${query({ country })}`, signal);
  return response.layers;
}

export function fetchRestrictions(
  params: RestrictionsQuery,
  signal?: AbortSignal,
): Promise<RestrictionFeatureCollection> {
  return fetchJson(
    `/restrictions?${query({
      bbox_lonlat: params.bboxLonLat,
      layers: params.layers.join(","),
      country: params.country,
    })}`,
    signal,
  );
}

export async function fetchCollections(country: string, signal?: AbortSignal) {
  const response = await fetchJson<{ collections: CollectionSummary[] }>(
    `/collections?${query({ country })}`,
    signal,
  );
  return response.collections;
}

export function fetchCollectionPage(
  country: string,
  { kind, region }: Pick<CollectionSummary, "kind" | "region">,
  cursor: string | null,
  excludeInRestriction: string,
  signal?: AbortSignal,
): Promise<CollectionPage> {
  const params = query({
    country,
    ...(cursor ? { cursor } : {}),
    ...(excludeInRestriction ? { exclude_in_restriction: excludeInRestriction } : {}),
  });
  const path = `/collections/${encodeURIComponent(kind)}/${encodeURIComponent(region)}`;
  return fetchJson(`${path}?${params}`, signal);
}

export function fetchCollectionMap(
  country: string,
  { kind, region }: Pick<CollectionSummary, "kind" | "region">,
  signal?: AbortSignal,
): Promise<CollectionMapPoints> {
  const path = [kind, region, "map"].map(encodeURIComponent).join("/");
  return fetchJson(`/collections/${path}?${query({ country })}`, signal);
}

export function fetchCollectionItem(
  country: string,
  { kind, region }: Pick<CollectionSummary, "kind" | "region">,
  itemId: string,
  signal?: AbortSignal,
): Promise<CollectionItem> {
  const path = [kind, region, itemId].map(encodeURIComponent).join("/");
  return fetchJson(`/collections/${path}?${query({ country })}`, signal);
}
