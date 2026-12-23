import type {
  Feature,
  FeatureCollection,
  LineStringGeometry,
  MultiLineStringGeometry,
  MultiPolygonGeometry,
  PointGeometry,
  PolygonGeometry,
} from "./geojson";

export interface ZoneProperties {
  height_min: number;
  height_max: number;
  length_min: number;
  length_max: number;
  n_anchors: number;
  n_pairs: number;
}

export type ZoneFeature = Feature<PolygonGeometry, ZoneProperties>;
export type ZoneFeatureCollection = FeatureCollection<ZoneFeature>;

export interface DensityProperties {
  n_pairs: number;
  max_exposure: number;
  length_min: number | null;
  length_max: number | null;
}

export type DensityFeature = Feature<PolygonGeometry, DensityProperties>;
export type DensityFeatureCollection = FeatureCollection<DensityFeature>;

export type AnchorSector = [number, number, number];

export interface AnchorProperties {
  elev: number;
  sectors: AnchorSector[];
}

export type AnchorFeature = Feature<PointGeometry, AnchorProperties>;
export type AnchorFeatureCollection = FeatureCollection<AnchorFeature>;

export interface RestrictionLayerMeta {
  id: string;
  label: string;
  tooltip: string;
  highlight: string;
  color: string;
}

export interface RestrictionLayersResponse {
  layers: RestrictionLayerMeta[];
}

export interface CountryEntry {
  id: string;
  country_code?: string;
  display_name?: string;
  bounds_lonlat: [number, number, number, number];
}

export interface CountriesResponse {
  countries: CountryEntry[];
}

export interface RestrictionProperties {
  layer: string;
  name?: string;
}

export type RestrictionFeature = Feature<
  PolygonGeometry | MultiPolygonGeometry,
  RestrictionProperties
>;
export type RestrictionFeatureCollection = FeatureCollection<RestrictionFeature>;

export type RestrictionAreaMode = "informative" | "exclude";

export interface CollectionPhoto {
  image_url?: string | null;
  image_source?: string | null;
  image_creator?: string | null;
  image_license?: string | null;
  image_license_url?: string | null;
}

export interface CollectionCover extends CollectionPhoto {
  image_url: string;
}

export interface CollectionSummary {
  kind: string;
  region: string;
  name: string;
  names?: Partial<Record<"ca" | "es" | "en", string>>;
  image?: CollectionCover | null;
  center: [longitude: number, latitude: number];
  zone_count?: number;
  max_exposure_m?: number | null;
  max_length_m?: number | null;
}

export type CollectionRelatedFeatures = FeatureCollection<Feature<
  PointGeometry | LineStringGeometry | MultiLineStringGeometry
    | PolygonGeometry | MultiPolygonGeometry,
  { kind: string; name?: string | null; source?: string }
>>;

export interface CollectionItem {
  id: string;
  position: number;
  zone: Feature<PolygonGeometry, ZoneProperties & {
    center: CollectionSummary["center"];
    restriction_layers?: string[];
    river_name?: string | null;
    river_distance_m?: number;
    intersects_river?: boolean;
    river_source?: string;
    bathing_site_name?: string;
    bathing_distance_m?: number;
    water_occurrence?: number;
    surface_water_distance_m?: number;
    water_months_2024?: number;
    water_span_exposure_m?: number;
    water_anchor_height_difference_m?: number;
    related_features?: CollectionRelatedFeatures;
  }>;
  enrichment: (CollectionPhoto & { name: string | null }) | null;
}

export interface CollectionPage extends CollectionSummary {
  zones: CollectionItem[];
  next_cursor: string | null;
}


export type CollectionMapPoint = Feature<PointGeometry, {
  id: string;
  position: number;
  restriction_layers: string[];
}>;

export type CollectionMapPoints = FeatureCollection<CollectionMapPoint>;
