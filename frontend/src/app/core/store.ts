import { HttpClient } from '@angular/common/http';
import { Service, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { errorText } from './format';
import { DownloadJob, Downloads, Lesson, LessonDetail, Module, SyncStatus } from './models';

const SYNC_ACTIVE = ['starting', 'collecting', 'indexing', 'thumbs'];

/** Estado da aplicação: catálogo, sincronização e downloads. */
@Service()
export class Store {
  private http = inject(HttpClient);

  readonly modules = signal<Module[]>([]);
  readonly continueWatching = signal<Lesson[]>([]);
  readonly loaded = signal(false);
  readonly loadError = signal<string | null>(null);
  readonly toast = signal<string | null>(null);

  readonly sync = signal<SyncStatus>({ phase: 'idle' });
  readonly syncing = computed(() => SYNC_ACTIVE.includes(this.sync().phase));

  readonly downloads = signal<Downloads>({ items: [], used_bytes: 0, limit_bytes: 0 });
  readonly activeDownloads = computed(() => this.downloads().items.filter((j) => isActive(j)));
  private jobs = computed(() => new Map(this.downloads().items.map((j) => [j.lesson_id, j])));

  private pendingSave: Promise<unknown> = Promise.resolve();
  private syncTimer?: ReturnType<typeof setTimeout>;
  private downloadTimer?: ReturnType<typeof setTimeout>;
  private toastTimer?: ReturnType<typeof setTimeout>;

  // ---------------------------------------------------------------- catálogo
  async refresh(): Promise<void> {
    await this.pendingSave; // sair do player salva e recarrega quase ao mesmo tempo
    try {
      const [modules, cont] = await Promise.all([
        this.get<Module[]>('/api/modules'),
        this.get<Lesson[]>('/api/continue-watching'),
      ]);
      this.modules.set(modules);
      this.continueWatching.set(cont);
      this.loadError.set(null);
    } catch (e) {
      this.loadError.set(errorText(e));
    } finally {
      this.loaded.set(true);
    }
  }

  lesson(id: number): Promise<LessonDetail> {
    return this.get(`/api/lessons/${id}`);
  }

  search(q: string): Promise<Lesson[]> {
    return firstValueFrom(this.http.get<Lesson[]>('/api/search', { params: { q } }));
  }

  // --------------------------------------------------------------- progresso
  /** `keepalive` deixa o navegador terminar o envio mesmo com a aba fechando. */
  saveProgress(id: number, position: number, duration: number | null): void {
    this.pendingSave = fetch(`/api/lessons/${id}/progress`, {
      method: 'PUT',
      keepalive: true,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ position_seconds: position, duration }),
    }).catch(() => undefined); // o próximo salvamento tenta de novo
  }

  async setCompleted(id: number, completed: boolean): Promise<boolean> {
    return this.attempt(async () => {
      await firstValueFrom(this.http.put(`/api/lessons/${id}/completed`, { completed }));
      await this.refresh();
    });
  }

  // ----------------------------------------------------------- sincronização
  async startSync(): Promise<void> {
    await this.attempt(async () => {
      this.sync.set(await firstValueFrom(this.http.post<SyncStatus>('/api/sync', null)));
      this.sync.update((s) => (SYNC_ACTIVE.includes(s.phase) ? s : { phase: 'starting' }));
      this.syncTimer = setTimeout(() => this.pollSync(), 700);
    });
  }

  async pollSync(): Promise<void> {
    clearTimeout(this.syncTimer);
    const wasActive = this.syncing();
    try {
      this.sync.set(await this.get<SyncStatus>('/api/sync/status'));
    } catch (e) {
      this.sync.set({ phase: 'idle' });
      if (wasActive) this.notify(errorText(e));
      return;
    }
    const s = this.sync();
    if (this.syncing()) {
      this.syncTimer = setTimeout(() => this.pollSync(), 1000);
    } else if (wasActive) {
      const n = s.result?.report.lessons_created ?? 0;
      this.notify(s.phase === 'error' ? `Falha ao sincronizar: ${s.error}` : `Canal sincronizado: ${n} aula(s) nova(s).`);
      await this.refresh();
    }
  }

  // --------------------------------------------------------------- downloads
  job(id: number): DownloadJob | undefined {
    return this.jobs().get(id);
  }

  downloadLesson(id: number) {
    return this.downloadAction(this.http.post<Downloads>(`/api/lessons/${id}/download`, null));
  }

  downloadModule(number: number) {
    return this.downloadAction(this.http.post<Downloads>(`/api/modules/${number}/download`, null));
  }

  removeDownload(id: number) {
    return this.downloadAction(this.http.delete<Downloads>(`/api/lessons/${id}/download`));
  }

  private downloadAction(request: ReturnType<typeof this.http.post<Downloads>>) {
    return this.attempt(async () => {
      this.downloads.set(await firstValueFrom(request));
      await this.refresh();
      await this.pollDownloads();
    });
  }

  async pollDownloads(): Promise<void> {
    clearTimeout(this.downloadTimer);
    const before = this.activeDownloads().length;
    try {
      this.downloads.set(await this.get<Downloads>('/api/downloads'));
    } catch {
      /* servidor fora do ar: tenta de novo se havia algo ativo */
    }
    const active = this.activeDownloads().length;
    if (active < before) await this.refresh();
    if (active) this.downloadTimer = setTimeout(() => this.pollDownloads(), 1500);
  }

  // ------------------------------------------------------------------ outros
  notify(text: string): void {
    clearTimeout(this.toastTimer);
    this.toast.set(text);
    this.toastTimer = setTimeout(() => this.toast.set(null), 6000);
  }

  private async attempt(fn: () => Promise<void>): Promise<boolean> {
    try {
      await fn();
      return true;
    } catch (e) {
      this.notify(errorText(e));
      return false;
    }
  }

  private get<T>(url: string): Promise<T> {
    return firstValueFrom(this.http.get<T>(url));
  }
}

function isActive(j: DownloadJob): boolean {
  return j.state === 'queued' || j.state === 'downloading';
}
