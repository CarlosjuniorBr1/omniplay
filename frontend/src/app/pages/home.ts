import { Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { ClockPipe } from '../core/format';
import { Module } from '../core/models';
import { Store } from '../core/store';
import { LessonRow } from '../ui/lesson-row';

@Component({
  imports: [RouterLink, LessonRow, ClockPipe],
  template: `
    @if (store.loadError(); as err) {
      <div class="mx-auto max-w-lg px-4 py-24 text-center">
        <h1 class="mb-2 text-2xl font-bold">Não foi possível carregar o curso</h1>
        <p class="mb-6 text-zinc-400">{{ err }}</p>
        <button type="button" class="btn bg-brand hover:bg-red-700" (click)="store.refresh()">Tentar de novo</button>
      </div>
    } @else if (store.loaded() && !hero()) {
      <div class="mx-auto max-w-lg px-4 py-24 text-center">
        <h1 class="mb-2 text-2xl font-bold">Nenhuma aula por aqui ainda</h1>
        <p class="mb-6 text-zinc-400">Sincronize o canal para montar a lista de módulos e aulas.</p>
        <button type="button" class="btn bg-brand hover:bg-red-700" [disabled]="store.syncing()" (click)="store.startSync()">Sincronizar canal</button>
      </div>
    } @else {
      @if (hero(); as h) {
        <section class="relative mb-10 overflow-hidden">
          <img [src]="'/api/lessons/' + h.id + '/thumb'" alt="" class="absolute inset-0 size-full scale-110 object-cover opacity-40 blur-xl" />
          <div class="absolute inset-0 bg-gradient-to-t from-surface to-transparent"></div>
          <div class="relative flex flex-col gap-8 px-4 py-10 sm:px-12 md:flex-row md:items-center md:py-14">
            <div class="flex-1">
              <p class="mb-2 text-sm text-zinc-300">{{ h.module_name }}</p>
              <h1 class="mb-5 max-w-2xl text-3xl font-black text-balance sm:text-4xl">{{ h.title }}</h1>
              @if (h.position_seconds > 0 && h.duration) {
                <div class="mb-5 flex max-w-md items-center gap-3 text-sm text-zinc-300 tabular-nums">
                  <div class="h-1 flex-1 bg-zinc-600"><div class="h-full bg-brand" [style.width.%]="h.percent"></div></div>
                  {{ h.position_seconds | clock }} de {{ h.duration | clock }}
                </div>
              }
              <div class="flex flex-wrap gap-3">
                <a [routerLink]="['/watch', h.id]" class="btn bg-white px-6 text-base text-black hover:bg-zinc-300">▶ {{ h.position_seconds > 0 ? 'Continuar' : 'Assistir' }}</a>
                <a [routerLink]="['/module', h.module_number]" class="btn bg-zinc-600/70 px-6 text-base hover:bg-zinc-600">Ver módulo</a>
              </div>
            </div>
            <img [src]="'/api/lessons/' + h.id + '/thumb'" alt="" class="hidden aspect-video w-96 rounded object-cover shadow-2xl md:block" />
          </div>
        </section>
      }
      <div class="flex flex-col gap-10 pb-16">
        @if (store.continueWatching().length) {
          <app-lesson-row class="min-w-0" heading="Continuar assistindo" [lessons]="store.continueWatching()" [showModule]="true" />
        }
        @for (m of store.modules(); track m.number) {
          @if (m.lessons_total) {
            <app-lesson-row class="min-w-0" [heading]="m.name" [link]="['/module', m.number]" [note]="note(m)" [lessons]="lessons().get(m.number)!" />
          } @else {
            <p class="px-4 text-zinc-400 sm:px-12">
              <a [routerLink]="['/module', m.number]" class="text-lg font-bold text-zinc-100 hover:underline sm:text-xl">{{ m.name }}</a>
              <span class="ml-3 text-sm">Nenhum vídeo encontrado no canal</span>
            </p>
          }
        }
      </div>
    }
  `,
})
export class HomePage {
  protected readonly store = inject(Store);

  protected readonly lessons = computed(
    () => new Map(this.store.modules().map((m) => [m.number, m.submodules.flatMap((s) => s.lessons)])),
  );

  /** A última em andamento; senão, a primeira ainda não concluída. */
  protected readonly hero = computed(() => {
    const all = [...this.lessons().values()].flat();
    return this.store.continueWatching()[0] ?? all.find((l) => !l.completed) ?? all[0];
  });

  constructor() {
    void this.store.refresh();
  }

  protected note(m: Module): string {
    return `${m.lessons_completed} de ${m.lessons_total} concluídas`;
  }
}
