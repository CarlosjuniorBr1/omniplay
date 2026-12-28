import { Component, DestroyRef, ElementRef, computed, effect, inject, input, signal, untracked, viewChild } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router, RouterLink } from '@angular/router';
import { ClockPipe, errorText } from '../core/format';
import { LessonDetail } from '../core/models';
import { Store } from '../core/store';
import { DownloadButton } from '../ui/download-button';
import { Materials } from '../ui/materials';

const SPEEDS = [1, 1.25, 1.5, 1.75, 2];
const SPEED_KEY = 'player.speed';
const VOLUME_KEY = 'player.volume';
const SAVE_EVERY_MS = 10_000;
const HIDE_CONTROLS_MS = 3000;

@Component({
  imports: [RouterLink, ClockPipe, DownloadButton, Materials],
  host: {
    '(document:keydown)': 'onKey($event)',
    '(document:fullscreenchange)': 'onFullscreenChange()',
    '(window:pagehide)': 'save()',
  },
  template: `
    @if (error(); as e) {
      <p class="px-4 py-24 text-center text-zinc-400">{{ e }}</p>
    }
    @if (lesson(); as l) {
      <div class="flex flex-col lg:flex-row">
        <div class="min-w-0 flex-1">
          <div #stage class="relative flex aspect-video max-h-[calc(100vh-4rem)] w-full items-center justify-center overflow-hidden bg-black"
               [class.cursor-none]="!controls()" (pointermove)="wake()">
            <video #video class="size-full" preload="metadata" playsinline [src]="'/api/lessons/' + l.id + '/stream'"
                   (click)="toggle()" (dblclick)="fullscreen()"
                   (loadedmetadata)="onMetadata()" (timeupdate)="onTime()" (progress)="onBuffer()"
                   (play)="playing.set(true); wake()" (pause)="onPause()"
                   (waiting)="waiting.set(true)" (playing)="waiting.set(false)" (canplay)="waiting.set(false)"
                   (ended)="onEnded()" (error)="onVideoError()"></video>

            @if (waiting() && !videoError()) {
              <div class="pointer-events-none absolute size-12 animate-spin rounded-full border-4 border-zinc-500 border-t-brand" role="status" aria-label="Carregando"></div>
            }

            @if (videoError(); as e) {
              <div class="absolute inset-0 grid place-content-center gap-4 bg-black/90 p-6 text-center">
                <p class="max-w-md">{{ e }}</p>
                <button type="button" class="btn mx-auto bg-brand hover:bg-red-700" (click)="retry()">Tentar de novo</button>
              </div>
            }

            @if (countdown() !== null && l.next) {
              <div class="absolute inset-0 z-10 grid place-content-center gap-4 bg-black/85 p-6 text-center">
                <p class="text-zinc-300 tabular-nums">Próxima aula em {{ countdown() }}s</p>
                <p class="max-w-lg text-xl font-bold">{{ l.next.title }}</p>
                <div class="flex justify-center gap-3">
                  <button type="button" class="btn bg-white text-black hover:bg-zinc-300" (click)="goNext()">▶ Assistir agora</button>
                  <button type="button" class="btn bg-zinc-700 hover:bg-zinc-600" (click)="cancelCountdown()">Cancelar</button>
                </div>
              </div>
            }

            <div class="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/90 to-transparent px-4 pt-10 pb-3 transition-opacity focus-within:opacity-100"
                 [class.opacity-0]="!controls()">
              <div class="relative mb-2 flex h-4 items-center">
                <div class="pointer-events-none absolute inset-x-0 h-1 bg-zinc-600">
                  <div class="absolute h-full bg-zinc-400" [style.width.%]="buffered()"></div>
                  <div class="absolute h-full bg-brand" [style.width.%]="duration() ? (time() / duration()) * 100 : 0"></div>
                </div>
                <input type="range" min="0" step="any" aria-label="Posição do vídeo" class="seek absolute inset-x-0 w-full"
                       [max]="duration() || 0" [value]="time()" [attr.aria-valuetext]="time() | clock"
                       (input)="seekTo($any($event.target).valueAsNumber)" (change)="$any($event.target).blur()" />
              </div>
              <div class="flex items-center gap-1 text-sm sm:gap-2">
                <button type="button" class="ctl" (click)="toggle()" [attr.aria-label]="playing() ? 'Pausar' : 'Tocar'">
                  <svg viewBox="0 0 24 24" class="size-6 fill-current"><path [attr.d]="playing() ? 'M6 5h4v14H6zM14 5h4v14h-4z' : 'M7 4v16l13-8z'" /></svg>
                </button>
                <button type="button" class="ctl" (click)="skip(-10)" title="Voltar 10s (←)">−10s</button>
                <button type="button" class="ctl" (click)="skip(10)" title="Avançar 10s (→)">+10s</button>
                @if (l.next) { <button type="button" class="ctl max-sm:!hidden" (click)="goNext()" title="Próxima aula (N)">Próxima</button> }
                <span class="ml-1 whitespace-nowrap tabular-nums">{{ time() | clock }} / {{ duration() | clock }}</span>
                <label class="ml-auto hidden items-center gap-2 sm:flex">Volume
                  <input type="range" min="0" max="1" step="0.05" class="w-20 accent-brand" [value]="volume()"
                         (input)="setVolume($any($event.target).valueAsNumber)" (change)="$any($event.target).blur()" />
                </label>
                <select aria-label="Velocidade" class="ml-auto rounded bg-transparent py-1 sm:ml-0" (change)="setSpeed(+$any($event.target).value); $any($event.target).blur()">
                  @for (s of speeds; track s) { <option class="bg-panel" [value]="s" [selected]="s === speed()">{{ s }}x</option> }
                </select>
                <button type="button" class="ctl" (click)="fullscreen()" title="Tela cheia (F)" [attr.aria-label]="isFullscreen() ? 'Sair da tela cheia' : 'Tela cheia'">
                  <svg viewBox="0 0 24 24" class="size-6 fill-none stroke-current stroke-2"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" /></svg>
                </button>
              </div>
            </div>
          </div>

          <div class="space-y-6 px-4 py-6 sm:px-8">
            <div>
              <p class="mb-1 text-sm text-zinc-400">
                <a [routerLink]="['/module', l.module_number]" class="hover:text-white hover:underline">{{ l.module_name }}</a>
                @if (l.submodule_name) { <span> › {{ l.submodule_name }}</span> }
              </p>
              <h1 class="text-2xl font-bold text-balance">{{ l.title }}</h1>
            </div>
            <div class="flex flex-wrap items-center gap-3">
              @if (l.previous; as p) { <a [routerLink]="['/watch', p.id]" [title]="p.title" class="btn bg-zinc-800 hover:bg-zinc-700">← Anterior</a> }
              @if (l.next; as n) { <a [routerLink]="['/watch', n.id]" [title]="n.title" class="btn bg-zinc-800 hover:bg-zinc-700">Próxima →</a> }
              <button type="button" class="btn" [class]="l.completed ? 'bg-green-700 hover:bg-green-800' : 'bg-zinc-800 hover:bg-zinc-700'"
                      [attr.aria-pressed]="l.completed" (click)="toggleCompleted(l)">
                {{ l.completed ? '✓ Concluída' : 'Marcar como concluída' }}
              </button>
              <app-download-button [lesson]="l" />
            </div>
            @if (l.materials.length) { <app-materials [materials]="l.materials" /> }
          </div>
        </div>

        <aside class="shrink-0 border-zinc-800 lg:max-h-[calc(100vh-4rem)] lg:w-96 lg:overflow-y-auto lg:border-l">
          <h2 class="bg-surface px-4 py-3 font-bold lg:sticky lg:top-0">{{ l.submodule_name ?? l.module_name }}</h2>
          <ol>
            @for (s of l.siblings; track s.id) {
              <li>
                <a [routerLink]="['/watch', s.id]" [attr.aria-current]="s.id === l.id ? 'true' : null"
                   class="flex items-start gap-3 px-4 py-3 text-sm hover:bg-zinc-800" [class.bg-panel]="s.id === l.id">
                  <span class="w-5 shrink-0 text-right tabular-nums" [class]="s.completed ? 'text-green-500' : 'text-zinc-400'">{{ s.completed ? '✓' : (s.number ?? '•') }}</span>
                  <span class="min-w-0 flex-1" [class.font-bold]="s.id === l.id">{{ s.title }}</span>
                  <span class="text-zinc-400 tabular-nums">{{ s.duration ? (s.duration | clock) : '' }}</span>
                </a>
              </li>
            }
          </ol>
        </aside>
      </div>
    }
  `,
  styles: `
    .ctl { display: inline-flex; align-items: center; border-radius: 4px; padding: 6px 8px; white-space: nowrap; }
    .ctl:hover { background: rgb(255 255 255 / 0.15); }
    .seek { appearance: none; background: transparent; height: 100%; cursor: pointer; }
    .seek::-webkit-slider-thumb { appearance: none; width: 14px; height: 14px; border-radius: 50%; background: #e50914; }
    .seek::-moz-range-thumb { width: 14px; height: 14px; border: 0; border-radius: 50%; background: #e50914; }
  `,
})
export class PlayerPage {
  readonly id = input.required<string>();

  private store = inject(Store);
  private router = inject(Router);
  private title = inject(Title);
  private video = viewChild<ElementRef<HTMLVideoElement>>('video');
  private stage = viewChild<ElementRef<HTMLElement>>('stage');

  protected readonly speeds = SPEEDS;
  protected readonly lesson = signal<LessonDetail | null>(null);
  protected readonly error = signal<string | null>(null);
  protected readonly videoError = signal<string | null>(null);
  protected readonly playing = signal(false);
  protected readonly waiting = signal(true);
  protected readonly time = signal(0);
  protected readonly duration = signal(0);
  protected readonly buffered = signal(0);
  protected readonly speed = signal(readNumber(SPEED_KEY, 1));
  protected readonly volume = signal(Math.min(1, readNumber(VOLUME_KEY, 1)));
  protected readonly countdown = signal<number | null>(null);
  protected readonly isFullscreen = signal(false);
  private readonly active = signal(true);
  protected readonly controls = computed(() => this.active() || !this.playing());

  /** Só depois de retomar a posição; antes disso salvar gravaria 0 por cima do progresso. */
  private ready = false;
  private lastSave = 0;
  private savedPosition = -1;
  private hideTimer?: ReturnType<typeof setTimeout>;
  private countdownTimer?: ReturnType<typeof setInterval>;

  constructor() {
    effect(() => {
      const id = Number(this.id());
      untracked(() => void this.load(id));
    });
    inject(DestroyRef).onDestroy(() => {
      this.save();
      this.cancelCountdown();
      clearTimeout(this.hideTimer);
      this.title.setTitle('Course Player');
    });
  }

  private async load(id: number): Promise<void> {
    this.save(); // progresso da aula anterior
    this.ready = false;
    this.cancelCountdown();
    this.el?.pause();
    this.error.set(null);
    try {
      const lesson = await this.store.lesson(id);
      if (id !== Number(this.id())) return; // já navegou para outra
      this.videoError.set(null);
      this.waiting.set(true);
      this.time.set(lesson.position_seconds);
      this.duration.set(lesson.duration ?? 0);
      this.buffered.set(0);
      this.savedPosition = -1;
      this.lesson.set(lesson);
      this.title.setTitle(lesson.title);
    } catch (e) {
      this.lesson.set(null);
      this.error.set(errorText(e));
    }
  }

  private get el(): HTMLVideoElement | undefined {
    return this.video()?.nativeElement;
  }

  // ------------------------------------------------------- eventos do vídeo
  protected onMetadata(): void {
    const v = this.el!;
    const l = this.lesson()!;
    if (Number.isFinite(v.duration)) this.duration.set(v.duration);
    v.playbackRate = this.speed();
    v.volume = this.volume();
    // Perto do fim, recomeça do início em vez de abrir já nos créditos.
    if (l.position_seconds > 0 && l.position_seconds < this.duration() * 0.95) v.currentTime = l.position_seconds;
    this.time.set(v.currentTime);
    this.savedPosition = v.currentTime;
    this.lastSave = Date.now();
    this.ready = true;
    v.play().catch(() => this.waiting.set(false)); // autoplay bloqueado: espera o clique
  }

  protected onTime(): void {
    if (!this.ready) return;
    this.time.set(this.el!.currentTime);
    if (Date.now() - this.lastSave >= SAVE_EVERY_MS) this.save();
  }

  protected onBuffer(): void {
    const v = this.el!;
    for (let i = 0; i < v.buffered.length; i++) {
      if (v.buffered.start(i) <= v.currentTime && v.currentTime <= v.buffered.end(i) && v.duration) {
        this.buffered.set((v.buffered.end(i) / v.duration) * 100);
      }
    }
  }

  protected onPause(): void {
    this.playing.set(false);
    this.save();
  }

  protected onEnded(): void {
    this.time.set(this.duration());
    this.save();
    if (!this.lesson()?.next) return;
    this.countdown.set(5);
    this.countdownTimer = setInterval(() => {
      const left = this.countdown()! - 1;
      if (left > 0) this.countdown.set(left);
      else this.goNext();
    }, 1000);
  }

  protected async onVideoError(): Promise<void> {
    const l = this.lesson();
    if (!l) return;
    let text = 'O navegador não conseguiu tocar este vídeo. O formato pode não ser suportado.';
    try {
      const r = await fetch(`/api/lessons/${l.id}/stream`, { headers: { Range: 'bytes=0-0' } });
      if (!r.ok) text = (await r.json()).detail ?? text;
    } catch {
      text = 'Sem conexão com o servidor local. Ele está rodando?';
    }
    if (this.lesson()?.id === l.id) this.videoError.set(text);
  }

  protected retry(): void {
    this.lesson.update((l) => l && { ...l, position_seconds: this.time() });
    this.ready = false;
    this.videoError.set(null);
    this.waiting.set(true);
    this.el?.load();
  }

  // --------------------------------------------------------------- comandos
  protected toggle(): void {
    const v = this.el;
    if (!v) return;
    this.cancelCountdown();
    if (v.paused) v.play().catch(() => undefined);
    else v.pause();
  }

  protected seekTo(t: number): void {
    const v = this.el;
    if (!v || !this.ready) return;
    this.cancelCountdown();
    v.currentTime = Math.min(Math.max(0, t), this.duration());
    this.time.set(v.currentTime);
  }

  protected skip(delta: number): void {
    this.seekTo(this.time() + delta);
    this.wake();
  }

  protected setSpeed(s: number): void {
    this.speed.set(s);
    localStorage.setItem(SPEED_KEY, String(s));
    if (this.el) this.el.playbackRate = s;
  }

  protected setVolume(n: number): void {
    this.volume.set(n);
    localStorage.setItem(VOLUME_KEY, String(n));
    if (this.el) this.el.volume = n;
  }

  protected fullscreen(): void {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void this.stage()?.nativeElement.requestFullscreen();
  }

  protected onFullscreenChange(): void {
    this.isFullscreen.set(!!document.fullscreenElement);
  }

  protected goNext(): void {
    this.cancelCountdown();
    const next = this.lesson()?.next;
    if (next) void this.router.navigate(['/watch', next.id]);
  }

  protected cancelCountdown(): void {
    clearInterval(this.countdownTimer);
    this.countdown.set(null);
  }

  protected wake(): void {
    this.active.set(true);
    clearTimeout(this.hideTimer);
    this.hideTimer = setTimeout(() => this.active.set(false), HIDE_CONTROLS_MS);
  }

  protected async toggleCompleted(l: LessonDetail): Promise<void> {
    const completed = !l.completed;
    if (!(await this.store.setCompleted(l.id, completed))) return;
    this.showCompleted(l.id, completed);
  }

  private showCompleted(id: number, completed: boolean): void {
    this.lesson.update((cur) => {
      if (cur?.id !== id) return cur;
      return { ...cur, completed, siblings: cur.siblings.map((s) => (s.id === id ? { ...s, completed } : s)) };
    });
  }

  protected onKey(e: KeyboardEvent): void {
    if (e.ctrlKey || e.metaKey || e.altKey || !this.lesson()) return;
    const target = e.target as HTMLElement;
    if (target.matches('input:not([type=range]), textarea, select')) return;
    const onControl = target.closest('button, a');
    switch (e.key) {
      case ' ':
        if (onControl) return; // espaço aciona o botão focado
        this.toggle();
        break;
      case 'ArrowLeft': this.skip(-10); break;
      case 'ArrowRight': this.skip(10); break;
      case 'f': case 'F': this.fullscreen(); break;
      case 'n': case 'N': this.goNext(); break;
      default: return;
    }
    this.wake();
    e.preventDefault();
  }

  protected save(): void {
    const l = this.lesson();
    const position = this.time();
    if (!l || !this.ready || position === this.savedPosition) return;
    this.lastSave = Date.now();
    this.savedPosition = position;
    this.store.saveProgress(l.id, position, this.duration() || null);
    // Mesma regra do backend: 90% conta como concluída.
    if (!l.completed && this.duration() && position / this.duration() >= 0.9) this.showCompleted(l.id, true);
  }
}

function readNumber(key: string, fallback: number): number {
  const raw = localStorage.getItem(key);
  const n = raw === null ? NaN : Number(raw);
  return Number.isFinite(n) && n >= 0 ? n : fallback;
}
