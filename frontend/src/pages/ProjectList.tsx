import { FolderKanban } from "lucide-react";
import { type JSX, useCallback, useEffect, useState } from "react";
import { AudioConfigPanel } from "../components/AudioConfigPanel";
import { CreateProjectModal } from "../components/CreateProjectModal";
import { PlaylistPanel } from "../components/PlaylistPanel";
import { PreviewPlayer } from "../components/PreviewPlayer";
import { ProjectMediaInspector } from "../components/ProjectMediaInspector";
import { ProjectSidebar } from "../components/ProjectSidebar";
import { VisualConfigPanel } from "../components/VisualConfigPanel";
import {
  ApiClientError,
  deleteProject,
  getProjectDetail,
  importVariationsJson,
  listProjects,
  pickLocalFolder,
  scanProjectMedia,
  updateProject,
} from "../services/apiClient";
import type {
  ProjectDetailResponse,
  ProjectResponse,
  ProjectScanResponse,
  VisualMode,
} from "../types/api";

export function ProjectList(): JSX.Element {
  const [projects, setProjects] = useState<ProjectResponse[]>([]);
  const [selectedProject, setSelectedProject] = useState<ProjectDetailResponse | null>(null);
  const [lastScan, setLastScan] = useState<ProjectScanResponse | null>(null);
  const [loadingList, setLoadingList] = useState<boolean>(true);
  const [showCreateModal, setShowCreateModal] = useState<boolean>(false);
  const [isScanning, setIsScanning] = useState<boolean>(false);
  const [isUpdatingMode, setIsUpdatingMode] = useState<boolean>(false);
  const [isPickingFolder, setIsPickingFolder] = useState<boolean>(false);
  const [bannerError, setBannerError] = useState<string | null>(null);

  const reloadProjectList = useCallback(async (signal?: AbortSignal): Promise<ProjectResponse[]> => {
    const items = await listProjects(signal);
    setProjects(items);
    return items;
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoadingList(true);
    reloadProjectList(controller.signal)
      .then(async (items) => {
        const first = items[0];
        if (first) {
          const detail = await getProjectDetail(first.id, controller.signal);
          setSelectedProject(detail);
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setBannerError("Gagal memuat daftar project dari server lokal.");
      })
      .finally(() => {
        setLoadingList(false);
      });

    return () => {
      controller.abort();
    };
  }, [reloadProjectList]);

  const handleSelectProject = async (projectId: string): Promise<void> => {
    setBannerError(null);
    try {
      const detail = await getProjectDetail(projectId);
      setSelectedProject(detail);
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setBannerError(`[${err.errorCode}] ${err.message}`);
      } else {
        setBannerError("Gagal memuat detail project.");
      }
    }
  };

  const runScanForProject = async (projectId: string): Promise<void> => {
    setBannerError(null);
    setIsScanning(true);
    try {
      const scanRes = await scanProjectMedia(projectId);
      setLastScan(scanRes);
      const [freshDetail] = await Promise.all([
        getProjectDetail(projectId),
        reloadProjectList(),
      ]);
      setSelectedProject(freshDetail);
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setBannerError(`[${err.errorCode}] ${err.message}`);
      } else {
        setBannerError("Pemindaian media gagal dijalankan.");
      }
    } finally {
      setIsScanning(false);
    }
  };

  const handleProjectCreated = async (
    created: ProjectDetailResponse,
    autoScan: boolean,
    playlistJsonFile: File | null,
  ): Promise<void> => {
    setShowCreateModal(false);
    setSelectedProject(created);
    await reloadProjectList();
    if (autoScan || playlistJsonFile !== null) {
      await runScanForProject(created.id);
    }
    if (playlistJsonFile !== null) {
      try {
        const importRes = await importVariationsJson(created.id, playlistJsonFile);
        const [freshDetail] = await Promise.all([
          getProjectDetail(created.id),
          reloadProjectList(),
        ]);
        setSelectedProject(freshDetail);
        if (importRes.missing_tracks.length > 0) {
          setBannerError(
            `Berhasil mengimpor ${String(importRes.imported_count)} playlist, tetapi ${String(importRes.missing_tracks.length)} file .mp3 belum ditemukan di folder (contoh: ${importRes.missing_tracks[0]?.expected_file_name ?? ""}).`,
          );
        }
      } catch (err: unknown) {
        if (err instanceof ApiClientError) {
          setBannerError(`[${err.errorCode}] ${err.message}`);
        } else {
          setBannerError("Project dibuat, tetapi gagal mengimpor file JSON playlist.");
        }
      }
    }
  };

  const handleSwitchVisualMode = async (newMode: VisualMode): Promise<void> => {
    if (!selectedProject) {
      return;
    }
    setBannerError(null);
    setIsUpdatingMode(true);
    try {
      const updated = await updateProject(selectedProject.id, { visual_mode: newMode });
      setSelectedProject(updated);
      await runScanForProject(updated.id);
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setBannerError(`[${err.errorCode}] ${err.message}`);
      } else {
        setBannerError("Gagal mengganti mode visual project.");
      }
    } finally {
      setIsUpdatingMode(false);
    }
  };

  const handleChangeSourceFolder = async (): Promise<void> => {
    if (!selectedProject) {
      return;
    }
    setBannerError(null);
    setIsPickingFolder(true);
    try {
      const picked = await pickLocalFolder({
        title: "Pilih Folder Sumber Media Baru",
        initial_dir: selectedProject.source_dir,
      });
      if (!picked.cancelled && picked.path) {
        const updated = await updateProject(selectedProject.id, { source_dir: picked.path });
        setSelectedProject(updated);
        await runScanForProject(updated.id);
      }
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setBannerError(`[${err.errorCode}] ${err.message}`);
      } else {
        setBannerError("Gagal memilih atau memperbarui folder sumber.");
      }
    } finally {
      setIsPickingFolder(false);
    }
  };

  const handleDeleteProject = async (project: ProjectResponse): Promise<void> => {
    const confirmed = window.confirm(
      `Hapus project "${project.name}" beserta riwayat pemindaian dan variasinya? (File media asli di disk TIDAK akan dihapus)`,
    );
    if (!confirmed) {
      return;
    }
    setBannerError(null);
    try {
      await deleteProject(project.id);
      const remaining = await reloadProjectList();
      if (selectedProject?.id === project.id) {
        setLastScan(null);
        const nextFirst = remaining[0];
        if (nextFirst) {
          const detail = await getProjectDetail(nextFirst.id);
          setSelectedProject(detail);
        } else {
          setSelectedProject(null);
        }
      }
    } catch (err: unknown) {
      if (err instanceof ApiClientError) {
        setBannerError(`[${err.errorCode}] ${err.message}`);
      } else {
        setBannerError("Gagal menghapus project.");
      }
    }
  };

  return (
    <div className="space-y-6">
      {bannerError !== null && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
          {bannerError}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <ProjectSidebar
          projects={projects}
          loading={loadingList}
          selectedId={selectedProject?.id ?? null}
          onCreate={() => {
            setShowCreateModal(true);
          }}
          onSelect={(projectId) => {
            void handleSelectProject(projectId);
          }}
          onDelete={(project) => {
            void handleDeleteProject(project);
          }}
        />

        <div className="lg:col-span-8 space-y-6">
          {selectedProject !== null ? (
            <>
              <ProjectMediaInspector
                project={selectedProject}
                lastScan={lastScan}
                isScanning={isScanning}
                isUpdatingMode={isUpdatingMode}
                isPickingFolder={isPickingFolder}
                onScanFolder={() => {
                  void runScanForProject(selectedProject.id);
                }}
                onSwitchMode={(mode) => {
                  void handleSwitchVisualMode(mode);
                }}
                onBrowseSourceFolder={() => {
                  void handleChangeSourceFolder();
                }}
              />
              <PlaylistPanel
                projectId={selectedProject.id}
                visualMode={selectedProject.visual_mode}
                projectVisualConfig={selectedProject.visual_config}
                audioCount={selectedProject.audio_count}
                refreshToken={lastScan?.project_id === selectedProject.id ? lastScan.scanned_at : selectedProject.updated_at}
                onVariationsChanged={() => {
                  void reloadProjectList();
                }}
              />
              <AudioConfigPanel
                project={selectedProject}
                onUpdated={(updated) => {
                  setSelectedProject(updated);
                }}
              />
              <VisualConfigPanel
                project={selectedProject}
                onUpdated={(updated) => {
                  setSelectedProject(updated);
                }}
              />
              <PreviewPlayer
                projectId={selectedProject.id}
                activeStackId={selectedProject.active_stack_id}
              />
            </>
          ) : (
            <div className="flex h-full min-h-72 flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center">
              <FolderKanban className="h-8 w-8 text-slate-600" />
              <p className="mt-3 text-sm font-medium text-slate-300">
                Pilih atau buat project untuk memindai aset audio &amp; visual
              </p>
              <p className="mt-1 max-w-md text-xs text-slate-500">
                Setiap project menyimpan folder sumber, mode visual aktif (Video atau Gambar), dan
                metadata durasi/resolusi FFprobe di SQLite lokal.
              </p>
            </div>
          )}
        </div>
      </div>

      {showCreateModal && (
        <CreateProjectModal
          onClose={() => {
            setShowCreateModal(false);
          }}
          onCreated={handleProjectCreated}
        />
      )}
    </div>
  );
}
