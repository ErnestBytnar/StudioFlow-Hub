import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { t } from "../i18n";

export function FormatsView() {
  const qc = useQueryClient();
  const { data: formats = [] } = useQuery({ queryKey: ["formats"], queryFn: api.formats });
  const remove = useMutation({
    mutationFn: (id: string) => api.deleteFormat(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["formats"] }),
  });
  return (
    <div className="mx-auto max-w-3xl p-6">
      <h1 className="mb-4 text-lg">{t("formats.title")}</h1>
      {formats.length === 0 && <p className="text-lo">{t("formats.empty")}</p>}
      <div className="space-y-2">
        {formats.map((f) => (
          <div key={f.id} className="flex items-center gap-4 rounded border border-line bg-bg-1 px-4 py-3">
            <div className="min-w-0 flex-1">
              <div>
                {f.client} – <span className="text-mid">{f.name}</span>
              </div>
              <div className="text-xs text-lo">
                {t(`editor.layouts.${f.spec.layout}`)} · {f.spec.style.font} ·{" "}
                {t(`editor.animations.${f.spec.style.animation}`)}
              </div>
            </div>
            <button
              type="button"
              className="btn text-xs"
              onClick={() => confirm(t("formats.confirmDelete", { name: f.name })) && remove.mutate(f.id)}
            >
              {t("formats.delete")}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
