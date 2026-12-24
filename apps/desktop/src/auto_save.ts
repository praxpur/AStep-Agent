export const AUTO_SAVE_KEY = 'workbench:auto_save';
export const AUTO_SAVE_DELAY_MS = 1200;
export const AUTO_SAVE_BLUR_DELAY_MS = 200;

export type AutoSaveStatus = 'idle' | 'pending' | 'saving' | 'saved' | 'error';

export type AutoSavePersistResult = {
  saved: boolean;
  stillDirty?: boolean;
  conflict?: boolean;
  error?: string;
  warnings?: string[];
};

export type AutoSaveControllerOptions = {
  delayMs?: number;
  blurDelayMs?: number;
  initialEnabled?: boolean;
  canSave: () => boolean;
  isBusy: () => boolean;
  isDirty: () => boolean;
  persist: () => Promise<AutoSavePersistResult>;
  onStatusChange: (status: AutoSaveStatus) => void;
};

export type AutoSaveController = {
  isEnabled(): boolean;
  setEnabled(enabled: boolean): void;
  isSaving(): boolean;
  waitForIdle(): Promise<void>;
  schedule(delayMs?: number): void;
  scheduleOnBlur(): void;
  flush(): Promise<boolean>;
  cancel(): void;
  markClean(): void;
  dispose(): void;
};

/**
 * Create a debounced, serialized auto-save controller for the workbench editor.
 * Guarantees at most one in-flight save at a time and re-schedules when edits
 * happen while a save is running.
 */
export function createAutoSaveController(options: AutoSaveControllerOptions): AutoSaveController {
  const defaultDelayMs = options.delayMs ?? AUTO_SAVE_DELAY_MS;
  const blurDelayMs = options.blurDelayMs ?? AUTO_SAVE_BLUR_DELAY_MS;

  let enabled = options.initialEnabled ?? true;
  let status: AutoSaveStatus = 'idle';
  let timer: ReturnType<typeof setTimeout> | null = null;
  let inFlight: Promise<boolean> | null = null;
  let rerunAfterInFlight = false;
  let disposed = false;

  function clearTimer() {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
  }

  function setStatus(next: AutoSaveStatus) {
    if (disposed || status === next) return;
    status = next;
    options.onStatusChange(next);
  }

  async function run(): Promise<boolean> {
    clearTimer();
    if (disposed || !enabled) return false;

    if (inFlight) {
      rerunAfterInFlight = true;
      await inFlight;
      if (disposed || !enabled || !options.isDirty()) return !options.isDirty();
    }

    if (options.isBusy()) {
      if (options.isDirty() && enabled && !disposed) {
        setStatus('pending');
        timer = setTimeout(() => {
          void run();
        }, defaultDelayMs);
      }
      return false;
    }

    if (!options.canSave()) {
      if (!options.isDirty()) setStatus('idle');
      return !options.isDirty();
    }

    rerunAfterInFlight = false;
    setStatus('saving');

    let currentRun: Promise<boolean> | null = null;
    currentRun = (async (): Promise<boolean> => {
      try {
        const res = await options.persist();
        if (disposed) return false;
        if (res.conflict || res.error) {
          setStatus('error');
          return false;
        }
        if (res.stillDirty || rerunAfterInFlight || options.isDirty()) {
          rerunAfterInFlight = false;
          if (enabled && (options.canSave() || options.isBusy())) {
            setStatus('pending');
            timer = setTimeout(() => {
              void run();
            }, defaultDelayMs);
          } else {
            setStatus(options.isDirty() ? 'idle' : 'saved');
          }
          return false;
        }
        setStatus(res.saved ? 'saved' : 'idle');
        return true;
      } catch {
        if (!disposed) setStatus('error');
        return false;
      } finally {
        if (inFlight === currentRun) {
          inFlight = null;
        }
      }
    })();

    inFlight = currentRun;
    return currentRun;
  }

  function schedule(delayMs?: number) {
    clearTimer();
    if (disposed || !enabled) return;
    if (!options.isDirty()) {
      if (!inFlight) setStatus('idle');
      return;
    }
    if (inFlight) {
      rerunAfterInFlight = true;
      return;
    }
    if (!options.canSave() && !options.isBusy()) return;
    setStatus('pending');
    timer = setTimeout(() => {
      void run();
    }, delayMs ?? defaultDelayMs);
  }

  function scheduleOnBlur() {
    if (disposed || !enabled || !options.isDirty()) return;
    if (inFlight) {
      rerunAfterInFlight = true;
      return;
    }
    schedule(blurDelayMs);
  }

  function cancel() {
    clearTimer();
    rerunAfterInFlight = false;
    if (!inFlight && status === 'pending') {
      setStatus('idle');
    }
  }

  function markClean() {
    clearTimer();
    rerunAfterInFlight = false;
    if (!inFlight) {
      setStatus('idle');
    }
  }

  async function waitForIdle() {
    if (inFlight) {
      await inFlight.catch(() => {});
    }
  }

  async function flush(): Promise<boolean> {
    clearTimer();
    if (disposed) return false;
    if (inFlight) {
      await inFlight;
      clearTimer();
    }
    if (disposed || !enabled) return !options.isDirty();

    for (let attempt = 0; attempt < 2; attempt++) {
      if (!options.isDirty()) return true;
      if (!options.canSave()) return false;
      const ok = await run();
      clearTimer();
      if (ok && !options.isDirty()) return true;
      if (status === 'error') return false;
    }
    return !options.isDirty();
  }

  function setEnabled(next: boolean) {
    if (enabled === next) return;
    enabled = next;
    if (!enabled) {
      cancel();
      rerunAfterInFlight = false;
      if (!inFlight) setStatus('idle');
    } else if (options.isDirty() && options.canSave()) {
      schedule();
    }
  }

  function dispose() {
    disposed = true;
    clearTimer();
  }

  return {
    isEnabled: () => enabled,
    setEnabled,
    isSaving: () => inFlight !== null,
    waitForIdle,
    schedule,
    scheduleOnBlur,
    flush,
    cancel,
    markClean,
    dispose,
  };
}
