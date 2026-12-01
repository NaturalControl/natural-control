"use client";

import { Room, RoomEvent, Track } from "livekit-client";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";

import {
  CONTROL_TOPIC,
  type ControlCommand,
  TASK_STATE_ATTRIBUTE,
  describeTaskState,
  encodeCommand,
  isStopShortcut,
} from "@/lib/controls";
import type { SessionToken } from "@/lib/token";

type Status = "idle" | "connecting" | "connected" | "error";
type Line = { id: number; who: "You" | "Natural Control"; text: string };

const STATUS_TEXT: Record<Status, string> = {
  idle: "Not connected.",
  connecting: "Connecting.",
  connected: "Connected. Speak to start a task.",
  error: "Could not connect. Try again.",
};

const TRANSCRIPTION_TOPIC = "lk.transcription";
const TYPED_TEXT_TOPIC = "lk.chat";

/**
 * Session controls: start and end the voice session, stop, resume, cancel, approve and
 * decline from the keyboard (NFR1), and type a request when speech is not working.
 *
 * Status changes are announced politely; stop confirmations assertively, because the user
 * needs to know at once that the stop was sent (FR.Sa.5). The conversation list is not a
 * live region: the system already speaks every line, and a screen reader repeating it
 * would talk over the voice.
 */
export function SessionControls() {
  const roomRef = useRef<Room | null>(null);
  const nextLine = useRef(0);
  const [status, setStatus] = useState<Status>("idle");
  const [taskState, setTaskState] = useState<string | undefined>();
  const [urgent, setUrgent] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const [typed, setTyped] = useState("");

  const send = useCallback(async (command: ControlCommand) => {
    const room = roomRef.current;
    if (!room) return;
    await room.localParticipant.publishData(encodeCommand(command), {
      reliable: true,
      topic: CONTROL_TOPIC,
    });
    setUrgent(`${command[0].toUpperCase()}${command.slice(1)} sent.`);
  }, []);

  const start = useCallback(async () => {
    setStatus("connecting");
    try {
      const response = await fetch("/api/token", { method: "POST" });
      if (!response.ok) throw new Error(`token request failed: ${response.status}`);
      const { serverUrl, participantToken } = (await response.json()) as SessionToken;

      const room = new Room();
      room.on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind === Track.Kind.Audio) document.body.appendChild(track.attach());
      });
      room.on(RoomEvent.ParticipantAttributesChanged, (changed) => {
        if (TASK_STATE_ATTRIBUTE in changed) setTaskState(changed[TASK_STATE_ATTRIBUTE]);
      });
      room.on(RoomEvent.Disconnected, () => {
        roomRef.current = null;
        setStatus("idle");
        setTaskState(undefined);
      });
      room.registerTextStreamHandler(TRANSCRIPTION_TOPIC, async (reader, participant) => {
        const text = (await reader.readAll()).trim();
        const final = reader.info.attributes?.["lk.transcription_final"] !== "false";
        if (!text || !final) return;
        const who = participant.identity === room.localParticipant.identity ? "You" : "Natural Control";
        setLines((current) => [...current.slice(-49), { id: nextLine.current++, who, text }]);
      });
      await room.connect(serverUrl, participantToken);
      await room.localParticipant.setMicrophoneEnabled(true);
      roomRef.current = room;
      setStatus("connected");
    } catch {
      setStatus("error");
    }
  }, []);

  const end = useCallback(async () => {
    await roomRef.current?.disconnect();
  }, []);

  const sendTyped = useCallback(
    async (event: FormEvent) => {
      event.preventDefault();
      const room = roomRef.current;
      const text = typed.trim();
      if (!room || !text) return;
      await room.localParticipant.sendText(text, { topic: TYPED_TEXT_TOPIC });
      setLines((current) => [...current.slice(-49), { id: nextLine.current++, who: "You", text }]);
      setTyped("");
    },
    [typed],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isStopShortcut(event)) {
        event.preventDefault();
        void send("stop");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [send]);

  useEffect(() => () => void roomRef.current?.disconnect(), []);

  const connected = status === "connected";
  const awaitingApproval = taskState === "AwaitingApproval";
  return (
    <section aria-labelledby="session-heading">
      <h2 id="session-heading">Session</h2>
      <p role="status">{STATUS_TEXT[status]}</p>
      <p role="alert">{urgent}</p>

      {connected ? (
        <button type="button" onClick={end}>
          End session
        </button>
      ) : (
        <button type="button" onClick={start} disabled={status === "connecting"}>
          Start session
        </button>
      )}

      <h2>Task</h2>
      <p role="status">{connected ? describeTaskState(taskState) : "No task is running."}</p>
      <p>Press Escape at any time to stop work. The task pauses and keeps its progress.</p>
      <button type="button" onClick={() => send("stop")} disabled={!connected}>
        Stop working
      </button>
      <button type="button" onClick={() => send("resume")} disabled={!connected}>
        Continue
      </button>
      <button type="button" onClick={() => send("cancel")} disabled={!connected}>
        Cancel task
      </button>

      <h2>Approval</h2>
      <button type="button" onClick={() => send("approve")} disabled={!awaitingApproval}>
        Yes, go ahead
      </button>
      <button type="button" onClick={() => send("decline")} disabled={!awaitingApproval}>
        No, don&apos;t
      </button>
      <button type="button" onClick={() => send("repeat")} disabled={!connected}>
        Repeat
      </button>

      <h2>Type instead of speaking</h2>
      <form onSubmit={sendTyped}>
        <label htmlFor="typed-request">Request, answer or correction</label>
        <input
          id="typed-request"
          type="text"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          disabled={!connected}
          autoComplete="off"
        />
        <button type="submit" disabled={!connected || !typed.trim()}>
          Send
        </button>
      </form>

      <h2 id="conversation-heading">Conversation</h2>
      <ol aria-labelledby="conversation-heading">
        {lines.map((line) => (
          <li key={line.id}>
            <strong>{line.who}:</strong> {line.text}
          </li>
        ))}
      </ol>
    </section>
  );
}
