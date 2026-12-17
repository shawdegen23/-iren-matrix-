// Two small indicator lamps: amber = SCE electric counts, blue = SoCalGas gas counts.
export default function Lamps({ fit, electric, gas, title }) {
  const e = electric ?? (fit === "both" || fit === "electric");
  const g = gas ?? (fit === "both" || fit === "gas");
  const label = title || `Electric ${e ? "counts" : "doesn't count"}, gas ${g ? "counts" : "doesn't count"}`;
  return (
    <span className="lamps" role="img" aria-label={label} title={label}>
      <i className={`e ${e ? "on" : ""}`} />
      <i className={`g ${g ? "on" : ""}`} />
    </span>
  );
}
