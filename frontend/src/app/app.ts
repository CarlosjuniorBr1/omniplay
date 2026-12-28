import { Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';
import { Store } from './core/store';

@Component({
  imports: [RouterOutlet, RouterLink],
  selector: 'app-root',
  template: `
    <header class="sticky top-0 z-30 flex flex-wrap items-center gap-x-4 gap-y-2 bg-surface/95 px-4 py-3 sm:px-12">
      <a routerLink="/" class="text-xl font-black tracking-tight text-brand">COURSE PLAYER</a>
      <form role="search" class="order-last w-full sm:order-none sm:ml-auto sm:w-72" (submit)="$event.preventDefault()">
        <input #box type="search" placeholder="Buscar aula…" aria-label="Buscar aula" autocomplete="off"
               [value]="query()" (input)="search(box.value)"
               class="w-full rounded border border-zinc-600 bg-black/60 px-3 py-1.5 text-sm placeholder:text-zinc-400 focus:border-white" />
      </form>
      @if (store.activeDownloads().length; as n) {
        <span class="text-sm text-zinc-300 tabular-nums">↓ {{ n }} na fila</span>
      }
      <button type="button" class="btn ml-auto bg-zinc-800 tabular-nums hover:bg-zinc-700 sm:ml-0"
              [disabled]="store.syncing()" (click)="store.startSync()">
        {{ syncLabel() }}
      </button>
      @if (store.syncing()) {
        <div class="absolute inset-x-0 bottom-0 h-0.5 overflow-hidden bg-zinc-800" role="progressbar" aria-label="Sincronização">
          <div class="h-full bg-brand transition-[width]" [class.animate-pulse]="syncPercent() === null"
               [style.width.%]="syncPercent() ?? 100"></div>
        </div>
      }
    </header>

    <main><router-outlet /></main>

    <div aria-live="polite">
      @if (store.toast(); as t) {
        <div class="fixed bottom-6 left-1/2 z-50 flex w-max max-w-[90vw] -translate-x-1/2 items-start gap-4 rounded bg-zinc-100 px-4 py-3 text-sm text-zinc-900 shadow-xl">
          {{ t }}
          <button type="button" aria-label="Fechar aviso" (click)="store.toast.set(null)">✕</button>
        </div>
      }
    </div>
  `,
})
export class App {
  protected readonly store = inject(Store);
  private router = inject(Router);
  private searchTimer?: ReturnType<typeof setTimeout>;

  private url = toSignal(
    this.router.events.pipe(filter((e) => e instanceof NavigationEnd), map((e) => e.urlAfterRedirects)),
    { initialValue: '/' },
  );
  protected readonly query = signal('');

  protected readonly syncPercent = computed(() => {
    const s = this.store.sync();
    const [done, total] = s.phase === 'thumbs' ? [s.thumbs_done, s.thumbs_total] : [s.processed, s.total];
    return total ? Math.min(100, Math.round(((done ?? 0) / total) * 100)) : null;
  });

  protected readonly syncLabel = computed(() => {
    const s = this.store.sync();
    if (s.flood_wait_until) return `Telegram pediu ${s.flood_wait_until}s de espera…`;
    switch (s.phase) {
      case 'starting': return 'Iniciando…';
      case 'collecting': return `Lendo mensagens: ${s.processed ?? 0}${s.total ? '/' + s.total : ''}`;
      case 'indexing': return 'Organizando aulas…';
      case 'thumbs': return `Miniaturas: ${s.thumbs_done}/${s.thumbs_total}`;
      default: return 'Sincronizar canal';
    }
  });

  constructor() {
    void this.store.pollSync();
    void this.store.pollDownloads();
    // Recarregar /search?q=... mantém o texto; sair da busca limpa o campo.
    this.router.events.pipe(filter((e) => e instanceof NavigationEnd)).subscribe((e) => {
      const tree = this.router.parseUrl(e.urlAfterRedirects);
      const q = e.urlAfterRedirects.startsWith('/search') ? (tree.queryParams['q'] ?? '') : '';
      if (q.trim() !== this.query().trim()) this.query.set(q);
    });
  }

  protected search(text: string): void {
    this.query.set(text);
    clearTimeout(this.searchTimer);
    this.searchTimer = setTimeout(() => {
      const q = text.trim();
      const onSearch = this.url().startsWith('/search');
      if (q) void this.router.navigate(['/search'], { queryParams: { q }, replaceUrl: onSearch });
      else if (onSearch) void this.router.navigate(['/']);
    }, 250);
  }
}
