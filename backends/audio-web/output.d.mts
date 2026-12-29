export type OutputSink = string | { type: "none" };
export type DeviceState = AudioContextState | "interrupted";
export interface DeviceCapabilities {
  readonly sampleRate: number;
  readonly state: DeviceState;
  readonly scheduledGain: true;
  readonly scheduledStop: true;
  readonly streaming: boolean;
  readonly deviceSelection: boolean;
  readonly sink: OutputSink | null;
  readonly baseLatency: number | null;
  readonly outputLatency: number | null;
}
export function capabilities(context: BaseAudioContext): DeviceCapabilities;
export function observeDevice(context: BaseAudioContext,
  listener: (info: DeviceCapabilities, event: "statechange" | "sinkchange" | "devicechange") => void
): () => void;
export function selectDevice(context: AudioContext, sink: OutputSink):
  Promise<"closed" | "unsupported" | "selected">;

export interface Voice {
  readonly ended: boolean;
  setGain(value: number, when: number): boolean;
  stop(when: number): boolean;
}
export function play(context: BaseAudioContext, buffer: AudioBuffer, at: number,
  gain?: number, destination?: AudioNode, pitch?: number): Voice;

export interface QueueStats {
  state: "ready" | "started" | "resetting" | "failed" | "closed";
  consumed: number;
  discarded: number;
  underruns: number;
  pending: number;
  available: number;
}
export interface QueueHealth {
  lastDiscardAt: number | null;
  lastDiscardFrames: number;
  emptyQuanta: number;
  partialQuanta: number;
  firstGapAt: number | null;
  lastGapAt: number | null;
  gaps: number;
  resumed: number;
  cancelled: number;
  openGapFrames: number;
  longestGapFrames: number;
  longestGapMs: number;
  queuedMs: number;
  peakQueuedMs: number;
}
export interface BlockTiming {
  frames: number;
  wallMs: number;
  enqueueFrame: number;
  postedFrame: number;
  pendingBefore: number;
  ackEnd: number;
  ackReceived: number;
  sourceFrame: number;
  arrivalFrame: number;
  firstFrame: number;
}
export interface Stream {
  timeline(): Promise<{blocks: BlockTiming[]; omitted: number} | null>;
  health(): QueueHealth;
  reset(): Promise<boolean>;
  sync(): Promise<boolean>;
  stats(): QueueStats;
  refill(target: number, block: number, maxExtraFrames?: number): number | "resetting" | "invalid" | "failed" | "closed";
  waitForRoom(target: number, block: number, timeoutMs: number): Promise<boolean>;
  push(samples: Float32Array, last?: boolean): boolean;
  start(at: number): boolean;
  close(): boolean;
}
export function openStream(context: BaseAudioContext, capacity: number, destination?: AudioNode, traceBlocks?: number):
  Promise<Stream>;

export interface ProducerEndpoint {
  readonly port: MessagePort;
  readonly control: MessagePort;
  readonly capacity: number;
  readonly sampleRate: number;
}
export interface WorkerProducer extends Omit<Stream, "timeline" | "refill" | "start"> {
  start(at?: number): boolean;
  refill(target: number, block: number): ReturnType<Stream["refill"]>;
}
export interface TransientRequest {
  clock?: "source" | "context";
  id: number;
  generation: number;
  frame: number;
  late: "drop" | "next";
  samples: Float32Array;
}
export interface TransientReceipt {
  clock: "source" | "context";
  renderFrame: number | null;
  id: number;
  status: "exact" | "late" | "dropped" | "stale" | "cancelled" | "ended" | "unconfirmed";
  received: number | null;
  applied: number | null;
  played: number | null;
}
export interface WorkerStream {
  readonly endpoint: ProducerEndpoint;
  transient(request: TransientRequest):
    Promise<TransientReceipt> | "disabled" | "closed" | "full" | "duplicate" | "invalid";
  close(): boolean;
}
export function openWorkerStream(context: BaseAudioContext, capacity: number, destination?: AudioNode,
  transientSlots?: number): Promise<WorkerStream>;
export function bindProducer(endpoint: ProducerEndpoint): WorkerProducer;
