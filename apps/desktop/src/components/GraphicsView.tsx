import { t } from "../i18n";
import { Library } from "./Library";

export function GraphicsView() {
  return (
    <div className="mx-auto flex h-full max-w-6xl flex-col p-6">
      <h1 className="mb-4 text-lg">{t("library.title")}</h1>
      <div className="min-h-0 flex-1">
        <Library />
      </div>
    </div>
  );
}
