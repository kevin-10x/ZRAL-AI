export type DiagramHistory<T> = { past: T[]; present: T; future: T[] };

export function createHistory<T>(present: T): DiagramHistory<T> {
  return { past: [], present, future: [] };
}

export function recordChange<T>(history: DiagramHistory<T>, next: T): DiagramHistory<T> {
  return { past: [...history.past.slice(-99), history.present], present: next, future: [] };
}

export function undoChange<T>(history: DiagramHistory<T>): DiagramHistory<T> {
  if (!history.past.length) return history;
  return { past: history.past.slice(0, -1), present: history.past[history.past.length - 1], future: [history.present, ...history.future] };
}

export function redoChange<T>(history: DiagramHistory<T>): DiagramHistory<T> {
  if (!history.future.length) return history;
  return { past: [...history.past, history.present], present: history.future[0], future: history.future.slice(1) };
}
