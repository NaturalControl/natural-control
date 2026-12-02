"use client";

import { Room, RoomEvent, Track } from "livekit-client";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";

import {
  AGENT_STATE_ATTRIBUTE,
  APPROVAL_ATTRIBUTE,
  COMMAND_SENT,
  CONTROL_TOPIC,
  type Connection,
  type ControlCommand,
  type Problem,
  TASK_STATE_ATTRIBUTE,
  approvalView,
  encodeCommand,
  headline,
  isStopShortcut,
  taskControls,
} from "@/lib/controls";
import type { SessionToken } from "@/lib/token";

type Line = { id: number; who: "You" | "Natural Control"; text: string };

const TRANSCRIPTION_TOPIC = "lk.transcription";
const TYPED_TEXT_TOPIC = "lk.chat";
const AGENT_JOIN_SECONDS = 15; // after this with no assistant in the room, say so

/**
 * The page the user runs a voice session from. It shows one thing at a time: what is
 * happening now, the controls that apply now, and, while something waits for a yes, the
 * exact email or event with buttons to answer.
 *
 * The status line is a polite live region; button confirmations are assertive, because the
 * user needs to know at once that a stop was sent (FR.Sa.5). The conversation is not a
 * live region: the assistant already speaks every line, and a screen reader repeating it
 * would talk over the voice.
 */
export function SessionControls() {
  const roomRef = useRef<Room | null>(null);
  const nextLine = useRef(0);
  const agentTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const conversationRef = useRef<HTMLDivElement | null>(null);
  const approvalHeading = useRef<HTMLHeadingElement | null>(null);
  const typedInput = useRef<HTMLInputElement | null>(null);

  const [connection, setConnection] = useState<Connection>("idle");
  const [problem, setProblem] = useState<Problem | undefined>();
  const [agentState, setAgentState] = useState<string | undefined>();
  const [taskState, setTaskState] = useState<string | undefined>();
  const [approval, setApproval] = useState("");
  const [muted, setMuted] = useState(false);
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
    setUrgent(COMMAND_SENT[command]);
  }, []);

  const start = useCallback(async () => {
    setConnection("connecting");
    setProblem(undefined);
    setUrgent("");
    const room = new Room();
    try {
      const response = await fetch("/api/token", { method: "POST" });
      if (!response.ok) throw new Error(`token request failed: ${response.status}`);
      const { serverUrl, participantToken } = (await response.json()) as SessionToken;

      const agentJoined = () => {
        if (agentTimer.current) clearTimeout(agentTimer.current);
        setProblem((current) => (current === "no-agent" ? undefined : current));
      };
      room.on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind === Track.Kind.Audio) document.body.appendChild(track.attach());
      });
      room.on(RoomEvent.ParticipantConnected, (participant) => {
        if (participant.isAgent) agentJoined();
      });
      room.on(RoomEvent.ParticipantAttributesChanged, (changed) => {
        if (TASK_STATE_ATTRIBUTE in changed) setTaskState(changed[TASK_STATE_ATTRIBUTE] || undefined);
        if (APPROVAL_ATTRIBUTE in changed) setApproval(changed[APPROVAL_ATTRIBUTE] ?? "");
        if (AGENT_STATE_ATTRIBUTE in changed) setAgentState(changed[AGENT_STATE_ATTRIBUTE]);
      });
      room.on(RoomEvent.Disconnected, () => {
        if (agentTimer.current) clearTimeout(agentTimer.current);
        roomRef.current = null;
        setConnection((current) => (current === "error" ? current : "idle"));
        setProblem((current) => (current === "no-agent" ? undefined : current));
        setTaskState(undefined);
        setApproval("");
        setAgentState(undefined);
        setMuted(false);
      });
      room.registerTextStreamHandler(TRANSCRIPTION_TOPIC, async (reader, participant) => {
        const text = (await reader.readAll()).trim();
        const final = reader.info.attributes?.["lk.transcription_final"] !== "false";
        if (!text || !final) return;
        const who = participant.identity === room.localParticipant.identity ? "You" : "Natural Control";
        setLines((current) => [...current.slice(-49), { id: nextLine.current++, who, text }]);
      });

      await room.connect(serverUrl, participantToken);
      try {
        await room.localParticipant.setMicrophoneEnabled(true);
      } catch (error) {
        if (error instanceof Error && error.name === "NotAllowedError") {
          setProblem("microphone");
          setConnection("error");
          await room.disconnect();
          return;
        }
        throw error;
      }
      roomRef.current = room;
      setConnection("connected");
      if ([...room.remoteParticipants.values()].some((p) => p.isAgent)) {
        agentJoined();
      } else {
        agentTimer.current = setTimeout(() => setProblem("no-agent"), AGENT_JOIN_SECONDS * 1000);
      }
    } catch {
      setProblem("connect");
      setConnection("error");
      await room.disconnect();
    }
  }, []);

  const end = useCallback(async () => {
    await roomRef.current?.disconnect();
  }, []);

  const toggleMute = useCallback(async () => {
    const room = roomRef.current;
    if (!room) return;
    const next = !muted;
    await room.localParticipant.setMicrophoneEnabled(!next);
    setMuted(next);
    setUrgent(next ? "Microphone off." : "Microphone on.");
  }, [muted]);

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

  // Escape stops work from anywhere, even while typing: a stop must always get through.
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

  // A new approval takes the keyboard focus, unless the user is typing.
  useEffect(() => {
    if (approval && document.activeElement !== typedInput.current) approvalHeading.current?.focus();
  }, [approval]);

  // Keep the newest line of the conversation in view.
  useEffect(() => {
    const box = conversationRef.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [lines]);

  useEffect(
    () => () => {
      if (agentTimer.current) clearTimeout(agentTimer.current);
      void roomRef.current?.disconnect();
    },
    [],
  );

  const connected = connection === "connected";
  const status = headline({ connection, problem, agentState, taskState, muted });
  const controls = taskControls(taskState);
  const pending = connected && approval ? approvalView(approval) : null;
  const tone = problem
    ? "problem"
    : pending
      ? "waiting"
      : connected
        ? (taskState === "Paused" ? "paused" : muted ? "muted" : agentState ?? "listening")
        : "idle";

  return (
    <>
      <section className="status" aria-labelledby="status-heading">
        <h2 id="status-heading" className="visually-hidden">
          Status
        </h2>
        <div className="status-line" data-tone={tone}>
          <span className="signal" aria-hidden="true" />
          <p role="status">
            <strong className="status-title">
              {status.title}
              <span className="visually-hidden">.</span>
            </strong>{" "}
            <span className="status-detail">{status.detail}</span>
          </p>
        </div>
        {/* Read out by screen readers; on screen the status line already shows the change. */}
        <p role="alert" className="visually-hidden">
          {urgent}
        </p>

        <div className="controls">
          {connected ? (
            <>
              {controls.stop && (
                <button
                  type="button"
                  className={pending ? undefined : "primary"}
                  onClick={() => send("stop")}
                >
                  Stop working
                </button>
              )}
              {controls.resume && (
                <button type="button" className="primary" onClick={() => send("resume")}>
                  Continue
                </button>
              )}
              <button type="button" aria-pressed={muted} onClick={toggleMute}>
                Mute microphone
              </button>
              <button type="button" onClick={end}>
                End session
              </button>
            </>
          ) : (
            <button
              type="button"
              className="primary"
              onClick={start}
              disabled={connection === "connecting"}
            >
              {connection === "error" ? "Start again" : "Start session"}
            </button>
          )}
        </div>
        {connected && (
          <p className="hint">Press Escape at any time to stop work. The task pauses and keeps its progress.</p>
        )}
      </section>

      {pending && (
        <section className="approval" aria-labelledby="approval-heading">
          <h2 id="approval-heading" tabIndex={-1} ref={approvalHeading}>
            Approve this?
          </h2>
          <p className="readback">{pending.details}</p>
          <div className="controls">
            <button type="button" className="primary" onClick={() => send("approve")}>
              {pending.yes}
            </button>
            <button type="button" onClick={() => send("decline")}>
              {pending.no}
            </button>
          </div>
        </section>
      )}

      <details className="phrases">
        <summary>What you can say</summary>
        <dl>
          <dt>Anything you want done</dt>
          <dd>&ldquo;Reply to Lucas and say I&rsquo;m presenting.&rdquo;</dd>
          <dt>&ldquo;Stop working&rdquo;</dt>
          <dd>Pauses the task. Nothing new happens until you continue.</dd>
          <dt>&ldquo;Continue&rdquo;</dt>
          <dd>Picks the task up where it stopped.</dd>
          <dt>&ldquo;Yes&rdquo; or &ldquo;No&rdquo;</dt>
          <dd>Answers an email or event waiting for approval.</dd>
          <dt>&ldquo;End session&rdquo; or &ldquo;Goodbye&rdquo;</dt>
          <dd>Ends the session and turns the microphone off.</dd>
        </dl>
      </details>

      <section aria-labelledby="typed-heading">
        <h2 id="typed-heading">Type instead of speaking</h2>
        <form className="typed" onSubmit={sendTyped}>
          <label htmlFor="typed-request">Request, answer or correction</label>
          <div className="typed-row">
            <input
              id="typed-request"
              ref={typedInput}
              type="text"
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              disabled={!connected}
              autoComplete="off"
            />
            <button type="submit" disabled={!connected || !typed.trim()}>
              Send
            </button>
          </div>
        </form>
      </section>

      <section aria-labelledby="conversation-heading">
        <h2 id="conversation-heading">Conversation</h2>
        {lines.length === 0 ? (
          <p className="empty">Nothing said yet.</p>
        ) : (
          <div
            className="conversation"
            ref={conversationRef}
            tabIndex={0}
            role="region"
            aria-labelledby="conversation-heading"
          >
            <ol>
              {lines.map((line) => (
                <li key={line.id} data-who={line.who === "You" ? "you" : "assistant"}>
                  <span className="who">{line.who}</span>
                  <span className="said">{line.text}</span>
                </li>
              ))}
            </ol>
          </div>
        )}
      </section>
    </>
  );
}
