import { Component, computed, inject, input } from '@angular/core';
import { Lesson } from '../core/models';
import { Store } from '../core/store';

@Component({
  selector: 'app-download-button',
  template: `
    <button type="button" (click)="act()" [title]="state().hint"
            class="rounded border border-zinc-600 px-2.5 py-1 text-xs whitespace-nowrap text-zinc-300 tabular-nums hover:border-white hover:text-white">
      {{ state().label }}
    </button>
  `,
})
export class DownloadButton {
  private store = inject(Store);
  readonly lesson = input.required<Lesson>();

  protected readonly state = computed(() => {
    const job = this.store.job(this.lesson().id);
    if (job?.state === 'queued') return { label: 'Na fila ✕', hint: 'Cancelar download', remove: true };
    if (job?.state === 'downloading') return { label: `${job.percent}% ✕`, hint: 'Cancelar download', remove: true };
    if (job?.state === 'error') return { label: 'Tentar de novo', hint: job.error ?? 'Falha no download', remove: false };
    if (job?.state === 'done' || this.lesson().offline)
      return { label: 'Remover offline', hint: 'Apagar o arquivo deste computador', remove: true };
    return { label: 'Baixar', hint: 'Baixar para assistir offline', remove: false };
  });

  protected act(): void {
    const id = this.lesson().id;
    void (this.state().remove ? this.store.removeDownload(id) : this.store.downloadLesson(id));
  }
}
