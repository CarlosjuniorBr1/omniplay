export interface Lesson {
  id: number;
  hashtag: string | null;
  number: number | null;
  title: string;
  duration: number | null;
  size: number | null;
  module_number: number;
  module_name: string;
  submodule_name: string | null;
  position_seconds: number;
  completed: boolean;
  percent: number;
  offline: boolean;
}

export interface Material {
  id: number;
  file_name: string;
  size: number | null;
  mime_type: string | null;
}

export interface LessonDetail extends Lesson {
  previous: Lesson | null;
  next: Lesson | null;
  siblings: Lesson[];
  materials: Material[];
}

export interface Submodule {
  id: number | null;
  number: number | null;
  name: string | null;
  lessons: Lesson[];
}

export interface Module {
  number: number;
  name: string;
  lessons_total: number;
  lessons_completed: number;
  percent: number;
  duration: number;
  submodules: Submodule[];
  materials: Material[];
}

export interface SyncStatus {
  phase: 'idle' | 'starting' | 'collecting' | 'indexing' | 'thumbs' | 'done' | 'error';
  processed?: number;
  total?: number | null;
  thumbs_done?: number;
  thumbs_total?: number;
  flood_wait_until?: number;
  error?: string;
  result?: { report: { lessons_created: number; lessons_updated: number } };
}

export interface DownloadJob {
  lesson_id: number;
  title: string;
  state: 'queued' | 'downloading' | 'done' | 'error';
  percent: number;
  error: string | null;
}

export interface Downloads {
  items: DownloadJob[];
  used_bytes: number;
  limit_bytes: number;
}
