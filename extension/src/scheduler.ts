/** Serial latest-request wins execution, independent of VS Code and subprocesses. */
export interface Clock {
  setTimeout(fn: () => void, ms: number): unknown;
  clearTimeout(handle: unknown): void;
}
const realClock: Clock = {
  setTimeout: (fn, ms) => setTimeout(fn, ms),
  clearTimeout: handle => clearTimeout(handle as ReturnType<typeof setTimeout>)
};

export class LatestRun<T> {
  private version = 0;
  private timer: unknown;
  private active?: AbortController;
  private tail: Promise<void> = Promise.resolve();
  private disposed = false;

  constructor(private readonly result: (value: T) => void,
    private readonly error: (error: unknown) => void, private readonly clock: Clock = realClock) {}

  submit(work: (signal: AbortSignal) => Promise<T>, delay = 500): void {
    if (this.disposed) { return; }
    this.cancel();
    const version = this.version;
    this.timer = this.clock.setTimeout(() => {
      this.timer = undefined;
      this.tail = this.tail.catch(() => undefined).then(async () => {
        if (version !== this.version || this.disposed) { return; }
        const controller = new AbortController();
        this.active = controller;
        try {
          const value = await work(controller.signal);
          if (version === this.version && !this.disposed) { this.result(value); }
        } catch (error) {
          if (version === this.version && !this.disposed) { this.error(error); }
        } finally {
          if (this.active === controller) { this.active = undefined; }
        }
      });
    }, delay);
  }

  cancel(): void {
    this.version++;
    if (this.timer !== undefined) { this.clock.clearTimeout(this.timer); this.timer = undefined; }
    this.active?.abort();
  }

  async whenIdle(): Promise<void> { await this.tail.catch(() => undefined); }

  dispose(): void { this.disposed = true; this.cancel(); }
}
