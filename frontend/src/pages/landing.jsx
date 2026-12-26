import { Brand, Button, Icon, ThemePicker } from "../components/ConsoleUI";
import FlagTester from "../components/FlagTester";

const features = [
  ["sliders", "Roll out at your pace", "Open a release to a small percentage of users, then widen access when you’re ready."],
  ["bullseye", "Know who gets access", "Target users, groups, and attributes. Test a decision before changing production."],
  ["clock-rotate-left", "Restore a previous version", "See who changed a flag, compare versions, and restore its earlier rules."],
];

export default function Landing() {
  const signedIn = Boolean(localStorage.getItem("token"));
  return <div className="landing-shell">
    <header className="landing-nav">
      <Brand />
      <nav aria-label="Main">
        <a className="landing-nav-link" href="#demo">Interactive demo</a>
        <ThemePicker />
        {signedIn ? <Button variant="primary" to="/flags">Open workspace</Button>
          : <Button variant="secondary" to="/login">Sign in</Button>}
      </nav>
    </header>

    <main>
      <section className="landing-hero">
        <div className="landing-intro">
          <h1>Release<br /><em>on your terms.</em></h1>
          <p>Decide who sees a feature, when it goes live, and how to roll it back. All from one workspace.</p>
          <div className="landing-actions">
            <Button to={signedIn ? "/flags" : "/register"} variant="primary">
              {signedIn ? "Open workspace" : "Create account"}<Icon name="arrow-right" />
            </Button>
            <a href="#demo" className="landing-demo-link">Try the demo <Icon name="arrow-right" /></a>
          </div>
        </div>
        <div id="demo" className="demo-stage">
          <FlagTester demo />
        </div>
      </section>

      <div className="landing-lower">
        <section className="landing-features" aria-label="Features">
          {features.map(([icon, title, description]) => <article key={title}>
            <Icon name={icon} className="feature-icon" />
            <h2>{title}</h2><p>{description}</p>
          </article>)}
        </section>
      </div>
    </main>
    <footer className="landing-footer">
      <Brand /><a href={signedIn ? "/flags" : "/login"}>{signedIn ? "Workspace" : "Sign in"}</a>
    </footer>
  </div>;
}
