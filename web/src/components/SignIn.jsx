import { useState } from "react";
import { supabase } from "../lib.js";

export default function SignIn() {
  const [email, setEmail] = useState("");
  const [state, setState] = useState("idle"); // idle | sending | sent | error
  const [msg, setMsg] = useState("");

  const send = async (e) => {
    e.preventDefault();
    setState("sending");
    const { error } = await supabase.auth.signInWithOtp({
      email, options: { emailRedirectTo: window.location.origin, shouldCreateUser: false },
    });
    if (error) { setState("error"); setMsg(error.message); } else setState("sent");
  };

  return (
    <div className="signin">
      <form onSubmit={send}>
        <svg width="40" height="40" viewBox="0 0 32 32" aria-hidden="true">
          <circle cx="16" cy="16" r="5.5" fill="#F2B84B" />
          <circle cx="16" cy="16" r="11.5" fill="none" stroke="#62AEF7" strokeWidth="2" />
        </svg>
        <h1>I-REN Matrix</h1>
        <p>Agencies, buildings and the public records that point to their next energy project.</p>
        {state === "sent" ? (
          <p className="ok">Check {email} for a sign-in link. It works once and expires in an hour.</p>
        ) : (
          <>
            <label htmlFor="email">Work email</label>
            <input id="email" type="email" required autoComplete="email" value={email}
                   onChange={(e) => setEmail(e.target.value)} placeholder="you@energycoalition.org" />
            <button className="primary" disabled={state === "sending"}>
              {state === "sending" ? "Sending link…" : "Email me a sign-in link"}
            </button>
            {state === "error" && <p className="err">{msg.includes("Signups") || msg.includes("not allowed")
              ? "This email isn't on the team list yet. Ask an admin to add you in Supabase." : msg}</p>}
          </>
        )}
      </form>
    </div>
  );
}
