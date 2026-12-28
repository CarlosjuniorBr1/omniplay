import { Component, ElementRef, input, viewChild } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Lesson } from '../core/models';
import { LessonCard } from './lesson-card';

/** Fileira horizontal com setas. */
@Component({
  selector: 'app-lesson-row',
  imports: [LessonCard, RouterLink],
  template: `
    <section class="group/row">
      <div class="mb-3 flex items-baseline gap-3 px-4 sm:px-12">
        <h2 class="text-lg font-bold sm:text-xl">
          @if (link(); as to) { <a [routerLink]="to" class="hover:underline">{{ heading() }}</a> } @else { {{ heading() }} }
        </h2>
        @if (note()) { <span class="text-sm text-zinc-400">{{ note() }}</span> }
      </div>
      <div class="relative">
        <button type="button" (click)="scroll(-1)" aria-label="Voltar na fileira" [class]="arrow + ' left-0'">‹</button>
        <div #track class="no-scrollbar flex snap-x scroll-px-4 gap-3 overflow-x-auto px-4 sm:scroll-px-12 sm:px-12">
          @for (l of lessons(); track l.id) {
            <app-lesson-card class="w-56 shrink-0 snap-start sm:w-64" [lesson]="l" [showModule]="showModule()" />
          }
        </div>
        <button type="button" (click)="scroll(1)" aria-label="Avançar na fileira" [class]="arrow + ' right-0'">›</button>
      </div>
    </section>
  `,
})
export class LessonRow {
  readonly heading = input.required<string>();
  readonly lessons = input.required<Lesson[]>();
  readonly note = input('');
  readonly link = input<unknown[] | null>(null);
  readonly showModule = input(false);

  protected readonly arrow =
    'absolute top-0 z-10 hidden h-36 w-10 place-items-center bg-black/60 text-4xl opacity-0 transition-opacity ' +
    'group-hover/row:opacity-100 focus-visible:opacity-100 hover:bg-black/80 sm:grid';
  private track = viewChild.required<ElementRef<HTMLElement>>('track');

  protected scroll(dir: number): void {
    const el = this.track().nativeElement;
    el.scrollBy({ left: dir * el.clientWidth * 0.85, behavior: 'smooth' });
  }
}
