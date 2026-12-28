import { Component, computed, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BytesPipe, ClockPipe, SpanPipe } from '../core/format';
import { Lesson } from '../core/models';
import { Store } from '../core/store';
import { DownloadButton } from '../ui/download-button';
import { Materials } from '../ui/materials';

@Component({
  imports: [RouterLink, ClockPipe, SpanPipe, BytesPipe, DownloadButton, Materials],
  template: `
    <div class="mx-auto max-w-5xl px-4 py-8">
      @if (module(); as m) {
        <h1 class="mb-3 text-3xl font-black text-balance">{{ m.name }}</h1>
        <div class="mb-8 flex flex-wrap items-center gap-4 text-sm text-zinc-300">
          <span>{{ m.lessons_completed }} de {{ m.lessons_total }} aulas concluídas ({{ m.percent }}%)</span>
          @if (m.duration) { <span>{{ m.duration | span }}</span> }
          <div class="h-1 w-40 bg-zinc-700"><div class="h-full bg-brand" [style.width.%]="m.percent"></div></div>
          @if (pending().length) {
            <button type="button" class="btn ml-auto bg-zinc-800 hover:bg-zinc-700" (click)="downloadAll(m.number)">
              Baixar módulo ({{ pendingSize() | bytes }})
            </button>
          }
        </div>

        @for (s of m.submodules; track s.id) {
          <section class="mb-8">
            @if (s.name) { <h2 class="mb-2 text-lg font-bold">{{ s.name }}</h2> }
            <ul class="divide-y divide-zinc-800 border-y border-zinc-800">
              @for (l of s.lessons; track l.id) {
                <li class="flex items-center gap-3 py-3 hover:bg-panel sm:gap-4 sm:px-3">
                  <button type="button" (click)="store.setCompleted(l.id, !l.completed)"
                          [attr.aria-pressed]="l.completed" [attr.aria-label]="'Aula concluída: ' + l.title"
                          [title]="l.completed ? 'Desmarcar como concluída' : 'Marcar como concluída'"
                          class="grid size-7 shrink-0 place-items-center rounded-full border text-sm font-bold"
                          [class]="l.completed ? 'border-green-600 bg-green-600' : 'border-zinc-600 text-transparent hover:text-zinc-400'">✓</button>
                  <a [routerLink]="['/watch', l.id]" class="flex min-w-0 flex-1 items-center gap-4">
                    <span class="relative hidden aspect-video w-32 shrink-0 overflow-hidden rounded bg-zinc-800 sm:block">
                      <img [src]="'/api/lessons/' + l.id + '/thumb'" alt="" loading="lazy" class="size-full object-cover" />
                      @if (l.percent && !l.completed) {
                        <span class="absolute inset-x-0 bottom-0 h-1 bg-zinc-600"><span class="block h-full bg-brand" [style.width.%]="l.percent"></span></span>
                      }
                    </span>
                    <span class="min-w-0 flex-1">
                      <span class="line-clamp-2 font-medium">@if (l.number !== null) {{{ l.number }}. }{{ l.title }}</span>
                      <span class="text-sm text-zinc-400 tabular-nums">{{ l.duration ? (l.duration | clock) : '' }}</span>
                    </span>
                  </a>
                  <app-download-button [lesson]="l" />
                </li>
              }
            </ul>
          </section>
        } @empty {
          <p class="text-zinc-400">Este módulo está no índice, mas nenhum vídeo dele foi encontrado no canal.</p>
        }
        @if (m.materials.length) { <app-materials [materials]="m.materials" /> }
      } @else if (store.loaded()) {
        <p class="py-16 text-center text-zinc-400">{{ store.loadError() ?? 'Módulo não encontrado.' }}</p>
      }
    </div>
  `,
})
export class ModulePage {
  protected readonly store = inject(Store);
  readonly number = input.required<string>();

  protected readonly module = computed(() => this.store.modules().find((m) => m.number === Number(this.number())));
  protected readonly pending = computed<Lesson[]>(
    () => this.module()?.submodules.flatMap((s) => s.lessons).filter((l) => !l.offline) ?? [],
  );
  protected readonly pendingSize = computed(() => this.pending().reduce((sum, l) => sum + (l.size ?? 0), 0));

  constructor() {
    void this.store.refresh();
  }

  protected downloadAll(number: number): void {
    void this.store.downloadModule(number);
  }
}
