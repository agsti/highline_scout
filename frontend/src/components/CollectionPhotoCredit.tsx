import { useI18n } from "@/lib/i18n";
import type { CollectionPhoto } from "@/types/highliner";

export function CollectionPhotoCredit({ photo }: { photo: CollectionPhoto }) {
  const { t } = useI18n();
  if (!photo.image_source && !photo.image_creator && !photo.image_license) return null;
  return (
    <p className="flex flex-wrap gap-x-1.5 px-3 py-2 text-xs leading-snug text-muted-foreground">
      {photo.image_source ? (
        <a href={photo.image_source} className="underline underline-offset-2" target="_blank" rel="noreferrer">
          {t("discoverPhotoCredit")}{photo.image_creator ? ` · ${photo.image_creator}` : ""}
        </a>
      ) : photo.image_creator}
      {photo.image_license_url && photo.image_license ? (
        <a href={photo.image_license_url} className="underline underline-offset-2" target="_blank" rel="noreferrer">
          {photo.image_license}
        </a>
      ) : photo.image_license}
    </p>
  );
}
