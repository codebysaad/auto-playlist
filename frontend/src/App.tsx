import { Activity, FolderKanban, Sparkles } from "lucide-react";
import { type JSX, useCallback, useEffect, useState } from "react";
import { AppHeader, type EngineStatus } from "./components/AppHeader";
import { PresetLibrary } from "./pages/PresetLibrary";
import { ProjectList } from "./pages/ProjectList";
import { RenderMonitor } from "./pages/RenderMonitor";
import {
  ApiClientError,
  fetchSystemHardware,
  fetchSystemHealth,
} from "./services/apiClient";

type AppTab = "projects" | "effects" | "render";

export function App(): JSX.Element {
  const [engineStatus, setEngineStatus] = useState<EngineStatus>({ kind: "loading" });
  const [activeTab, setActiveTab] = useState<AppTab>("projects");

  const checkEngine = useCallback(async (signal?: AbortSignal): Promise<void> => {
    setEngineStatus({ kind: "loading" });
    try {
      const [health, hardware] = await Promise.all([
        fetchSystemHealth(signal),
        fetchSystemHardware(false, signal).catch(() => null),
      ]);
      setEngineStatus({ kind: "ready", health, hardware });
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      if (err instanceof ApiClientError) {
        setEngineStatus({ kind: "error", message: `[${err.errorCode}] ${err.message}` });
        return;
      }
      setEngineStatus({
        kind: "error",
        message: "Tidak dapat terhubung ke server FastAPI lokal.",
      });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void checkEngine(controller.signal);
    return () => {
      controller.abort();
    };
  }, [checkEngine]);

  const tabBtn = (tab: AppTab, label: string, icon: JSX.Element): JSX.Element => (
    <button
      type="button"
      onClick={() => {
        setActiveTab(tab);
      }}
      className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition-colors cursor-pointer ${
        activeTab === tab
          ? "bg-emerald-600 text-white"
          : "bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200"
      }`}
    >
      {icon}
      {label}
    </button>
  );

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <AppHeader
        status={engineStatus}
        onRefreshStatus={() => {
          void checkEngine();
        }}
      />

      <main className="mx-auto max-w-7xl w-full flex-1 px-6 py-6 space-y-6">
        <nav className="flex items-center gap-2 flex-wrap">
          {tabBtn("projects", "Studio Project", <FolderKanban className="h-3.5 w-3.5" />)}
          {tabBtn("effects", "Effect Library", <Sparkles className="h-3.5 w-3.5" />)}
          {tabBtn("render", "Render Monitor", <Activity className="h-3.5 w-3.5" />)}
        </nav>

        {activeTab === "projects" && <ProjectList />}
        {activeTab === "effects" && <PresetLibrary />}
        {activeTab === "render" && <RenderMonitor />}
      </main>
    </div>
  );
}
