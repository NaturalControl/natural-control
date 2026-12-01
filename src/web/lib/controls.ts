/**
 * Keyboard control for stopping work (FR.Sa.1).
 *
 * Provisional: Escape on its own. VoiceOver commands use Control+Option, so a bare
 * Escape does not collide with them. What the stop key does when another app has focus
 * is an open team decision.
 */
export const STOP_KEY = "Escape";

export type ControlCommand = "stop" | "resume" | "cancel" | "approve" | "decline" | "repeat";

/** The participant attribute the agent worker keeps set to the task's state (SRS S.9). */
export const TASK_STATE_ATTRIBUTE = "task_state";

/** What each task state means for the user, in plain words. */
const TASK_STATE_TEXT: Record<string, string> = {
  Working: "Working on your task.",
  AwaitingClarification: "Waiting for your answer to a question.",
  AwaitingApproval: "Waiting for your approval. Say yes or no, or use the buttons.",
  Executing: "Carrying out the approved action.",
  Pausing: "Pausing.",
  Paused: "Paused. Say continue, or cancel.",
  Cancelling: "Cancelling.",
  Cancelled: "Task cancelled.",
  Done: "Task finished.",
  Failed: "Task could not be finished.",
};

export function describeTaskState(state: string | undefined) {
  if (!state) return "No task is running.";
  return TASK_STATE_TEXT[state] ?? "No task is running.";
}

/** The LiveKit data topic the agent worker listens on for control commands. */
export const CONTROL_TOPIC = "control";

export function isStopShortcut(event: Pick<KeyboardEvent, "key" | "altKey" | "ctrlKey" | "metaKey">) {
  return event.key === STOP_KEY && !event.altKey && !event.ctrlKey && !event.metaKey;
}

export function encodeCommand(command: ControlCommand) {
  return new TextEncoder().encode(command);
}
