import { Component, input } from '@angular/core';
import { BytesPipe } from '../core/format';
import { Material } from '../core/models';

@Component({
  selector: 'app-materials',
  imports: [BytesPipe],
  template: `
    <h2 class="mb-2 text-lg font-bold">Materiais</h2>
    <ul class="flex flex-wrap gap-2">
      @for (m of materials(); track m.id) {
        <li>
          <a [href]="'/api/materials/' + m.id + '/download'" download class="btn bg-zinc-800 hover:bg-zinc-700">
            {{ m.file_name }} <span class="font-normal text-zinc-400">{{ m.size | bytes }}</span>
          </a>
        </li>
      }
    </ul>
  `,
})
export class Materials {
  readonly materials = input.required<Material[]>();
}
