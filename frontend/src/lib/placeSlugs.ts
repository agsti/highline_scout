import type { Lang } from "./i18n/strings";

// These are public URL aliases. Keep them stable when display labels change.
// Each row lists Catalan, Spanish, and English slugs in that order.
type Slugs = readonly [ca: string, es: string, en: string];
type PlaceSlugs = Readonly<Record<string, Slugs>>;

export const COUNTRY_SLUGS: PlaceSlugs = {
  chile: ["xile", "chile", "chile"],
  czechia: ["txequia", "chequia", "czechia"],
  france: ["franca", "francia", "france"],
  french_polynesia: ["polinesia-francesa", "polinesia-francesa", "french-polynesia"],
  ireland: ["irlanda", "irlanda", "ireland"],
  italy: ["italia", "italia", "italy"],
  luxembourg: ["luxemburg", "luxemburgo", "luxembourg"],
  netherlands: ["paisos-baixos", "paises-bajos", "netherlands"],
  poland: ["polonia", "polonia", "poland"],
  slovenia: ["eslovenia", "eslovenia", "slovenia"],
  spain: ["espanya", "espana", "spain"],
  switzerland: ["suissa", "suiza", "switzerland"],
  united_kingdom: ["regne-unit", "reino-unido", "united-kingdom"],
  united_states: ["estats-units", "estados-unidos", "united-states"],
};

const REGION_SLUGS: Readonly<Record<string, PlaceSlugs>> = {
  austria: {
    carinthia: ["carintia", "carintia", "carinthia"],
    lower_austria: ["baixa-austria", "baja-austria", "lower-austria"],
    styria: ["estiria", "estiria", "styria"],
    tyrol: ["tirol", "tirol", "tyrol"],
    upper_austria: ["alta-austria", "alta-austria", "upper-austria"],
    vienna: ["viena", "viena", "vienna"],
  },
  canada: {
    british_columbia: ["columbia-britanica", "columbia-britanica", "british-columbia"],
    new_brunswick: ["nou-brunsvic", "nuevo-brunswick", "new-brunswick"],
    newfoundland_and_labrador: ["terranova-i-labrador", "terranova-y-labrador", "newfoundland-and-labrador"],
    northwest_territories: ["territoris-del-nord-oest", "territorios-del-noroeste", "northwest-territories"],
    nova_scotia: ["nova-escocia", "nueva-escocia", "nova-scotia"],
    prince_edward_island: ["illa-del-princep-eduard", "isla-del-principe-eduardo", "prince-edward-island"],
  },
  chile: {
    arica_y_parinacota: ["arica-i-parinacota", "arica-y-parinacota", "arica-and-parinacota"],
    los_lagos: ["los-lagos", "los-lagos", "los-lagos"],
    los_rios: ["los-rios", "los-rios", "los-rios"],
    magallanes_norte: ["magallanes-nord", "magallanes-norte", "north-magallanes"],
    magallanes_sur: ["magallanes-sud", "magallanes-sur", "south-magallanes"],
  },
  czechia: {
    czechia: COUNTRY_SLUGS.czechia,
  },
  france: {
    auvergne_rhone_alpes: ["alvernia-roine-alps", "auvernia-rodano-alpes", "auvergne-rhone-alpes"],
    bourgogne_franche_comte: ["borgonya-franc-comtat", "borgona-franco-condado", "burgundy-franche-comte"],
    bretagne: ["bretanya", "bretana", "brittany"],
    centre_val_de_loire: ["centre-vall-del-loira", "centro-valle-del-loira", "centre-val-de-loire"],
    corse: ["corsega", "corcega", "corsica"],
    grand_est: ["gran-est", "gran-este", "grand-est"],
    hauts_de_france: ["alts-de-franca", "altos-de-francia", "hauts-de-france"],
    ile_de_france: ["illa-de-franca", "isla-de-francia", "ile-de-france"],
    normandie: ["normandia", "normandia", "normandy"],
    nouvelle_aquitaine: ["nova-aquitania", "nueva-aquitania", "nouvelle-aquitaine"],
    occitanie: ["occitania", "occitania", "occitania"],
    pays_de_la_loire: ["pais-del-loira", "paises-del-loira", "pays-de-la-loire"],
    provence_alpes_cote_d_azur: ["provenca-alps-costa-blava", "provenza-alpes-costa-azul", "provence-alpes-cote-d-azur"],
  },
  ireland: {
    ireland: COUNTRY_SLUGS.ireland,
  },
  italy: {
    abruzzo: ["abruc", "abruzos", "abruzzo"],
    emilia_romagna: ["emilia-romanya", "emilia-romana", "emilia-romagna"],
    friuli_venezia_giulia: ["friul-venecia-julia", "friul-venecia-julia", "friuli-venezia-giulia"],
    lazio: ["laci", "lacio", "lazio"],
    lombardia: ["llombardia", "lombardia", "lombardy"],
    marche: ["marques", "marcas", "marche"],
    piemonte: ["piemont", "piamonte", "piedmont"],
    puglia: ["apulia", "apulia", "apulia"],
    sardegna: ["sardenya", "cerdena", "sardinia"],
    sicilia: ["sicilia", "sicilia", "sicily"],
    toscana: ["toscana", "toscana", "tuscany"],
    trentino_alto_adige: ["trenti-alt-adige", "trentino-alto-adigio", "trentino-south-tyrol"],
    valle_d_aosta: ["vall-daosta", "valle-de-aosta", "aosta-valley"],
  },
  luxembourg: {
    luxembourg: COUNTRY_SLUGS.luxembourg,
  },
  netherlands: {
    netherlands: COUNTRY_SLUGS.netherlands,
  },
  poland: {
    poland: COUNTRY_SLUGS.poland,
  },
  slovenia: {
    slovenia: COUNTRY_SLUGS.slovenia,
  },
  spain: {
    andalucia: ["andalusia", "andalucia", "andalusia"],
    aragon: ["arago", "aragon", "aragon"],
    asturias: ["asturies", "asturias", "asturias"],
    canarias: ["canaries", "canarias", "canary-islands"],
    castilla_la_mancha: ["castella-la-manxa", "castilla-la-mancha", "castilla-la-mancha"],
    castilla_y_leon: ["castella-i-lleo", "castilla-y-leon", "castile-and-leon"],
    catalonia: ["catalunya", "cataluna", "catalonia"],
    comunitat_valenciana: ["comunitat-valenciana", "comunidad-valenciana", "valencian-community"],
    la_rioja: ["la-rioja", "la-rioja", "la-rioja"],
    illes_balears: ["illes-balears", "islas-baleares", "balearic-islands"],
    navarra: ["navarra", "navarra", "navarre"],
    pais_vasco: ["pais-basc", "pais-vasco", "basque-country"],
  },
  switzerland: {
    switzerland: COUNTRY_SLUGS.switzerland,
  },
  united_kingdom: {
    england: ["anglaterra", "inglaterra", "england"],
    northern_ireland: ["irlanda-del-nord", "irlanda-del-norte", "northern-ireland"],
    scotland: ["escocia", "escocia", "scotland"],
    wales: ["galles", "gales", "wales"],
  },
  united_states: {
    district_of_columbia: ["districte-de-columbia", "distrito-de-columbia", "district-of-columbia"],
    new_hampshire: ["nou-hampshire", "nuevo-hampshire", "new-hampshire"],
    rhode_island: ["rhode-island", "rhode-island", "rhode-island"],
    hawaii: ["hawaii", "hawai", "hawaii"],
    new_jersey: ["nova-jersei", "nueva-jersey", "new-jersey"],
    new_mexico: ["nou-mexic", "nuevo-mexico", "new-mexico"],
    new_york: ["nova-york", "nueva-york", "new-york"],
    north_carolina: ["carolina-del-nord", "carolina-del-norte", "north-carolina"],
    north_dakota: ["dakota-del-nord", "dakota-del-norte", "north-dakota"],
    pennsylvania: ["pensilvania", "pensilvania", "pennsylvania"],
    south_carolina: ["carolina-del-sud", "carolina-del-sur", "south-carolina"],
    south_dakota: ["dakota-del-sud", "dakota-del-sur", "south-dakota"],
    west_virginia: ["virginia-occidental", "virginia-occidental", "west-virginia"],
  },
};

const INDEX = { ca: 0, es: 1, en: 2 } as const;

export function regionSlugs(country: string): PlaceSlugs | undefined {
  return Object.prototype.hasOwnProperty.call(REGION_SLUGS, country)
    ? REGION_SLUGS[country] : undefined;
}

export function localizedSlug(id: string, lang: Lang, slugs?: PlaceSlugs): string {
  return slugs && Object.prototype.hasOwnProperty.call(slugs, id) ? slugs[id][INDEX[lang]] : id;
}

export function idFromSlug(slug: string, lang: Lang, slugs?: PlaceSlugs): string {
  if (!slugs || Object.prototype.hasOwnProperty.call(slugs, slug)) return slug;
  return Object.keys(slugs).find((id) => slugs[id][INDEX[lang]] === slug) ?? slug;
}
