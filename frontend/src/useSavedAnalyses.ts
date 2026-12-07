import { useCallback, useState } from "react";
import { message } from "antd";
import { deleteAnalysis, listSavedAnalyses, saveAnalysis, type SavedAnalysis } from "./tripHistory";

export function useSavedAnalyses() {
  const [records, setRecords] = useState<SavedAnalysis[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true); setError(null);
    try { setRecords(await listSavedAnalyses()); }
    catch { setError("Browser storage is unavailable. Check storage permissions or available space."); }
    finally { setLoading(false); }
  }, []);

  const persist = useCallback(async (id: string, record: Omit<SavedAnalysis, "id" | "savedAt">) => {
    await saveAnalysis({ ...record, id, savedAt: Date.now() });
    await refresh();
  }, [refresh]);

  const remove = useCallback(async (id: string) => {
    try { await deleteAnalysis(id); await refresh(); message.success("Saved analysis deleted."); }
    catch { message.error("Could not delete this saved analysis."); }
  }, [refresh]);

  return { records, loading, error, refresh, persist, remove };
}
