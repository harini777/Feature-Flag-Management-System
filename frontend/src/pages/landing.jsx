import { useId, useState } from "react";
import { Brand, Button, Icon, ThemePicker } from "../components/ConsoleUI";

const samplePlans = [
  { name: "Basic", enabled: false, reason: "This plan doesn’t match the Pro-only rule." },
  { name: "Pro", enabled: true, reason: "This plan matches the Pro-only rule." },
];
const samplePlanKey = "featureflow.samplePlan";

const features = [
  { icon: "sliders", title: "Roll out gradually", description: "Release a feature to a percentage of users." },
  { icon: "bullseye", title: "Target the right users", description: "Set rules for individual users, groups, and attributes." },
  { icon: "clock-rotate-left", title: "Restore earlier versions", description: "See what changed and roll back to an earlier version." },
];

function SampleEvaluation() {
  const id = useId();
  const [selectedPlan, setSelectedPlan] = useState(() => {
    const savedPlan = localStorage.getItem(samplePlanKey);
    return samplePlans.find(({ name }) => name === savedPlan) ?? samplePlans[1];
  });

  return <section className="sample-evaluation" aria-labelledby={`${id}-title`}>
    <header>
      <h2 id={`${id}-title`}>Try a sample flag</h2>
      <p id={`${id}-instructions`}>Select a plan to see why the <code>priority_support</code> flag turns on or off.</p>
    </header>
    <table className="sample-plans" aria-describedby={`${id}-instructions`}>
      <thead><tr><th scope="col">Sample plan</th><th scope="col">Flag access</th></tr></thead>
      <tbody>
        {samplePlans.map((plan) => <tr key={plan.name} className={selectedPlan === plan ? "is-selected" : ""}>
          <td><label>
            <input type="radio" name={`${id}-plan`} value={plan.name} autoComplete="off"
              checked={selectedPlan === plan} onChange={() => {
                localStorage.setItem(samplePlanKey, plan.name);
                setSelectedPlan(plan);
              }} />
            {plan.name}
          </label></td>
          <td><span className={`status-label ${plan.enabled ? "status-on" : "status-off"}`}>
            <span aria-hidden="true" />{plan.enabled ? "On" : "Off"}
          </span></td>
        </tr>)}
      </tbody>
    </table>
    <div className="sample-decision" role="status">
      <strong>{selectedPlan.name} · Flag {selectedPlan.enabled ? "on" : "off"}</strong>
      <p>{selectedPlan.reason}</p>
    </div>
  </section>;
}

export default function Landing() {
  const signedIn = Boolean(localStorage.getItem("token"));
  return <div className="landing-shell">
    <header className="landing-nav">
      <Brand />
      <nav aria-label="Main">
        <ThemePicker />
        {!signedIn && <Button variant="secondary" to="/login">Sign in</Button>}
      </nav>
    </header>

    <main className="landing-main">
      <section className="landing-hero">
        <div className="landing-intro">
          <h1>Release<br /><em>on your terms.</em></h1>
          <p>Decide who sees a feature, when it goes live, and how to roll it back.</p>
          <Button to={signedIn ? "/flags" : "/register"} variant="primary">
            {signedIn ? "Open workspace" : "Create account"}<Icon name="arrow-right" />
          </Button>
        </div>
        <div className="demo-stage"><SampleEvaluation /></div>
      </section>
      <section className="landing-features" aria-label="Features">
        {features.map(({ icon, title, description }) => <article key={title}>
          <span className="landing-feature-icon"><Icon name={icon} /></span>
          <div><h2>{title}</h2><p>{description}</p></div>
        </article>)}
      </section>
    </main>
  </div>;
}
