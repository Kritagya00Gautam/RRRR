import { useState } from "react";
import { Link } from "react-router-dom";
import "./LoginPage.css";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function validate(mode, values) {
  const errors = {};
  if (mode === "signup" && !values.name.trim()) errors.name = "Please enter your name.";
  if (!values.email.trim()) errors.email = "Please enter your email.";
  else if (!EMAIL_RE.test(values.email)) errors.email = "That doesn't look like a valid email.";
  if (!values.password) errors.password = "Please enter your password.";
  else if (mode === "signup" && values.password.length < 8)
    errors.password = "Use at least 8 characters.";
  return errors;
}

function Field({ id, label, error, action, ...inputProps }) {
  return (
    <div className="field">
      <div className="field__row">
        <label htmlFor={id}>{label}</label>
        {action}
      </div>
      <input
        id={id}
        className={error ? "has-error" : undefined}
        aria-invalid={!!error}
        aria-describedby={error ? `${id}-error` : undefined}
        {...inputProps}
      />
      {error && (
        <p id={`${id}-error`} className="field__error">
          {error}
        </p>
      )}
    </div>
  );
}

export default function LoginPage({ onSubmit }) {
  const [mode, setMode] = useState("signin"); // "signin" | "signup"
  const [values, setValues] = useState({ name: "", email: "", password: "" });
  const [errors, setErrors] = useState({});
  const [status, setStatus] = useState({ type: "idle", message: "" });

  const isSignup = mode === "signup";

  const switchMode = (next) => {
    setMode(next);
    setErrors({});
    setStatus({ type: "idle", message: "" });
  };

  const handleChange = (e) => {
    const { name, value } = e.target;
    setValues((v) => ({ ...v, [name]: value }));
    if (errors[name]) setErrors((err) => ({ ...err, [name]: undefined }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const found = validate(mode, values);
    setErrors(found);
    if (Object.keys(found).length) return;

    setStatus({ type: "loading", message: "" });
    try {
      // Pass an onSubmit prop to connect a real auth API (e.g. POST /api/v1/auth/login).
      if (onSubmit) await onSubmit(mode, values);
      setStatus({
        type: "success",
        message: isSignup ? "Account created." : "Signed in.",
      });
    } catch (err) {
      setStatus({ type: "error", message: err?.message || "Something went wrong. Try again." });
    }
  };

  return (
    <main className="auth">
      {/* Left: brand panel */}
      <section className="hero">
        <div className="hero__bg" role="img" aria-label="Close-up of a coiled snake" />
        <div className="hero__content">
          <a className="logo" href="/" aria-label="BISH home">
            BISH
          </a>
          <div className="hero__copy">
            <h1>
              Sharp things,
              <br />
              handled with
              <br />
              care.
            </h1>
            <p>Sign in to see your saved work, messages and settings exactly where you left them.</p>
          </div>
        </div>
        <svg
          className="hero__stripes"
          viewBox="0 0 580 150"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <polygon points="0,0 62,0 30,150 0,150" />
          <polygon points="86,0 126,0 94,150 54,150" />
          <polygon points="176,0 318,0 286,150 144,150" />
          <polygon points="352,0 388,0 356,150 320,150" />
          <polygon points="426,0 580,0 580,150 394,150" />
        </svg>
      </section>

      {/* Right: form panel */}
      <section className="panel">
        <div className="card">
          <Link className="emergency-link" to="/find">
            Snakebite emergency? <strong>Find antivenom now →</strong>
          </Link>
          <div className="tabs" role="tablist" aria-label="Authentication">
            {[
              ["signin", "Sign in"],
              ["signup", "Create account"],
            ].map(([key, label]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={mode === key}
                className={`tab ${mode === key ? "is-active" : ""}`}
                onClick={() => switchMode(key)}
              >
                {label}
              </button>
            ))}
          </div>

          <form className="form" onSubmit={handleSubmit} noValidate>
            <h2>{isSignup ? "Create account" : "Welcome back"}</h2>
            <p className="lead">
              {isSignup
                ? "Set up your BISH account in a few seconds."
                : "Enter your email and password to continue."}
            </p>

            {isSignup && (
              <Field
                id="name"
                name="name"
                label="Full name"
                type="text"
                autoComplete="name"
                placeholder="Your name"
                value={values.name}
                onChange={handleChange}
                error={errors.name}
              />
            )}

            <Field
              id="email"
              name="email"
              label="Email"
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
              value={values.email}
              onChange={handleChange}
              error={errors.email}
            />

            <Field
              id="password"
              name="password"
              label="Password"
              type="password"
              autoComplete={isSignup ? "new-password" : "current-password"}
              placeholder={isSignup ? "At least 8 characters" : "Enter your password"}
              value={values.password}
              onChange={handleChange}
              error={errors.password}
              action={
                !isSignup && (
                  <a className="link link--small" href="/forgot-password">
                    Forgot password?
                  </a>
                )
              }
            />

            {status.message && (
              <p className={`form-status form-status--${status.type}`} role="status">
                {status.message}
              </p>
            )}

            <button className="btn" type="submit" disabled={status.type === "loading"}>
              {status.type === "loading"
                ? "Please wait…"
                : isSignup
                  ? "Create account"
                  : "Sign in"}
            </button>

            <p className="switch">
              {isSignup ? "Already have an account? " : "New to BISH? "}
              <button
                type="button"
                className="link link--button"
                onClick={() => switchMode(isSignup ? "signin" : "signup")}
              >
                {isSignup ? "Sign in" : "Create an account"}
              </button>
            </p>
          </form>
        </div>
      </section>
    </main>
  );
}
