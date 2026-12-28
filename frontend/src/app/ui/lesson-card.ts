import { Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import { ClockPipe } from '../core/format';
import { Lesson } from '../core/models';

@Component({
  selector: 'app-lesson-card',
  imports: [RouterLink, ClockPipe],
  template: `
    @let l = lesson();
    <a [routerLink]="['/watch', l.id]" [title]="l.title" class="group block">
      <div class="relative aspect-video overflow-hidden rounded bg-zinc-800">
        <img [src]="'/api/lessons/' + l.id + '/thumb'" alt="" loading="lazy"
             class="size-full object-cover transition duration-300 group-hover:scale-105 group-hover:brightness-75" />
        <span aria-hidden="true" class="absolute inset-0 grid place-items-center text-4xl opacity-0 transition-opacity group-hover:opacity-100">▶</span>
        @if (l.completed) {
          <span class="absolute top-2 right-2 grid size-6 place-items-center rounded-full bg-green-600 text-xs font-bold" aria-label="Concluída">✓</span>
        }
        @if (l.offline) {
          <span class="absolute top-2 left-2 rounded bg-black/70 px-1.5 py-0.5 text-xs">Offline</span>
        }
        @if (l.duration) {
          <span class="absolute right-2 bottom-2 rounded bg-black/80 px-1.5 py-0.5 text-xs tabular-nums">{{ l.duration | clock }}</span>
        }
        @if (l.percent > 0 && !l.completed) {
          <div class="absolute inset-x-0 bottom-0 h-1 bg-zinc-600"><div class="h-full bg-brand" [style.width.%]="l.percent"></div></div>
        }
      </div>
      <p class="mt-2 line-clamp-2 text-sm font-medium text-zinc-200 group-hover:text-white">{{ l.title }}</p>
      @if (showModule()) {
        <p class="truncate text-xs text-zinc-400">{{ l.module_name }}</p>
      } @else if (l.submodule_name) {
        <p class="truncate text-xs text-zinc-400">{{ l.submodule_name }}</p>
      }
    </a>
  `,
})
export class LessonCard {
  readonly lesson = input.required<Lesson>();
  readonly showModule = input(false);
}
