import { Component, inject, input, resource } from '@angular/core';
import { errorText } from '../core/format';
import { Store } from '../core/store';
import { LessonCard } from '../ui/lesson-card';

@Component({
  imports: [LessonCard],
  template: `
    <div class="px-4 py-8 sm:px-12">
      <h1 class="mb-6 text-2xl font-bold">Resultados para “{{ q() }}”</h1>
      @if (results.error(); as e) {
        <p class="text-zinc-400">{{ message(e) }}</p>
      } @else if (results.hasValue()) {
        <div class="grid grid-cols-2 gap-x-3 gap-y-6 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
          @for (l of results.value(); track l.id) {
            <app-lesson-card [lesson]="l" [showModule]="true" />
          } @empty {
            <p class="col-span-full text-zinc-400">Nenhuma aula com esse título. Tente menos palavras.</p>
          }
        </div>
      }
    </div>
  `,
})
export class SearchPage {
  private store = inject(Store);
  readonly q = input('');
  protected readonly results = resource({
    params: () => this.q() || undefined,
    loader: ({ params }) => this.store.search(params),
  });
  protected readonly message = errorText;
}
