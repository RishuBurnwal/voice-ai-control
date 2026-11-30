import { Invitation, Inviter, Registerer, Session, SessionState, UserAgent } from "sip.js";

/**
 * A VoIP.ms line in the browser.
 *
 * SIP.js is only the signalling layer here: it registers the subaccount, places and answers
 * calls, and hands us the peer connection. Audio routing, recording and the AI bridge stay
 * in the page, because the far end's track is also what the local voice agent listens to.
 */

export type SipConfig = {
  username: string;
  password: string;
  server: string;
  websocket: string;
  caller_id?: string;
  stun?: string[];
};

export type SoftphoneHandlers = {
  onInbound?: () => void;
  onAnswered: (call: SoftphoneCall) => void;
  onEnded: () => void;
  onFailed: (message: string) => void;
};

const MEDIA_OPTIONS = {
  sessionDescriptionHandlerOptions: {
    constraints: { audio: true, video: false },
  },
};

function peerConnectionOf(session: Session): RTCPeerConnection | undefined {
  const handler = session.sessionDescriptionHandler as
    { peerConnection?: RTCPeerConnection } | undefined;
  return handler?.peerConnection;
}

export class SoftphoneCall {
  constructor(
    public readonly session: Session,
    private readonly audio: HTMLAudioElement,
  ) {}

  get peerConnection(): RTCPeerConnection | undefined {
    return peerConnectionOf(this.session);
  }

  /** What this browser sends to the far end — the microphone, until the agent replaces it. */
  get mediaStream(): MediaStream | undefined {
    const pc = this.peerConnection;
    if (!pc) return undefined;
    const stream = new MediaStream();
    for (const sender of pc.getSenders()) {
      const track = sender.track;
      if (track?.kind === "audio" && track.readyState !== "ended") stream.addTrack(track);
    }
    return stream.getAudioTracks().length ? stream : undefined;
  }

  /** The far party as it is played in this tab. This is what the caller actually hears. */
  get remoteStream(): MediaStream | undefined {
    const playing = this.audio.srcObject;
    if (
      playing instanceof MediaStream &&
      playing.getAudioTracks().some((track) => track.readyState === "live")
    ) {
      return playing;
    }
    const pc = this.peerConnection;
    if (!pc) return undefined;
    const stream = new MediaStream();
    for (const receiver of pc.getReceivers()) {
      const track = receiver.track;
      if (track?.kind === "audio" && track.readyState !== "ended") stream.addTrack(track);
    }
    return stream.getAudioTracks().length ? stream : undefined;
  }

  setMuted(muted: boolean) {
    for (const sender of this.peerConnection?.getSenders() ?? []) {
      if (sender.track?.kind === "audio") sender.track.enabled = !muted;
    }
  }

  async hangup() {
    const { session } = this;
    try {
      if (
        session instanceof Inviter &&
        (session.state === SessionState.Initial || session.state === SessionState.Establishing)
      ) {
        await session.cancel();
      } else if (session instanceof Invitation && session.state !== SessionState.Established) {
        await session.reject();
      } else if (session.state === SessionState.Established) {
        await session.bye();
      }
    } catch {
      /* the call is already gone */
    } finally {
      this.detach();
    }
  }

  detach() {
    this.audio.srcObject = null;
    this.audio.remove();
  }
}

export class Softphone {
  public call: SoftphoneCall | null = null;

  private constructor(
    private readonly agent: UserAgent,
    private readonly registerer: Registerer,
    private readonly audio: HTMLAudioElement,
    private readonly server: string,
    private readonly handlers: SoftphoneHandlers,
  ) {}

  static async start(config: SipConfig, handlers: SoftphoneHandlers): Promise<Softphone> {
    const uri = UserAgent.makeURI(`sip:${config.username}@${config.server}`);
    if (!uri) throw new Error("The SIP username or server is not valid.");

    const audio = document.createElement("audio");
    audio.autoplay = true;
    audio.setAttribute("playsinline", "true");
    document.body.appendChild(audio);

    // The delegate can fire after construction, so it holds the instance through a box
    // rather than capturing a variable that is still undefined when the options are built.
    const holder: { current?: Softphone } = {};
    const agent = new UserAgent({
      uri,
      transportOptions: { server: config.websocket },
      authorizationUsername: config.username,
      authorizationPassword: config.password,
      displayName: "AI Agent",
      sessionDescriptionHandlerFactoryOptions: {
        peerConnectionConfiguration: {
          iceServers: (config.stun?.length ? config.stun : ["stun:stun.l.google.com:19302"]).map(
            (urls) => ({ urls }),
          ),
        },
      },
      delegate: {
        onInvite: (invitation) => {
          void holder.current?.accept(invitation);
        },
        onDisconnect: (error) => {
          handlers.onFailed(
            error?.message ? `SIP disconnected: ${error.message}` : "SIP disconnected.",
          );
        },
      },
    });

    const registerer = new Registerer(agent);
    const phone = new Softphone(agent, registerer, audio, config.server, handlers);
    holder.current = phone;

    await agent.start();
    await registerer.register();
    return phone;
  }

  private play(session: Session) {
    const pc = peerConnectionOf(session);
    if (!pc) return;
    const stream = new MediaStream(
      pc
        .getReceivers()
        .map((receiver) => receiver.track)
        .filter((track): track is MediaStreamTrack => track?.kind === "audio"),
    );
    this.audio.srcObject = stream;
    void this.audio.play().catch(() => undefined);
  }

  private watch(call: SoftphoneCall) {
    call.session.stateChange.addListener((state) => {
      if (state === SessionState.Established) {
        this.play(call.session);
        this.handlers.onAnswered(call);
      } else if (state === SessionState.Terminated) {
        call.detach();
        if (this.call === call) this.call = null;
        this.handlers.onEnded();
      }
    });
  }

  private async accept(invitation: Invitation) {
    const call = new SoftphoneCall(invitation, this.audio);
    this.call = call;
    this.handlers.onInbound?.();
    this.watch(call);
    try {
      await invitation.accept(MEDIA_OPTIONS);
    } catch (error) {
      this.handlers.onFailed(
        error instanceof Error ? error.message : "Could not answer the incoming call.",
      );
      this.handlers.onEnded();
    }
  }

  async placeCall(target: string): Promise<SoftphoneCall> {
    const digits = target.replace(/[^\d+*#]/g, "");
    const uri = UserAgent.makeURI(`sip:${digits}@${this.server}`);
    if (!uri) throw new Error("Enter a valid phone number.");
    const inviter = new Inviter(this.agent, uri);
    const call = new SoftphoneCall(inviter, this.audio);
    this.call = call;
    this.watch(call);
    await inviter.invite(MEDIA_OPTIONS);
    return call;
  }

  async stop() {
    await this.call?.hangup();
    this.call = null;
    try {
      await this.registerer.unregister();
    } catch {
      /* already unregistered */
    }
    try {
      await this.agent.stop();
    } catch {
      /* already stopped */
    }
    this.audio.remove();
  }
}
