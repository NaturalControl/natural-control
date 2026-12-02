/**
 * Keyboard control for stopping work (FR.Sa.1).
 *
 * Provisional: Escape on its own. VoiceOver commands use Control+Option, so a bare
 * Escape does not collide with them. What the stop key does when another app has focus
 * is an open team decision.
 */
export const STOP_KEY = "Escape";

/** The commands the agent worker acts on. Cancel and repeat are not part of the POC. */
export type ControlCommand = "stop" | "resume" | "approve" | "decline";

/** The participant attribute the agent worker keeps set to the task's state (SRS S.9). */
export const TASK_STATE_ATTRIBUTE = "task_state";

/** The exact details waiting for the user's yes, set by the worker; empty when none. */
export const APPROVAL_ATTRIBUTE = "approval";

/** LiveKit's own attribute on the agent: listening, thinking or speaking. */
export const AGENT_STATE_ATTRIBUTE = "lk.agent.state";

/** The LiveKit data topic the agent worker listens on for control commands. */
export const CONTROL_TOPIC = "control";

/** What each task state means for the user, in plain words. */
const TASK_STATE_TEXT: Record<string, string> = {
  Working: "Working on your task.",
  AwaitingClarification: "Waiting for your answer to a question.",
  AwaitingApproval: "Waiting for your answer. Say yes or no, or use the buttons.",
  Executing: "Carrying out what you approved.",
  Pausing: "Pausing.",
  Paused: "Paused. Nothing new happens until you say continue.",
  Done: "Task finished.",
  Failed: "Task could not be finished.",
};

export function describeTaskState(state: string | undefined) {
  if (!state) return "No task is running.";
  return TASK_STATE_TEXT[state] ?? "No task is running.";
}

export type Connection = "idle" | "connecting" | "connected" | "error";
/** Why a session could not start or is not working. */
export type Problem = "microphone" | "connect" | "no-agent";

export type View = {
  connection: Connection;
  problem?: Problem;
  agentState?: string;
  taskState?: string;
  muted: boolean;
};

/** The one line that says what is happening now, and what the user can do about it. */
export function headline(view: View): { title: string; detail: string } {
  if (view.problem === "microphone") {
    return {
      title: "Microphone blocked",
      detail: "Allow the microphone for this page in the browser, then start the session again.",
    };
  }
  if (view.connection === "error" || view.problem === "connect") {
    return {
      title: "Could not connect",
      detail: "Check the internet connection, then start the session again.",
    };
  }
  if (view.connection === "idle") {
    return { title: "Not connected", detail: "Start a session, then speak." };
  }
  if (view.connection === "connecting") {
    return { title: "Connecting", detail: "Allow the microphone if the browser asks." };
  }
  if (view.problem === "no-agent") {
    return {
      title: "The assistant has not joined",
      detail: "Start the voice worker, then end and start the session again.",
    };
  }
  if (view.taskState === "AwaitingApproval") {
    return { title: "Waiting for your answer", detail: "Say yes or no, or use the buttons below." };
  }
  if (view.taskState === "Paused" || view.taskState === "Pausing") {
    return { title: "Paused", detail: "Nothing new happens until you say continue." };
  }
  if (view.muted) {
    return { title: "Microphone off", detail: "The assistant can't hear you. Unmute to talk." };
  }
  if (view.agentState === "speaking") return { title: "Speaking", detail: "Talk over it to interrupt." };
  if (view.agentState === "thinking" || view.taskState === "Working" || view.taskState === "Executing") {
    return { title: "Working", detail: describeTaskState(view.taskState ?? "Working") };
  }
  return { title: "Listening", detail: "Say what you'd like to do." };
}

/** Which task controls apply right now: stop while work is going on, continue once paused. */
export function taskControls(taskState: string | undefined) {
  const paused = taskState === "Paused" || taskState === "Pausing";
  const running = ["Working", "AwaitingClarification", "AwaitingApproval", "Executing"].includes(
    taskState ?? "",
  );
  return { stop: running, resume: paused };
}

/** What the page announces after a button press, in the user's words. */
export const COMMAND_SENT: Record<ControlCommand, string> = {
  stop: "Stopping.",
  resume: "Continuing.",
  approve: "Sent your yes.",
  decline: "Sent your no.",
};

export function isStopShortcut(event: Pick<KeyboardEvent, "key" | "altKey" | "ctrlKey" | "metaKey">) {
  return event.key === STOP_KEY && !event.altKey && !event.ctrlKey && !event.metaKey;
}

export function encodeCommand(command: ControlCommand) {
  return new TextEncoder().encode(command);
}

/** The approval text as shown on the page (the spoken question removed) and button labels
 * that name the action, so "Yes" always says what it will do. */
export function approvalView(readback: string) {
  const details = readback.replace(/\s*Should I (send|add) it\?\s*$/, "");
  if (readback.startsWith("Email")) {
    return { details, yes: "Yes, send it", no: "No, don't send it" };
  }
  if (readback.startsWith("Calendar event")) {
    return { details, yes: "Yes, add it", no: "No, don't add it" };
  }
  return { details, yes: "Yes, go ahead", no: "No, don't" };
}
