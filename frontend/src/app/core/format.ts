import { HttpErrorResponse } from '@angular/common/http';
import { Pipe, PipeTransform } from '@angular/core';

/** 3725 -> "1:02:05" */
export function clock(seconds: number | null | undefined): string {
  const t = Math.max(0, Math.floor(seconds || 0));
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const s = String(t % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
}

@Pipe({ name: 'clock' })
export class ClockPipe implements PipeTransform {
  transform = clock;
}

/** 3725 -> "1h 2min" */
@Pipe({ name: 'span' })
export class SpanPipe implements PipeTransform {
  transform(seconds: number | null | undefined): string {
    if (!seconds) return '';
    const min = Math.max(1, Math.round(seconds / 60));
    const h = Math.floor(min / 60);
    return h ? `${h}h${min % 60 ? ` ${min % 60}min` : ''}` : `${min}min`;
  }
}

@Pipe({ name: 'bytes' })
export class BytesPipe implements PipeTransform {
  transform(n: number | null | undefined): string {
    if (!n) return '';
    const mb = n / 1024 ** 2;
    return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : mb >= 1 ? `${Math.round(mb)} MB` : `${Math.ceil(n / 1024)} KB`;
  }
}

export function errorText(e: unknown): string {
  if (e instanceof HttpErrorResponse) {
    if (e.status === 0) return 'Sem conexão com o servidor local. Ele está rodando?';
    if (typeof e.error?.detail === 'string') return e.error.detail;
    return `Erro ${e.status} no servidor.`;
  }
  return e instanceof Error ? e.message : String(e);
}
