import { describe, expect, it } from "vitest";

import {
  COMMAND_SENT,
  approvalView,
  describeTaskState,
  encodeCommand,
  headline,
  isStopShortcut,
  taskControls,
} from "./controls";

const key = (k: string, mods: Partial<Record<"altKey" | "ctrlKey" | "metaKey", boolean>> = {}) => ({
  key: k,
  altKey: false,
  ctrlKey: false,
  metaKey: false,
  ...mods,
});

describe("isStopShortcut", () => {
  it("accepts a bare Escape", () => {
    expect(isStopShortcut(key("Escape"))).toBe(true);
  });

  it("ignores Escape combined with VoiceOver-style modifiers", () => {
    expect(isStopShortcut(key("Escape", { ctrlKey: true, altKey: true }))).toBe(false);
  });

  it("ignores other keys", () => {
    expect(isStopShortcut(key("s"))).toBe(false);
  });
});

describe("describeTaskState", () => {
  it("tells the user what an approval needs", () => {
    expect(describeTaskState("AwaitingApproval")).toContain("Say yes or no");
  });

  it("falls back when there is no task or the state is unknown", () => {
    expect(describeTaskState(undefined)).toBe("No task is running.");
    expect(describeTaskState("Rebooting")).toBe("No task is running.");
  });
});

describe("encodeCommand", () => {
  it("encodes the plain command word the worker expects", () => {
    expect(new TextDecoder().decode(encodeCommand("stop"))).toBe("stop");
  });
});

describe("headline", () => {
  const live = { connection: "connected" as const, muted: false };

  it("names a blocked microphone and how to fix it", () => {
    const h = headline({ ...live, connection: "error", problem: "microphone" });
    expect(h.title).toBe("Microphone blocked");
    expect(h.detail).toContain("Allow the microphone");
  });

  it("says when the assistant never joined", () => {
    expect(headline({ ...live, problem: "no-agent" }).title).toBe("The assistant has not joined");
  });

  it("puts a waiting approval and a pause above everything else in a session", () => {
    expect(headline({ ...live, muted: true, taskState: "AwaitingApproval" }).title).toBe(
      "Waiting for your answer",
    );
    expect(headline({ ...live, agentState: "speaking", taskState: "Paused" }).title).toBe("Paused");
  });

  it("says when the microphone is off", () => {
    expect(headline({ ...live, muted: true }).title).toBe("Microphone off");
  });

  it("follows the assistant: speaking, working, listening", () => {
    expect(headline({ ...live, agentState: "speaking" }).title).toBe("Speaking");
    expect(headline({ ...live, agentState: "thinking" }).title).toBe("Working");
    expect(headline({ ...live, agentState: "listening" }).title).toBe("Listening");
  });
});

describe("taskControls", () => {
  it("offers stop while work is going on and continue only once paused", () => {
    expect(taskControls("Working")).toEqual({ stop: true, resume: false });
    expect(taskControls("AwaitingApproval")).toEqual({ stop: true, resume: false });
    expect(taskControls("Paused")).toEqual({ stop: false, resume: true });
    expect(taskControls("Done")).toEqual({ stop: false, resume: false });
    expect(taskControls(undefined)).toEqual({ stop: false, resume: false });
  });
});

describe("COMMAND_SENT", () => {
  it("confirms a button press in plain words", () => {
    expect(COMMAND_SENT.approve).toBe("Sent your yes.");
    expect(COMMAND_SENT.decline).toBe("Sent your no.");
  });
});

describe("approvalView", () => {
  it("shows the details without the spoken question and names the action on the buttons", () => {
    const email = approvalView("Email to a@b.c. Subject: Hi. Message: Friday works. Should I send it?");
    expect(email.details).toBe("Email to a@b.c. Subject: Hi. Message: Friday works.");
    expect([email.yes, email.no]).toEqual(["Yes, send it", "No, don't send it"]);
    expect(approvalView("Calendar event: PyCon, at Hall. Should I add it?").yes).toBe("Yes, add it");
  });
});
